"""Η σκηνή του αγώνα: χάρτης, κάμερα, μαχητές, βλήματα, θάμνοι – και το mode (modes.py).

Ο αγώνας στήνεται από ένα MatchConfig (match.py): κάθε θέση είναι "local" (εσύ), "remote"
(ο άλλος υπολογιστής στο LAN, Φάση 9) ή "bot". Ο "remote" παίκτης κινείται από
self.remote_inputs[player_id] (ένα controls.Input) – ακριβώς όπως ο local από το πληκτρολόγιο/controller.
"""
import math
import random

import pygame

from settings import (TILE, BG_COLOR, WHITE, YELLOW, SCREEN_W, SCREEN_H,
                      BUSH_REVEAL_DIST, MODES, THEMES)
from tilemap import TileMap
from entities import Brawler, Particle, FloatText, RingFx, alpha_circle
from characters import get_character
from combat import Combat, aim_distance
from ai import BotBrain
from match import MODE_LAYOUT
from modes import make_mode
import admin
import audio
import controls
from controls import MENU_UP, MENU_DOWN, MENU_OK
import ui


class GameScene:
    PAUSE_ITEMS = ["Συνέχεια", "Έξοδος στο μενού (μετράει ήττα)"]

    def __init__(self, app, config):
        self.app = app
        self.config = config
        self.map_info = config.map_info
        self.remote_inputs = {}       # LAN: player_id -> controls.Input
        self.map_epoch = 0            # LAN: αυξάνεται όταν ξαναφτιάχνεται η πίστα (νέος γύρος Duel)
        self.broken = []              # LAN: σπασμένα tiles (για τον guest)
        self.sound_log = [] if config.lan else None     # LAN: ήχοι που στέλνονται στον guest
        self.end_info = None
        self.reset()

    # ---------- στήσιμο αγώνα ----------
    def reset(self):
        cfg = self.config
        self.rng = random.Random(cfg.seed)
        self.map = self._make_map()
        self.theme = THEMES[self.app.theme_for(self.map_info)]
        self.combat = Combat(self)
        self.brawlers = []
        self.player = None
        for slot in cfg.slots:
            b = Brawler(get_character(slot.char_id), 0, 0, team=slot.team, name=slot.name,
                        is_player=(slot.control == "local" and self.player is None),
                        power=getattr(slot, "power", 1))
            b.control = slot.control
            b.player_id = slot.player_id
            if slot.control == "bot":
                b.brain = BotBrain(b, random.Random(self.rng.random()), cfg.difficulty)
            if b.is_player:
                self.player = b
            self.brawlers.append(b)
        if self.player is None:          # (δεν θα συμβεί – ασφάλεια)
            self.player = self.brawlers[0]
        self.assign_spawns()
        self.clear_world()
        self.effects = []
        self.time = 0.0
        self.paused = False
        self.pause_sel = 0
        admin.start_match(self)     # Admin έκδοση: cheats (όχι στο LAN)
        self.result = None          # None ή (νίκη: True/False/None, τίτλος, λεπτομέρεια)
        self.reward = None          # ανταμοιβές (τρόπαια, coins, credits) – από savegame.apply_match
        self.aim_dir = None         # χειροκίνητη στόχευση (δεξί stick) για το βέλος στόχευσης
        self.frozen = None          # [χρόνος, callback] – π.χ. μετά από γκολ / τέλος γύρου
        self.banner = None          # [κείμενο, χρώμα, χρόνος, συνολικός χρόνος]
        self.mode = make_mode(self, cfg.mode)
        self.mode.setup()
        self.cam_x, self.cam_y = self.player.x - SCREEN_W / 2, self.player.y - SCREEN_H / 2

    def assign_spawns(self):
        m = self.map
        rng = random.Random(self.config.seed + 7)
        if MODE_LAYOUT.get(self.config.mode, {}).get("ffa", True):
            spots = m.spawns[:] or (m.team_spawns[0] + m.team_spawns[1])
            rng.shuffle(spots)
            for i, b in enumerate(self.brawlers):
                b.spawn = spots[i] if i < len(spots) else m.random_open_point(rng)
        else:
            for team in (0, 1):
                spots = sorted(m.team_spawns[team])
                members = [b for b in self.brawlers if b.team == team]
                for i, b in enumerate(members):
                    b.spawn = spots[i % len(spots)] if spots else m.random_open_point(rng)
        for b in self.brawlers:
            b.x, b.y = b.spawn

    def clear_world(self):
        self.projectiles = []
        self.lobs = []
        self.turrets = []
        self.clouds = []

    def reset_round(self, new_map=False, reset_super=False):
        """Νέος γύρος (Duel) ή επανεκκίνηση μετά από γκολ (Arena Ball): όλοι πίσω στη θέση τους."""
        if new_map:
            self.map = self._make_map()
        self.clear_world()
        for b in self.brawlers:
            self.revive(b, keep_super=not reset_super)

    def revive(self, b, keep_super=True):
        b.revive(*b.spawn, keep_super=keep_super)
        if b.brain:
            b.brain = BotBrain(b, b.brain.rng, b.brain.difficulty)
        self.effects.append(RingFx(b.x, b.y, 50, b.color, 0.5))

    def freeze(self, duration, text, color, callback):
        self.frozen = [duration, callback]
        self.show_banner(text, color, duration)

    def show_banner(self, text, color, duration=1.5):
        self.banner = [text, color, duration, duration]

    def _make_map(self):
        tm = TileMap(self.map_info.rows)
        self.map_epoch += 1
        self.broken = []

        def broke(tx, ty):
            self.broken.append((tx, ty))
            audio.play_at("break", (tx + 0.5) * TILE, (ty + 0.5) * TILE, self, 0.8)
        tm.on_break = broke
        return tm

    @property
    def ui_sounds(self):
        return self.paused or self.result is not None

    def restart(self):
        if self.config.on_restart:
            self.config.on_restart()
        elif self.config.lan or self.config.practice:
            self.reset()
        else:
            self.app.start_match(self.map_info, self.config.mode)

    # ---------- ποιος φαίνεται σε ποιον (θάμνοι, αορατότητα) ----------
    def is_visible_to(self, target, viewer):
        if target.team == viewer.team:
            return True
        hidden = target.invis_t > 0 or self.map.in_bush(target.x, target.y)
        if not hidden or target.reveal > 0:
            return True
        r = BUSH_REVEAL_DIST * TILE
        for o in self.brawlers:
            if o.alive and o.team == viewer.team and \
                    math.hypot(o.x - target.x, o.y - target.y) < r:
                return True
        return False

    # ---------- αναζήτηση στόχων ----------
    def enemies_of(self, b):
        return [o for o in self.brawlers if o.alive and o.team != b.team]

    def targets_of(self, b, visible_only=False):
        """Εχθροί + εχθρικοί πυργίσκοι (όσοι δεν είναι στον αέρα)."""
        out = [o for o in self.brawlers if o.alive and o.team != b.team and o.leap_height < 30
               and (not visible_only or self.is_visible_to(o, b))]
        out += [t for t in self.turrets if t.alive and t.team != b.team]
        return out

    def nearest_enemy(self, x, y, owner, max_d, need_los=False):
        best, bd = None, max_d
        for o in self.brawlers:
            if not o.alive or o.team == owner.team or not self.is_visible_to(o, owner):
                continue
            d = math.hypot(o.x - x, o.y - y)
            if d < bd and (not need_los or self.map.line_clear(x, y, o.x, o.y)):
                best, bd = o, d
        return best

    def auto_target(self, b, rng_px):
        best, best_d, best_los = None, rng_px, False
        for o in self.brawlers:
            if o is b or not o.alive or o.team == b.team or not self.is_visible_to(o, b):
                continue
            d = math.hypot(o.x - b.x, o.y - b.y)
            if d > rng_px:
                continue
            los = self.map.line_clear(b.x, b.y, o.x, o.y)
            # προτίμησε στόχους χωρίς τοίχο στη μέση
            if best is None or (los and not best_los) or (los == best_los and d < best_d):
                best, best_d, best_los = o, d, los
        return best

    def fire(self, b, direction, is_super, dist=None):
        return self.combat.fire(b, direction, is_super, dist)

    # ---------- γεγονότα ----------
    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        if self.result:
            if e.key in MENU_OK:
                self.restart()
            elif e.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                self.exit()
            return
        if e.key == pygame.K_ESCAPE:
            self.paused = not self.paused
            self.pause_sel = 0
            return
        if self.paused:
            if e.key == pygame.K_BACKSPACE:          # Circle/πίσω: συνέχεια
                self.paused = False
            elif e.key in MENU_UP:
                self.pause_sel = (self.pause_sel - 1) % len(self.PAUSE_ITEMS)
            elif e.key in MENU_DOWN:
                self.pause_sel = (self.pause_sel + 1) % len(self.PAUSE_ITEMS)
            elif e.key in MENU_OK:
                if self.pause_sel == 0:
                    self.paused = False
                else:
                    self.forfeit()
                    self.exit()

    # ---------- ενημέρωση ----------
    def update(self, dt):
        if self.paused and not self.config.lan:     # στο LAN ο αγώνας δεν σταματάει ποτέ
            return
        for fx in self.effects:
            fx.update(dt)
        self.effects = [f for f in self.effects if f.alive]
        if self.banner:
            self.banner[2] -= dt
            if self.banner[2] <= 0:
                self.banner = None
        if self.result:
            return
        if self.frozen:                       # μικρή παύση (γκολ, τέλος γύρου)
            self.frozen[0] -= dt
            if self.frozen[0] <= 0:
                cb = self.frozen[1]
                self.frozen = None
                cb()
            self.update_camera(dt)
            return
        self.time += dt

        # παίκτες: local από πληκτρολόγιο/controller, remote από το δίκτυο, bots από AI
        self.aim_dir = None
        for b in self.brawlers:
            if not b.alive:
                continue
            if b is self.player and b.brain is None:
                inp = controls.PlayerInput() if self.paused else controls.read_input()
                self.apply_input(b, inp, dt, local=True)
            elif b.control == "remote":
                inp = self.remote_inputs.get(b.player_id)
                if inp is not None:
                    self.apply_input(b, inp, dt)
            elif b.brain:
                b.brain.update(dt, self)
        for b in self.brawlers:
            b.update(dt, self.time)
        self.combat.update_motion(dt)
        self.combat.update_bursts(dt)
        self.combat.update_status(dt)
        for lst in (self.lobs, self.turrets, self.clouds):
            for obj in lst:
                obj.update(dt, self)
        self.lobs = [o for o in self.lobs if o.alive]
        self.turrets = [o for o in self.turrets if o.alive]
        self.clouds = [o for o in self.clouds if o.alive]
        self.update_projectiles(dt)
        admin.after_update(self)
        self.mode.update(dt)
        self.update_respawns(dt)
        self.check_end()
        self.update_camera(dt)

    def apply_input(self, b, inp, dt, local=False):
        """Ίδια λογική για τον τοπικό παίκτη και τον παίκτη του άλλου υπολογιστή."""
        b.attack_held, b.super_held = bool(inp.attack), bool(inp.super)
        b.move(inp.move[0], inp.move[1], dt, self.map)
        if inp.aim and b.can_act:            # δεξί stick: κοιτάει εκεί που στοχεύεις
            mag = math.hypot(*inp.aim)
            b.facing = (inp.aim[0] / mag, inp.aim[1] / mag)
            if local:
                self.aim_dir = inp.aim
        if inp.super and self.fire(b, inp.aim, is_super=True):
            pass
        elif inp.attack:
            self.fire(b, inp.aim, is_super=False)

    def update_respawns(self, dt):
        if not self.mode.respawn_time:
            return
        for b in self.brawlers:
            if not b.alive:
                b.respawn_t -= dt
                if b.respawn_t <= 0:
                    self.revive(b)

    def update_projectiles(self, dt):
        current, self.projectiles = self.projectiles, []   # νέα βλήματα (π.χ. από split) μπαίνουν εδώ
        keep = []
        for pr in current:
            for (tx, ty) in pr.update(dt, self):
                self.on_tile_broken(tx, ty)
            if pr.alive:
                self.collide(pr)
            if pr.alive:
                keep.append(pr)
            else:
                self.spawn_hit_fx(pr.x, pr.y, pr.color, 4)
                if pr.splits:
                    self.combat.split(pr)
        self.projectiles = keep + self.projectiles

    def collide(self, pr):
        for b in self.brawlers:
            if not b.alive or b.team == pr.team or id(b) in pr.hit or b.leap_height > 30:
                continue
            if math.hypot(b.x - pr.x, b.y - pr.y) < b.radius + pr.radius:
                pr.hit.add(id(b))
                self.combat.deal_damage(b, pr.damage, pr.owner, pr.effect, pr.is_super,
                                        (pr.x - pr.vx * 0.05, pr.y - pr.vy * 0.05),
                                        charge=not pr.no_charge)
                self.spawn_hit_fx(pr.x, pr.y, pr.color, 6)
                if not pr.pierce:
                    pr.alive = False
                    return
        for t in self.turrets:
            if t.alive and t.team != pr.team and id(t) not in pr.hit and \
                    math.hypot(t.x - pr.x, t.y - pr.y) < t.radius + pr.radius:
                pr.hit.add(id(t))
                t.hp -= pr.damage
                if not pr.pierce:
                    pr.alive = False
                    return

    def on_tile_broken(self, tx, ty):
        bx, by = (tx + 0.5) * TILE, (ty + 0.5) * TILE
        for _ in range(14):
            self.effects.append(Particle(bx, by, self.theme["crate"], speed=260, life=0.6, size=9))

    def spawn_hit_fx(self, x, y, color, n):
        for _ in range(n):
            self.effects.append(Particle(x, y, color))

    def on_death(self, b, killer):
        audio.play_at("death", b.x, b.y, self)
        for _ in range(25):
            self.effects.append(Particle(b.x, b.y, b.color, speed=320, life=0.7, size=8))
        b.motion = None
        b.burst_queue.clear()
        if self.mode.respawn_time:
            b.place = None
            b.respawn_t = self.mode.respawn_time
        else:
            b.place = sum(1 for o in self.brawlers if o.alive) + 1
        if killer is not None and killer.is_player and b is not killer:
            self.effects.append(FloatText(b.x, b.y - 80, "ΕΞΟΝΤΩΣΗ!", (255, 90, 90), 1.2))
        self.mode.on_death(b, killer)

    def check_end(self):
        end = self.mode.check_end()
        if end is not None:
            self.end_info = end
            self.result = self.mode.result_for(self.player, end)
            audio.play("win" if self.result[0] else "lose")
            self.frozen = None
            place = 1 if self.player.alive else (self.player.place or len(self.brawlers))
            self.give_rewards(self.result[0], place)

    def give_rewards(self, outcome, place):
        """Τρόπαια/coins/credits για τον παίκτη αυτού του υπολογιστή (όχι στη δοκιμαστική λειτουργία)."""
        prof = getattr(self.app, "profile", None)
        if prof is None or prof.test_mode or self.config.practice or self.reward is not None:
            return
        cid = self.player.data["id"]
        if cid not in prof.unlocked:
            return
        self.reward = prof.apply_match(cid, self.config.mode, outcome, place)
        self.app.save_profile()
        self.app.queue_unlocks(self.reward["notes"])

    def exit(self):
        """Έξοδος από τον αγώνα: στο κεντρικό μενού ή εκεί που ορίζει το config (π.χ. editor)."""
        (self.config.on_exit or self.app.open_main_menu)()

    def forfeit(self):
        """Έξοδος στη μέση του αγώνα = ήττα (στο Last Stand: η θέση που είχες εκείνη τη στιγμή)."""
        if self.result:
            return
        alive = sum(1 for b in self.brawlers if b.alive)
        self.give_rewards(False, max(alive, 2) if self.player.alive else (self.player.place or alive + 1))

    def camera_target(self):
        if self.player.alive:
            return self.player
        # αν πέθανες σε ομαδικό mode, η κάμερα ακολουθεί έναν ζωντανό συμπαίκτη
        for b in self.brawlers:
            if b.alive and b.team == self.player.team:
                return b
        if self.config.lan and not self.mode.respawn_time:
            # Last Stand στο LAN: βλέπεις τον άλλο άνθρωπο (ή όποιον ζει ακόμα)
            for b in self.brawlers:
                if b.alive and b.control != "bot":
                    return b
            for b in self.brawlers:
                if b.alive:
                    return b
        return self.player

    def update_camera(self, dt):
        t = self.camera_target()
        tx = t.x - SCREEN_W / 2
        ty = t.y - SCREEN_H / 2
        k = min(1.0, dt * 12)
        self.cam_x += (tx - self.cam_x) * k
        self.cam_y += (ty - self.cam_y) * k

    # ---------- σχεδίαση ----------
    def draw(self, screen):
        screen.fill(BG_COLOR)
        cx, cy = int(self.cam_x), int(self.cam_y)
        th = self.theme
        self.map.draw_ground(screen, cx, cy, th, self.time)
        self.mode.draw_world(screen, cx, cy, "low")
        for c in self.clouds:
            c.draw(screen, cx, cy)
        self.map.draw_solids(screen, cx, cy, th)
        viewer = self.player
        for t in self.turrets:
            t.draw(screen, cx, cy, viewer.team)
        shown = [b for b in self.brawlers if b.alive and self.is_visible_to(b, viewer)]
        shown.sort(key=lambda b: b.y)
        for b in shown:
            b.draw_body(screen, cx, cy, viewer.team,
                        see_through=b.invis_t > 0 and b.team == viewer.team)
        for pr in self.projectiles:
            pr.draw(screen, cx, cy)
        # θάμνοι από πάνω· γίνονται διάφανοι γύρω από όσους φαίνονται μέσα τους
        fade = [(b.x, b.y) for b in shown if self.map.in_bush(b.x, b.y)]
        self.map.draw_bushes(screen, cx, cy, th, fade)
        self.mode.draw_world(screen, cx, cy, "high")
        for lb in self.lobs:
            lb.draw(screen, cx, cy)
        self.draw_aim(screen, cx, cy)
        for b in shown:
            b.draw_overlay(screen, cx, cy, viewer.team)
            self.mode.draw_overlay(screen, b, cx, cy)
        for fx in self.effects:
            fx.draw(screen, cx, cy)
        self.draw_hud(screen)
        admin.draw_hud(screen, self)
        if self.banner and not self.result:
            text, col, t, total = self.banner
            size = 54 if t < total - 0.15 else int(54 * (1 + (t - total + 0.15) * 3))
            ui.text(screen, text, (SCREEN_W / 2, SCREEN_H * 0.3), size, col, center=True,
                    shadow=True, bold=True)
        if self.paused:
            ui.dim(screen)
            ui.text(screen, "ΠΑΥΣΗ", (SCREEN_W / 2, 200), 60, WHITE, center=True, shadow=True, bold=True)
            items = self.PAUSE_ITEMS
            if self.config.lan:
                items = ["Συνέχεια (ο αγώνας ΔΕΝ σταματάει)", "Έξοδος από LAN (μετράει ήττα)"]
            ui.menu_list(screen, items, self.pause_sel, SCREEN_W / 2, 320)
        elif self.result:
            ui.dim(screen, 170)
            win, title, sub = self.result
            col = YELLOW if win else ((200, 200, 220) if win is None else WHITE)
            ui.text(screen, title, (SCREEN_W / 2, 190), 80, col, center=True, shadow=True, bold=True)
            if sub:
                ui.text(screen, sub, (SCREEN_W / 2, 262), 30, WHITE, center=True, shadow=True)
            self.draw_reward(screen)
            hint = ("Enter/X: πίσω στο lobby     Esc/O: έξοδος από LAN" if self.config.lan
                    else "Enter/X: νέος αγώνας     Esc/O: κεντρικό μενού")
            ui.text(screen, hint, (SCREEN_W / 2, 610), 28, WHITE, center=True, shadow=True)

    def draw_reward(self, screen):
        r = self.reward
        if r is None:
            prof = getattr(self.app, "profile", None)
            if self.config.practice:
                ui.text(screen, "Δοκιμή πίστας: χωρίς ανταμοιβές", (SCREEN_W / 2, 360), 22,
                        (255, 220, 120), center=True, shadow=True, bold=True)
            elif prof is not None and prof.test_mode:
                ui.text(screen, "Δοκιμαστική λειτουργία: χωρίς ανταμοιβές", (SCREEN_W / 2, 360), 22,
                        (255, 140, 140), center=True, shadow=True, bold=True)
            return
        box = pygame.Rect(0, 0, 640, 200)
        box.center = (SCREEN_W // 2, 410)
        ui.panel(screen, box, (20, 20, 40), (120, 110, 170))
        dt = r["trophies"]
        cols = [("trophies", f"{'+' if dt >= 0 else ''}{dt}", (120, 255, 120) if dt > 0 else
                 ((255, 120, 120) if dt < 0 else WHITE)),
                ("coins", f"+{r['coins']}", WHITE), ("credits", f"+{r['credits']}", WHITE)]
        for i, (kind, txt, col) in enumerate(cols):
            cx = box.x + 110 + i * 210
            ui.icon(screen, kind, cx - 40, box.y + 50, 18)
            ui.text(screen, txt, (cx + 20, box.y + 50), 34, col, center=True, shadow=True, bold=True)
        name = self.player.data["name"]
        ui.text(screen, f"{name}: {r['char_trophies']} τρόπαια", (box.centerx, box.y + 100), 20,
                (230, 210, 170), center=True, bold=True)
        lines = []
        if r["first_win"]:
            lines.append(("Μπόνους πρώτης νίκης της ημέρας!", YELLOW))
        for kind, val in r["notes"]:
            if kind == "character":
                lines.append((f"Νέος χαρακτήρας από credits: {get_character(val)['name']}!", (255, 150, 255)))
        if r["road_new"] > 0:
            lines.append(("Νέες ανταμοιβές στον Δρόμο Τροπαίων!", (255, 190, 90)))
        for i, (txt, col) in enumerate(lines[:3]):
            ui.text(screen, txt, (box.centerx, box.y + 130 + i * 24), 18, col, center=True, bold=True)

    def draw_aim(self, screen, cx, cy):
        """Ένδειξη στόχευσης όταν στοχεύεις με το δεξί stick."""
        p = self.player
        if not (p.alive and self.aim_dir):
            return
        mag = math.hypot(*self.aim_dir)
        ux, uy = self.aim_dir[0] / mag, self.aim_dir[1] / mag
        ang = math.atan2(uy, ux)
        px, py = p.x - cx, p.y - cy
        if p.super_ready:
            _aim_shape(screen, px, py, ux, uy, ang, mag, p.super_spec, p.super_range, (255, 215, 70))
        _aim_shape(screen, px, py, ux, uy, ang, mag, p.attack_spec, p.attack_range, (255, 255, 255))

    def draw_hud(self, screen):
        mode_name, mode_col = MODES.get(self.config.mode, ("", WHITE))
        ui.text(screen, f"{self.map_info.name}", (14, 10), 20, WHITE, shadow=True, bold=True)
        ui.text(screen, mode_name + ("  • LAN" if self.config.lan else ""), (14, 36), 16, mode_col,
                shadow=True)
        self.mode.draw_hud(screen)
        if self.config.lan and not MODE_LAYOUT.get(self.config.mode, {}).get("ffa", True):
            from modes import TEAM_COLORS
            name = "ΜΠΛΕ" if self.player.team == 0 else "ΚΟΚΚΙΝΗ"
            ui.text(screen, f"Η ομάδα σου: {name}", (SCREEN_W / 2, 68), 16, TEAM_COLORS[self.player.team],
                    center=True, shadow=True, bold=True)
        pad = controls.has_controller()
        if pad:
            hint = "L-stick: κίνηση   R-stick: στόχευση   R2: επίθεση   R1: super   Options: παύση"
        else:
            hint = "WASD: κίνηση   J: επίθεση   K: super   Esc: παύση"
        ui.text(screen, hint, (14, SCREEN_H - 30), 18, (230, 230, 230), shadow=True)
        p = self.player
        ui.text(screen, p.data["name"], (SCREEN_W - 14, 10), 20, WHITE, right=True, shadow=True, bold=True)
        if not p.alive and not self.mode.respawn_time and not self.result and self.config.lan:
            t = self.camera_target()
            ui.text(screen, f"Έπεσες στη θέση #{p.place or '?'} – παρακολουθείς: {t.name}",
                    (SCREEN_W / 2, SCREEN_H * 0.62), 28, WHITE, center=True, shadow=True, bold=True)
        if not p.alive and self.mode.respawn_time and not self.result:
            ui.text(screen, f"Επιστρέφεις σε {max(1, math.ceil(p.respawn_t))}...",
                    (SCREEN_W / 2, SCREEN_H * 0.62), 34, WHITE, center=True, shadow=True, bold=True)
        if p.alive and (self.map.in_bush(p.x, p.y) or p.invis_t > 0):
            seen = any(self.is_visible_to(p, e) for e in self.brawlers
                       if e.alive and e.team != p.team)
            where = "στον θάμνο" if p.invis_t <= 0 else "(αόρατος)"
            if not seen:
                msg, col = f"Κρυμμένος {where}", (140, 255, 140)
            elif p.reveal > 0:
                msg, col = "Σε βλέπουν! (επιτέθηκες)", (255, 120, 120)
            else:
                msg, col = "Σε βλέπουν! (εχθρός πολύ κοντά)", (255, 120, 120)
            ui.text(screen, msg, (SCREEN_W / 2, SCREEN_H - 40), 22, col, center=True,
                    shadow=True, bold=True)
        # κουμπί super
        cx, cy, r = SCREEN_W - 90, SCREEN_H - 90, 52
        pygame.draw.circle(screen, (40, 40, 50), (cx, cy), r)
        if p.super_charge > 0:
            start = -math.pi / 2
            end = start + math.tau * p.super_charge
            pygame.draw.arc(screen, YELLOW, (cx - r, cy - r, 2 * r, 2 * r), -end, -start, 8)
        key = "R1" if pad else "K"
        if p.super_ready:
            pulse = 0.5 + 0.5 * math.sin(self.time * 8)
            pygame.draw.circle(screen, (255, 200 + int(40 * pulse), 60), (cx, cy), r - 10)
            ui.text(screen, "SUPER", (cx, cy - 8), 20, (60, 30, 0), center=True, bold=True)
            ui.text(screen, key, (cx, cy + 14), 20, (60, 30, 0), center=True, bold=True)
        else:
            ui.text(screen, f"{int(p.super_charge * 100)}%", (cx, cy), 22, WHITE, center=True, bold=True)
        ui.text(screen, p.super_spec.get("name", ""), (cx, cy - r - 14), 16, YELLOW, center=True,
                shadow=True, bold=True)


def _aim_shape(screen, px, py, ux, uy, ang, mag, spec, reach, color):
    t = spec["type"]
    if t in ("lob", "jump", "cloud", "teleport"):
        d = aim_distance(mag, reach) if mag < 0.999 else reach
        rad = spec.get("aoe", 1.0) * TILE
        tx, ty = px + ux * d, py + uy * d
        pygame.draw.line(screen, color, (px, py), (tx, ty), 2)
        alpha_circle(screen, color, (tx, ty), rad, 60)
        alpha_circle(screen, color, (tx, ty), rad, 180, 3)
    elif t in ("nova", "stun", "pull", "heal"):
        alpha_circle(screen, color, (px, py), spec.get("aoe", 3) * TILE, 45)
        alpha_circle(screen, color, (px, py), spec.get("aoe", 3) * TILE, 160, 3)
    elif t in ("shield", "buff", "invis", "turret"):
        alpha_circle(screen, color, (px, py), 40, 140, 4)
    else:
        spread = spec.get("spread", 0)
        if t == "beam":
            spread = math.degrees(math.atan2(spec.get("width", 14) / 2, reach)) * 2
        _wedge(screen, px, py, ang, reach, spread, color)


def _wedge(screen, px, py, ang, length, spread_deg, color):
    """Ημιδιάφανη σφήνα (κώνος) στόχευσης από το (px, py) προς τη γωνία ang."""
    half = max(math.radians(spread_deg) / 2, 0.06)
    pts = [(px + math.cos(ang) * 30, py + math.sin(ang) * 30)]
    for i in range(9):
        a = ang - half + 2 * half * i / 8
        pts.append((px + math.cos(a) * length, py + math.sin(a) * length))
    xs, ys = [x for x, _ in pts], [y for _, y in pts]
    x0, y0 = int(min(xs)) - 2, int(min(ys)) - 2
    w, h = int(max(xs)) - x0 + 4, int(max(ys)) - y0 + 4
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    local = [(x - x0, y - y0) for x, y in pts]
    pygame.draw.polygon(surf, (*color, 55), local)
    pygame.draw.polygon(surf, (*color, 170), local, 3)
    screen.blit(surf, (x0, y0))
