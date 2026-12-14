"""Παιχνίδι LAN: δύο υπολογιστές στο ίδιο Wi-Fi.

Πώς δουλεύει:
- Ο HOST τρέχει τον αγώνα κανονικά (GameScene). Ο παίκτης του άλλου υπολογιστή είναι "remote":
  ο host παίρνει τα πλήκτρα του από το δίκτυο (game.remote_inputs[1]).
- Κάθε frame ο host στέλνει ένα στιγμιότυπο (snapshot) του κόσμου: θέσεις, ζωές, βλήματα, εφέ,
  κατάσταση mode, σπασμένα κουτιά, ήχοι.
- Ο GUEST (ClientGameScene) ΔΕΝ προσομοιώνει: στέλνει τα πλήκτρα του και ζωγραφίζει ό,τι του έρθει,
  με κάμερα, ορατότητα (θάμνοι) και HUD από τη δική του σκοπιά.
- Κάθε υπολογιστής δίνει ανταμοιβές μόνο στον δικό του παίκτη (το δικό του save.json).
"""
import builtins
import hashlib
import io
import json
import math
import pickle
import random
import sys
import time
import types
import zlib
from dataclasses import asdict

import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW, MODES, MODE_ORDER, THEMES
from characters import CHARACTERS, get_character, RARITY_COLORS
from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK, MENU_BACK, PlayerInput
from entities import Brawler
from tilemap import TileMap, GROUND
from game import GameScene
from match import Slot, MatchConfig, lan_config, MODE_LAYOUT
from art import draw_figure, darker
import audio
import controls
import maps as maps_mod
import net
import ui

GAME_VERSION = "1.0"
INPUT_TIMEOUT = 0.5          # αν δεν έρθουν πλήκτρα από τον guest για τόσο, στέκεται ακίνητος


def version_tag():
    """Ίδια έκδοση + ίδιοι χαρακτήρες και στους δύο υπολογιστές, αλλιώς δεν συνδέονται."""
    h = hashlib.md5(json.dumps([(c["id"], c["hp"], c["speed"]) for c in CHARACTERS]).encode()).hexdigest()
    return f"{GAME_VERSION}-{h[:8]}"


# =====================================================================
#   Στιγμιότυπα (snapshots): host -> guest
# =====================================================================
B_SKIP = {"brain", "is_player", "control", "player_id"}
M_SKIP = {"game"}
_PLAIN = {int, float, str, bool, tuple, list, type(None), set, bytes, frozenset}
_SPECS = None


def _spec_ids():
    global _SPECS
    if _SPECS is None:
        _SPECS = {}
        for c in CHARACTERS:
            _SPECS[id(c)] = ("C", c["id"])
            _SPECS[id(c["attack"])] = ("A", c["id"])
            _SPECS[id(c["super"])] = ("S", c["id"])
    return _SPECS


class _Pickler(pickle.Pickler):
    def __init__(self, f, game):
        super().__init__(f, protocol=pickle.HIGHEST_PROTOCOL)
        self.game = game
        self.bidx = {id(b): i for i, b in enumerate(game.brawlers)}
        self.specs = _spec_ids()

    def persistent_id(self, obj):
        t = type(obj)
        if t in _PLAIN:
            return None
        if t is dict:
            return self.specs.get(id(obj))
        if t is Brawler:
            return ("B", self.bidx.get(id(obj), -1))
        if obj is self.game:
            return ("G",)
        if obj is self.game.mode:
            return ("MD",)
        if isinstance(obj, (TileMap, pygame.Surface, types.FunctionType, types.MethodType,
                            types.BuiltinFunctionType)) or t.__name__ in ("BotBrain", "Combat", "Random"):
            return ("N",)
        return None


class _Unpickler(pickle.Unpickler):
    """Δέχεται ΜΟΝΟ κλάσεις του παιχνιδιού (entities, modes) – τίποτα άλλο (ασφάλεια)."""
    ALLOWED_MODULES = ("entities", "modes")
    ALLOWED_BUILTINS = ("set", "frozenset")

    def __init__(self, f, game):
        super().__init__(f)
        self.game = game

    def find_class(self, module, name):
        if module in self.ALLOWED_MODULES and module in sys.modules:
            obj = getattr(sys.modules[module], name, None)
            if isinstance(obj, type) and obj.__module__ == module:
                return obj
        if module == "builtins" and name in self.ALLOWED_BUILTINS:
            return getattr(builtins, name)
        raise pickle.UnpicklingError(f"δεν επιτρέπεται: {module}.{name}")

    def persistent_load(self, pid):
        kind = pid[0]
        g = self.game
        if kind == "B":
            return g.brawlers[pid[1]] if 0 <= pid[1] < len(g.brawlers) else None
        if kind in ("C", "A", "S"):
            c = get_character(pid[1])
            return c if kind == "C" else c["attack" if kind == "A" else "super"]
        if kind == "G":
            return g
        if kind == "MD":
            return g.mode
        if kind == "N":
            return None
        raise pickle.UnpicklingError(f"άγνωστο: {pid}")


def encode_snapshot(game):
    state = {
        "id": getattr(game, "match_id", 0),     # ποιος αγώνας (για να αγνοούνται παλιά στιγμιότυπα)
        "t": game.time,
        "b": [{k: v for k, v in b.__dict__.items() if k not in B_SKIP} for b in game.brawlers],
        "pr": game.projectiles, "lb": game.lobs, "tu": game.turrets, "cl": game.clouds,
        "fx": game.effects,
        "md": {k: v for k, v in game.mode.__dict__.items() if k not in M_SKIP},
        "bn": game.banner,
        "mp": (game.map_epoch, game.broken),
        "snd": game.sound_log,
        "end": game.end_info,
    }
    f = io.BytesIO()
    _Pickler(f, game).dump(state)
    return zlib.compress(f.getvalue(), 1)


def decode_snapshot(game, data):
    return _Unpickler(io.BytesIO(zlib.decompress(data)), game).load()


# =====================================================================
#   Ο αγώνας στον υπολογιστή του guest
# =====================================================================
class ClientGameScene(GameScene):
    def __init__(self, app, config, session, match_id=0):
        self.session = session
        self.match_id = match_id
        self.pending = None           # νεότερο στιγμιότυπο που δεν έχει εφαρμοστεί
        self.synced_broken = 0
        self.got_snapshot = False
        self.connection_lost = False
        self.local_input = PlayerInput()
        super().__init__(app, config)
        self.sound_log = None          # ο guest δεν στέλνει ήχους πουθενά

    def apply(self, data):
        st = decode_snapshot(self, data)
        if st.get("id") != self.match_id:      # στιγμιότυπο από προηγούμενο αγώνα: αγνόησέ το
            return
        hp_before = self.player.hp if self.player.alive else None
        self.time = st["t"]
        for b, s in zip(self.brawlers, st["b"]):
            b.__dict__.update(s)
        self.projectiles, self.lobs, self.turrets, self.clouds = st["pr"], st["lb"], st["tu"], st["cl"]
        self.effects = st["fx"]
        self.mode.__dict__.update(st["md"])
        self.banner = st["bn"]
        epoch, broken = st["mp"]
        if epoch != self.map_epoch:
            self.map = TileMap(self.map_info.rows)
            self.map_epoch = epoch
            self.synced_broken = 0
        if len(broken) < self.synced_broken:
            self.synced_broken = 0
        for tx, ty in broken[self.synced_broken:]:
            self.map.grid[ty][tx] = GROUND
        self.synced_broken = len(broken)
        me = self.player
        for name, x, y, vol in st["snd"]:
            if x is None:
                audio.play(name, vol)
                continue
            if name in ("hit", "hurt"):       # ο host ξεχωρίζει μόνο τον δικό του παίκτη
                name = "hurt" if me.alive and math.hypot(x - me.x, y - me.y) < me.radius + 8 else "hit"
            audio.play_at(name, x, y, self, vol)
        if hp_before is not None and me.alive and me.hp < hp_before - 1:
            controls.rumble(0.5, 0.3, 120)
        if st["end"] is not None and self.result is None:
            self.end_info = st["end"]
            self.result = self.mode.result_for(self.player, self.end_info)
            audio.play("win" if self.result[0] else "lose")
            place = 1 if self.player.alive else (self.player.place or len(self.brawlers))
            self.give_rewards(self.result[0], place)
        self.got_snapshot = True

    def update(self, dt):
        if self.pending is not None:
            data, self.pending = self.pending, None
            try:
                self.apply(data)
            except Exception as e:             # χαλασμένο στιγμιότυπο: το προσπερνάμε
                print(f"[lan] στιγμιότυπο: {e}")
        if self.banner:
            self.banner[2] -= dt
            if self.banner[2] <= 0:
                self.banner = None
        # τα πλήκτρα μου (στέλνονται στον host από το LanSession)
        inp = controls.read_input() if not (self.paused or self.result) else PlayerInput()
        self.local_input = inp
        self.aim_dir = inp.aim if (self.player.alive and inp.aim) else None
        self.update_camera(dt)

    def forfeit(self):
        if not self.result and not self.connection_lost:
            super().forfeit()

    def draw(self, screen):
        super().draw(screen)
        if not self.got_snapshot:
            ui.dim(screen, 120)
            ui.text(screen, "Συγχρονισμός με τον host...", (SCREEN_W / 2, SCREEN_H / 2), 32, WHITE,
                    center=True, shadow=True, bold=True)
        if self.connection_lost and not self.result:
            ui.dim(screen, 170)
            ui.text(screen, "Η σύνδεση με τον host χάθηκε", (SCREEN_W / 2, 300), 40, (255, 140, 140),
                    center=True, shadow=True, bold=True)
            ui.text(screen, "Enter / Esc: κεντρικό μενού", (SCREEN_W / 2, 380), 24, WHITE, center=True,
                    shadow=True)

    def handle_event(self, e):
        if self.connection_lost and not self.result:
            if e.type == pygame.KEYDOWN and (e.key in MENU_OK or e.key in MENU_BACK):
                self.exit()
            return
        super().handle_event(e)


# =====================================================================
#   Η σύνδεση (ζει όσο είσαι σε LAN: lobby + αγώνες)
# =====================================================================
class LanSession:
    def __init__(self, app, role):
        self.app = app
        self.role = role                     # "host" | "guest"
        self.conn = None
        self.server = None
        self.finder = None
        self.connecting = None               # ουρά από net.connect_async
        self.peer = None                     # {"name", "char", "power"} του άλλου
        self.game = None                     # ο αγώνας που τρέχει
        self.notice = None                   # (κείμενο, χρώμα) για τις οθόνες LAN
        self.lobby = {}                      # guest: οι ρυθμίσεις του host
        self.match_id = 0                    # αυξάνεται σε κάθε νέο αγώνα
        self.game_conn = None                # host: η σύνδεση του guest που παίζει στον τωρινό αγώνα
        self.last_input = 0.0
        self.host_ip = None
        self.snap_bytes = 0
        self.snap_count = 0
        a = app
        default = a.last_map() if a.maps() else None
        self.settings = {"mode": default.mode if default else MODE_ORDER[0],
                         "map": default.path if default else None, "same_team": True}
        if role == "host":
            self.server = net.Host(a.profile.name)
            self.host_ip = net.local_ip()
            if self.server.error:
                self.notice = (self.server.error, (255, 140, 140))
        else:
            self.finder = net.Finder()

    # ---------- βοηθητικά ----------
    def me(self):
        a = self.app
        cid = a.selected_char
        return {"name": a.profile.name, "char": cid, "power": a.profile.power_of(cid)}

    def maps_of_mode(self):
        return [m for m in self.app.maps() if m.mode == self.settings["mode"]]

    def current_map(self):
        ms = self.maps_of_mode()
        return next((m for m in ms if m.path == self.settings["map"]), ms[0] if ms else None)

    def connected(self):
        return self.conn is not None and self.conn.alive

    # ---------- host ----------
    def lobby_message(self):
        m = self.current_map()
        me = self.me()
        return {"t": "lobby", "host": me, "mode": self.settings["mode"], "map": m.name if m else "?",
                "same_team": self.settings["same_team"],
                "difficulty": self.app.prefs.get("bot_difficulty", "normal"),
                "guest": self.peer}

    def send_lobby(self):
        if self.role == "host" and self.connected() and self.peer:
            self.conn.send(self.lobby_message())

    def start_match(self):
        """Host: ξεκινάει αγώνα και για τους δύο."""
        if not (self.connected() and self.peer):
            return False
        m = self.current_map()
        if m is None:
            return False
        me, p = self.me(), self.peer
        cfg = lan_config(self.settings["mode"], m, (me["char"], me["name"], me["power"]),
                         (p["char"], p["name"], p["power"]), same_team=self.settings["same_team"],
                         difficulty=self.app.prefs.get("bot_difficulty", "normal"))
        cfg.on_exit = self.leave
        cfg.on_restart = self.back_to_lobby
        self.match_id += 1
        self.game_conn = self.conn
        self.conn.send({"t": "start", "id": self.match_id, "mode": cfg.mode, "seed": cfg.seed, "difficulty": cfg.difficulty,
                        "map": {"name": m.name, "mode": m.mode, "theme": m.theme, "rows": m.rows},
                        "slots": [asdict(s) for s in cfg.slots]})
        self.app.start_config(cfg)
        self.game = self.app.scene
        self.game.match_id = self.match_id
        self.last_input = time.time()
        return True

    def back_to_lobby(self):
        if self.role == "host":
            if self.connected():
                self.conn.send({"t": "lobby_back"})
            self.game = None
            self.app.scene = LobbyScene(self.app, self)
            self.send_lobby()
        else:
            self.game = None
            self.app.scene = LobbyScene(self.app, self)

    def guest_left(self, why):
        name = self.peer["name"] if self.peer else "Ο guest"
        self.peer = None
        self.conn = None
        self.notice = (f"{name} αποσυνδέθηκε", (255, 170, 120))
        g = self.game
        if g is not None and g is self.app.scene and not g.result:
            from ai import BotBrain
            for b in g.brawlers:
                if b.control == "remote":
                    b.control = "bot"
                    b.brain = BotBrain(b, random.Random(), g.config.difficulty)
            g.show_banner(f"{name} αποσυνδέθηκε – τον παίζει bot", (255, 170, 120), 3.0)

    # ---------- guest ----------
    def connect(self, ip, port=net.PORT):
        self.connecting = net.connect_async(ip, port)
        self.notice = (f"Σύνδεση στο {ip}...", YELLOW)
        self.app.prefs["last_ip"] = ip
        self.app.save_prefs()

    def send_char(self):
        if self.role == "guest" and self.connected():
            me = self.me()
            self.conn.send({"t": "char", "char": me["char"], "power": me["power"], "name": me["name"]})

    def start_as_guest(self, msg):
        info = maps_mod.MapInfo(msg["map"], None, True)
        slots = []
        for s in msg["slots"]:
            slot = Slot(**{k: s[k] for k in ("team", "char_id", "name", "control", "player_id", "power")})
            if slot.player_id == 0:
                slot.control = "remote"
            elif slot.player_id == 1:
                slot.control = "local"
            slots.append(slot)
        cfg = MatchConfig(msg["mode"], info, slots, int(msg["seed"]), msg.get("difficulty", "normal"), lan=True)
        cfg.on_exit = self.leave
        cfg.on_restart = self.back_to_lobby
        self.conn.latest_snapshot()           # πέτα ό,τι παλιό έχει μείνει
        self.game = ClientGameScene(self.app, cfg, self, int(msg.get("id", 0)))
        self.app.scene = self.game

    # ---------- κάθε frame ----------
    def poll(self, dt):
        a = self.app
        if self.role == "host" and self.server and self.server.alive:
            for c in self.server.new_connections():
                if self.connected():
                    c.send({"t": "reject", "why": "Ο host έχει ήδη παίκτη"})
                    c.close()
                else:
                    self.conn = c
                    self.peer = None
        if self.connecting is not None:
            try:
                kind, val = self.connecting.get_nowait()
            except Exception:
                kind = None
            if kind == "ok":
                self.connecting = None
                self.conn = val
                me = self.me()
                self.conn.send({"t": "hello", "ver": version_tag(), **me})
                self.notice = ("Συνδέθηκε! Περιμένουμε τον host...", (130, 255, 150))
            elif kind == "error":
                self.connecting = None
                self.notice = (f"Δεν έγινε σύνδεση: {val}", (255, 140, 140))
        if self.conn is None:
            g = self.game
            if self.role == "host" and g is not None and g.sound_log is not None:
                g.sound_log.clear()
            return
        for kind, msg in self.conn.messages():
            if kind == "closed":
                self.on_closed(msg)
                return
            t = msg.get("t")
            if self.role == "host":
                self.host_message(t, msg)
            else:
                self.guest_message(t, msg)
            if self.conn is None:
                return
        if self.role == "host":
            g = self.game
            if g is not None and g is a.scene:
                if self.peer and time.time() - self.last_input > INPUT_TIMEOUT:
                    g.remote_inputs[1] = PlayerInput()
                if self.connected() and self.conn is self.game_conn:
                    data = encode_snapshot(g)
                    self.snap_bytes += len(data)
                    self.snap_count += 1
                    self.conn.send_snapshot(data)
                g.sound_log.clear()
        else:
            g = self.game
            if g is not None and g is a.scene:
                data = self.conn.latest_snapshot()
                if data is not None:
                    g.pending = data
                if self.connected() and not g.result:
                    i = g.local_input
                    self.conn.send({"t": "in", "m": [round(i.move[0], 3), round(i.move[1], 3)],
                                    "a": [round(i.aim[0], 3), round(i.aim[1], 3)] if i.aim else None,
                                    "at": bool(i.attack), "su": bool(i.super)})

    def host_message(self, t, msg):
        if t == "hello":
            if msg.get("ver") != version_tag():
                self.conn.send({"t": "reject", "why": "Διαφορετική έκδοση παιχνιδιού στους δύο υπολογιστές"})
                self.conn.close()
                self.conn = None
                self.notice = ("Κάποιος προσπάθησε να μπει με άλλη έκδοση του παιχνιδιού", (255, 140, 140))
                return
            self.peer = {"name": str(msg.get("name", "Guest"))[:16], "char": _valid_char(msg.get("char")),
                         "power": _clamp_power(msg.get("power"))}
            self.conn.send({"t": "welcome"})
            self.notice = (f"Μπήκε ο {self.peer['name']}!", (130, 255, 150))
            audio.play("unlock")
            self.send_lobby()
        elif t == "char" and self.peer:
            self.peer.update(char=_valid_char(msg.get("char")), power=_clamp_power(msg.get("power")),
                             name=str(msg.get("name", self.peer["name"]))[:16])
            self.send_lobby()
        elif t == "in" and self.game is not None:
            inp = PlayerInput()
            try:
                mx, my = msg.get("m") or (0, 0)
                inp.move = (max(-1.0, min(1.0, float(mx))), max(-1.0, min(1.0, float(my))))
                aim = msg.get("a")
                if aim:
                    ax, ay = float(aim[0]), float(aim[1])
                    if math.hypot(ax, ay) > 0.01:
                        inp.aim = (ax, ay)
            except (TypeError, ValueError):
                pass
            inp.attack, inp.super = bool(msg.get("at")), bool(msg.get("su"))
            self.game.remote_inputs[1] = inp
            self.last_input = time.time()
        elif t == "bye":
            self.on_closed("έφυγε")

    def guest_message(self, t, msg):
        if t == "welcome":
            self.notice = ("Συνδέθηκες! Περιμένουμε τον host να ξεκινήσει", (130, 255, 150))
            if self.finder:
                self.finder.close()
                self.finder = None
            self.app.scene = LobbyScene(self.app, self)
        elif t == "reject":
            self.notice = (msg.get("why", "Ο host δεν σε δέχτηκε"), (255, 140, 140))
            self.conn.close()
            self.conn = None
        elif t == "lobby":
            self.lobby = msg
        elif t == "start":
            try:
                self.start_as_guest(msg)
            except (KeyError, TypeError, ValueError) as e:
                self.notice = (f"Λάθος δεδομένα αγώνα: {e}", (255, 140, 140))
        elif t == "lobby_back":
            self.notice = ("Ο host γύρισε στο lobby", (200, 220, 240))
        elif t == "bye":
            self.on_closed("ο host έφυγε")

    def on_closed(self, why):
        if self.role == "host":
            self.guest_left(why)
            return
        self.conn = None
        g = self.game
        if g is not None and g is self.app.scene:
            g.connection_lost = True
        else:
            self.close()
            self.app.open_main_menu()
            self.app.scene.msg = ("Η σύνδεση με τον host έκλεισε", 3.0)

    # ---------- τέλος ----------
    def leave(self):
        """Έξοδος από το LAN (από αγώνα ή lobby) -> κεντρικό μενού."""
        self.close()
        self.app.open_main_menu()

    def close(self):
        if self.conn is not None:
            try:
                self.conn.send({"t": "bye"})
            except Exception:
                pass
            self.conn.close()
            self.conn = None
        if self.server:
            self.server.close()
            self.server = None
        if self.finder:
            self.finder.close()
            self.finder = None
        if self.app.lan is self:
            self.app.lan = None


def _valid_char(cid):
    ids = {c["id"] for c in CHARACTERS}
    return cid if cid in ids else CHARACTERS[0]["id"]


def _clamp_power(p):
    try:
        return max(1, min(11, int(p)))
    except (TypeError, ValueError):
        return 1


# =====================================================================
#   Οθόνες
# =====================================================================
def _player_card(screen, rect, who, label, color, t):
    ui.panel(screen, rect, (30, 34, 64), color, width=3)
    if who:
        c = get_character(who["char"])
        rc = RARITY_COLORS[c["rarity"]]
        cx, cy = rect.x + 60, rect.centery
        pygame.draw.circle(screen, darker(rc, 0.45), (cx, cy), 42)
        draw_figure(screen, cx, cy, 28, c, (0.8, 0.4), t=t)
        ui.text(screen, label, (rect.x + 118, rect.y + 14), 16, color, bold=True)
        ui.text(screen, who["name"], (rect.x + 118, rect.y + 36), 24, WHITE, bold=True)
        ui.text(screen, f"{c['name']}  •  Power {who.get('power', 1)}", (rect.x + 118, rect.y + 70), 17, rc,
                bold=True)
    else:
        dots = "." * (1 + int(t * 2) % 3)
        ui.text(screen, label, (rect.x + 20, rect.y + 14), 16, color, bold=True)
        ui.text(screen, "Περιμένω παίκτη" + dots, (rect.x + 20, rect.y + 44), 24, (200, 200, 220), bold=True)


def _teams_text(mode, same):
    if mode == "last_stand":
        return "Όλοι εναντίον όλων (εσείς οι 2 + 6 bots)"
    if mode == "duel":
        return "Ο ένας εναντίον του άλλου"
    return "Ίδια ομάδα (+ bots)" if same else "Αντίπαλοι (+ bots)"


class LobbyScene:
    """Το "δωμάτιο" πριν από τον αγώνα. Ο host αλλάζει ρυθμίσεις και πατάει ΕΝΑΡΞΗ."""

    def __init__(self, app, session, sel=0):
        self.app = app
        self.s = session
        self.sel = sel
        self.time = 0.0

    def items(self):
        if self.s.role == "host":
            return ["mode", "map", "teams", "diff", "char", "start", "exit"]
        return ["char", "exit"]

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        items = self.items()
        self.sel = min(self.sel, len(items) - 1)
        item = items[self.sel]
        s = self.s
        if e.key in MENU_UP:
            self.sel = (self.sel - 1) % len(items)
        elif e.key in MENU_DOWN:
            self.sel = (self.sel + 1) % len(items)
        elif e.key in (pygame.K_TAB, pygame.K_c):
            self.open_chars()
        elif e.key in MENU_LEFT or e.key in MENU_RIGHT or (e.key in MENU_OK and item in ("mode", "map", "teams",
                                                                                          "diff")):
            step = -1 if e.key in MENU_LEFT else 1
            if s.role != "host":
                return
            if item == "mode":
                i = (MODE_ORDER.index(s.settings["mode"]) + step) % len(MODE_ORDER)
                s.settings["mode"] = MODE_ORDER[i]
                ms = s.maps_of_mode()
                s.settings["map"] = ms[0].path if ms else None
            elif item == "map":
                ms = s.maps_of_mode()
                if ms:
                    cur = s.current_map()
                    i = (ms.index(cur) + step) % len(ms) if cur in ms else 0
                    s.settings["map"] = ms[i].path
            elif item == "teams":
                s.settings["same_team"] = not s.settings["same_team"]
            elif item == "diff":
                keys = ["easy", "normal", "hard"]
                cur = self.app.prefs.get("bot_difficulty", "normal")
                self.app.prefs["bot_difficulty"] = keys[(keys.index(cur) + step) % 3] if cur in keys else "normal"
                self.app.save_prefs()
            s.send_lobby()
        elif e.key in MENU_OK:
            if item == "char":
                self.open_chars()
            elif item == "start":
                if not s.start_match():
                    s.notice = ("Περίμενε να συνδεθεί ο άλλος παίκτης", (255, 200, 120))
            elif item == "exit":
                s.leave()
        elif e.key in MENU_BACK:
            s.leave()

    def open_chars(self):
        a, s = self.app, self.s

        def back():
            a.scene = LobbyScene(a, s, self.sel)
            s.send_lobby()
            s.send_char()
        a.open_char_select(back=back)

    def update(self, dt):
        self.time += dt

    def draw(self, screen):
        s = self.s
        a = self.app
        ui.gradient(screen, (24, 60, 90), (10, 14, 30))
        host = s.role == "host"
        ui.text(screen, "LAN: HOST" if host else "LAN: JOIN", (40, 24), 38, WHITE, shadow=True, bold=True)
        if host:
            ip = s.host_ip or "?"
            ui.text(screen, f"Η IP σου: {ip}", (SCREEN_W - 40, 26), 26, YELLOW, right=True, shadow=True, bold=True)
            ui.text(screen, "Στον άλλο υπολογιστή: Κεντρικό μενού -> LAN: Join", (SCREEN_W - 40, 60), 16,
                    (200, 220, 240), right=True)
        # παίκτες
        me = s.me()
        other = s.peer if host else (s.lobby.get("host") if s.lobby else None)
        _player_card(screen, pygame.Rect(40, 96, 560, 120), me, "ΕΣΥ" + (" (host)" if host else ""),
                     (120, 200, 255), self.time)
        _player_card(screen, pygame.Rect(40, 230, 560, 120), other, "ΑΛΛΟΣ ΠΑΙΚΤΗΣ" + ("" if host else " (host)"),
                     (255, 150, 120), self.time)
        # ρυθμίσεις
        if host:
            m = s.current_map()
            mode = s.settings["mode"]
            values = {"mode": MODES[mode][0], "map": m.name if m else "(καμία πίστα)",
                      "teams": _teams_text(mode, s.settings["same_team"]),
                      "diff": {"easy": "Εύκολα", "normal": "Κανονικά", "hard": "Δύσκολα"}.get(
                          a.prefs.get("bot_difficulty", "normal"), "Κανονικά")}
        else:
            lb = s.lobby or {}
            mode = lb.get("mode", MODE_ORDER[0])
            m = None
            values = {"mode": MODES.get(mode, ("?",))[0], "map": lb.get("map", "?"),
                      "teams": _teams_text(mode, lb.get("same_team", True)),
                      "diff": {"easy": "Εύκολα", "normal": "Κανονικά", "hard": "Δύσκολα"}.get(
                          lb.get("difficulty", "normal"), "Κανονικά")}
        labels = {"mode": "Mode", "map": "Πίστα", "teams": "Ομάδες", "diff": "Δυσκολία bots",
                  "char": "Ο χαρακτήρας μου", "start": "ΕΝΑΡΞΗ ΑΓΩΝΑ", "exit": "Έξοδος από LAN"}
        x, w = 640, 600
        rows = ["mode", "map", "teams", "diff"]
        y = 96
        items = self.items()
        for key in rows:
            sel = host and items[self.sel] == key
            rect = pygame.Rect(x, y, w, 46)
            ui.panel(screen, rect, (70, 84, 150) if sel else (34, 40, 74), WHITE if sel else (80, 90, 140),
                     width=3 if sel else 2)
            ui.text(screen, labels[key], (x + 16, y + 12), 19, (200, 210, 230), bold=True)
            val = values[key]
            if sel:
                val = f"<  {val}  >"
            col = MODES[mode][1] if key == "mode" else YELLOW
            ui.text(screen, val, (rect.right - 16, y + 12), 19, col, right=True, bold=True)
            y += 54
        if m is not None:
            prev = m.preview(a.theme_for(m), 180, 150)
            screen.blit(prev, (x + w - prev.get_width(), y + 6))
        y = 380
        for key in [k for k in items if k not in rows]:
            sel = items[self.sel] == key
            rect = pygame.Rect(40, y, 560, 50)
            enabled = not (key == "start" and not (s.connected() and s.peer))
            col = (70, 84, 150) if sel else (34, 40, 74)
            if key == "start" and enabled:
                col = (60, 150, 80) if sel else (40, 100, 56)
            ui.panel(screen, rect, col, WHITE if sel else (80, 90, 140), width=3 if sel else 2)
            ui.text(screen, labels[key], rect.center, 22, WHITE if enabled else (140, 140, 160), center=True,
                    bold=True)
            y += 60
        status = s.notice
        if not host and not status:
            status = ("Περιμένουμε τον host να ξεκινήσει τον αγώνα...", (200, 220, 240))
        if status:
            ui.text(screen, status[0], (SCREEN_W / 2, SCREEN_H - 70), 20, status[1], center=True, shadow=True,
                    bold=True)
        pad = controls.has_controller()
        if host:
            hint = ("Πάνω/Κάτω: επιλογή   Αριστερά/Δεξιά: αλλαγή   X: OK   Τρίγωνο: χαρακτήρας   O: έξοδος" if pad
                    else "Πάνω/Κάτω: επιλογή   Αριστερά/Δεξιά: αλλαγή   Enter: OK   C: χαρακτήρας   Esc: έξοδος")
        else:
            hint = "Τρίγωνο: χαρακτήρας   O: έξοδος" if pad else "C: χαρακτήρας   Esc: έξοδος"
        ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 30), 17, (210, 210, 220), center=True, shadow=True)


class JoinScene:
    """Guest: βρες host στο δίκτυο ή γράψε την IP του."""

    def __init__(self, app, session):
        self.app = app
        self.s = session
        self.sel = 0
        self.time = 0.0

    def options(self):
        opts = [("host", h) for h in self.s.finder.hosts()] if self.s.finder else []
        # ίδιος host από loopback και από το δίκτυο: κράτα μόνο τη διεύθυνση δικτύου
        names = {h[1] for k, h in opts if not h[0].startswith("127.")}
        opts = [(k, h) for k, h in opts if not (h[0].startswith("127.") and h[1] in names)]
        last = self.app.prefs.get("last_ip")
        if last:
            opts.append(("last", last))
        opts.append(("type", None))
        opts.append(("back", None))
        return opts

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        opts = self.options()
        self.sel = min(self.sel, len(opts) - 1)
        if e.key in MENU_UP:
            self.sel = (self.sel - 1) % len(opts)
        elif e.key in MENU_DOWN:
            self.sel = (self.sel + 1) % len(opts)
        elif e.key in MENU_OK:
            if self.s.connecting is not None:
                return
            kind, val = opts[self.sel]
            if kind == "host":
                self.s.connect(val[0], val[2])
            elif kind == "last":
                self.s.connect(val)
            elif kind == "type":
                from osk import TextInputScene
                a = self.app

                def done(text):
                    a.scene = self
                    if text:
                        self.s.connect(text.strip())
                a.scene = TextInputScene(a, "IP του host (π.χ. 192.168.1.5)", a.prefs.get("last_ip", ""), done,
                                         max_len=15, kind="ip", allowed=set("0123456789."))
            elif kind == "back":
                self.s.leave()
        elif e.key in MENU_BACK:
            self.s.leave()

    def update(self, dt):
        self.time += dt

    def draw(self, screen):
        ui.gradient(screen, (24, 60, 90), (10, 14, 30))
        ui.text(screen, "LAN: JOIN", (40, 24), 38, WHITE, shadow=True, bold=True)
        ui.text(screen, "Οι δύο υπολογιστές πρέπει να είναι στο ίδιο Wi-Fi. Στον άλλο: LAN: Host.", (40, 76), 18,
                (200, 220, 240))
        opts = self.options()
        y = 120
        n_hosts = sum(1 for k, _ in opts if k == "host")
        if n_hosts == 0:
            dots = "." * (1 + int(self.time * 2) % 3)
            ui.text(screen, "Ψάχνω host στο δίκτυο" + dots, (40, y), 22, (200, 200, 220), bold=True)
            y += 40
        for i, (kind, val) in enumerate(opts):
            sel = i == self.sel
            rect = pygame.Rect(40, y, 700, 50)
            ui.panel(screen, rect, (70, 84, 150) if sel else (34, 40, 74), WHITE if sel else (80, 90, 140),
                     width=3 if sel else 2)
            if kind == "host":
                ui.text(screen, f"{val[1]}", (rect.x + 18, y + 12), 22, YELLOW, bold=True)
                ui.text(screen, val[0], (rect.right - 18, y + 14), 19, (200, 220, 240), right=True)
            else:
                label = {"last": f"Τελευταία IP: {val}", "type": "Γράψε IP με το χέρι",
                         "back": "Πίσω"}[kind]
                ui.text(screen, label, (rect.x + 18, y + 12), 22, WHITE, bold=True)
            y += 58
        if self.s.finder is not None and self.s.finder.error:
            ui.text(screen, "Η αυτόματη εύρεση δεν δουλεύει εδώ – γράψε την IP του host", (40, SCREEN_H - 110),
                    18, (255, 200, 120), bold=True)
        if self.s.notice:
            ui.text(screen, self.s.notice[0], (SCREEN_W / 2, SCREEN_H - 70), 20, self.s.notice[1], center=True,
                    shadow=True, bold=True)
        pad = controls.has_controller()
        hint = "X: σύνδεση   O: πίσω" if pad else "Enter: σύνδεση   Esc: πίσω"
        ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 30), 17, (210, 210, 220), center=True, shadow=True)
