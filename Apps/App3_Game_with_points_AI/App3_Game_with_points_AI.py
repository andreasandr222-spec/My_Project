import json
import math
import random
import tkinter as tk
from pathlib import Path

W, H = 520, 700
FRAME_MS = 16
SAVE = Path.home() / ".space_quest_save.json"

FONT = "Consolas"
GOLD = "#ffd166"
MUTED = "#8888a0"
GREEN = "#4ade80"
RED = "#ff5577"

SHIPS = [
    dict(id="ship0", name="Σκαραβαίος", price=0, speed=0, hp=0, color="#4ade80", desc="Βασικό σκάφος"),
    dict(id="ship1", name="Κομήτης", price=150, speed=1.5, hp=0, color="#38bdf8", desc="+ταχύτητα"),
    dict(id="ship2", name="Φρουρός", price=300, speed=0, hp=1, color="#fbbf24", desc="+1 ζωή"),
    dict(id="ship3", name="Φοίνικας", price=700, speed=1, hp=1, color="#f472b6", desc="+ταχύτητα +1 ζωή"),
]
WEAPONS = [
    dict(id="w0", name="Απλό πυροβόλο", price=0, pattern=[(0, 0)], desc="1 βολή"),
    dict(id="w1", name="Διπλό πυροβόλο", price=200, pattern=[(-9, 0), (9, 0)], desc="2 βολές"),
    dict(id="w2", name="Τριπλό πυροβόλο", price=450,
         pattern=[(0, 0), (-10, -2), (10, 2)], desc="3 βολές"),
    dict(id="w3", name="Πλάσμα", price=900,
         pattern=[(0, 0), (-8, -1.5), (8, 1.5), (-14, -3), (14, 3)], desc="5 βολές"),
]
UPGRADES = [
    dict(id="rate", name="Ταχυβολία", base=100, desc="πιο γρήγορα πυρά"),
    dict(id="speed", name="Κινητήρες", base=80, desc="πιο γρήγορη κίνηση"),
    dict(id="life", name="Θωράκιση", base=150, desc="+1 ζωή"),
    dict(id="magnet", name="Μαγνήτης", base=90, desc="τραβάει νομίσματα"),
]
MAX_UPG = 5
BOMB_PRICE = 80
BOMB_MAX = 5
ENEMY_COLOR = {"basic": "#ff4d6d", "tough": "#b24dff", "kamikaze": "#ff9f1c"}
ENEMY_VALUE = {"basic": 5, "tough": 15, "kamikaze": 10}

DEFAULT = {
    "coins": 0, "level": 1, "owned": ["ship0", "w0"], "ship": "ship0", "weapon": "w0",
    "upg": {"rate": 0, "speed": 0, "life": 0, "magnet": 0}, "bombs": 0,
}


def shop_items():
    items = [("ΣΚΑΦΗ", "ship", s) for s in SHIPS]
    items += [("ΟΠΛΑ", "weapon", w) for w in WEAPONS]
    items += [("ΑΝΑΒΑΘΜΙΣΕΙΣ", "upg", u) for u in UPGRADES]
    items.append(("ΕΦΟΔΙΑ", "bomb", dict(id="bomb", name="Βόμβα (πλήκτρο B)", desc="καθαρίζει την οθόνη")))
    return items


def load_data():
    data = json.loads(json.dumps(DEFAULT))
    try:
        saved = json.loads(SAVE.read_text(encoding="utf-8"))
        for key in data:
            if key in saved:
                data[key] = saved[key]
        for key in DEFAULT["upg"]:
            data["upg"].setdefault(key, 0)
    except (OSError, ValueError, TypeError):
        pass
    return data


class Game(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Διαστημική Αποστολή")
        self.resizable(False, False)
        self.canvas = tk.Canvas(self, width=W, height=H, bg="#05060f", highlightthickness=0)
        self.canvas.pack()

        self.keys = set()
        self.bind("<KeyPress>", self.on_press)
        self.bind("<KeyRelease>", lambda e: self.keys.discard(e.keysym.lower()))
        self.protocol("WM_DELETE_WINDOW", self.quit_game)

        self.data = load_data()
        self.state = "title"  # title | shop | play | paused | over | clear
        self.sel = 0
        self.msg, self.msg_t, self.msg_color = "", 0, GOLD
        self.frame = 0
        self.stars = [
            [random.uniform(0, W), random.uniform(0, H), random.choice([0.5, 1, 2])]
            for _ in range(100)
        ]
        self.init_level_objects()
        self.tick()

    # ---------- βοηθητικά ----------
    def ship(self):
        return next(s for s in SHIPS if s["id"] == self.data["ship"])

    def weapon(self):
        return next(w for w in WEAPONS if w["id"] == self.data["weapon"])

    def max_lives(self):
        return 3 + self.ship()["hp"] + self.data["upg"]["life"]

    def move_speed(self):
        return 5 + self.ship()["speed"] + self.data["upg"]["speed"] * 0.6

    def fire_delay(self):
        return max(4, round(11 - self.data["upg"]["rate"] * 1.3))

    def magnet_radius(self):
        return 55 + self.data["upg"]["magnet"] * 50

    def save(self):
        try:
            SAVE.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def quit_game(self):
        self.save()
        self.destroy()

    def notify(self, text, color=GOLD):
        self.msg, self.msg_t, self.msg_color = text, 150, color

    def init_level_objects(self):
        self.px, self.py = W / 2, H - 80
        self.bullets, self.enemies, self.ebullets = [], [], []
        self.coins, self.particles = [], []
        self.boss = None
        self.boss_spawned = False
        self.victory_t = 0
        self.lives = self.max_lives()
        self.target = 12
        self.spawned = self.killed = 0
        self.cooldown = self.spawn_t = self.invuln = 0
        self.earned = self.bonus = self.flash = 0
        self.banner, self.banner_text = 0, ""

    def start_level(self):
        lvl = self.data["level"]
        self.init_level_objects()
        self.state = "play"
        self.target = 8 + lvl * 4
        self.spawn_t = 60
        self.invuln = 60
        self.banner, self.banner_text = 150, f"ΕΠΙΠΕΔΟ {lvl}"

    # ---------- είσοδος ----------
    def on_press(self, e):
        k = e.keysym.lower()
        self.keys.add(k)
        if k == "escape":
            self.quit_game()
        elif self.state == "title" and k in ("return", "space"):
            self.state = "shop"
        elif self.state == "shop":
            self.shop_key(k)
        elif self.state == "play":
            if k == "p":
                self.state = "paused"
            elif k == "b":
                self.use_bomb()
        elif self.state == "paused" and k == "p":
            self.state = "play"
        elif self.state in ("over", "clear") and k == "return":
            self.state = "shop"

    def shop_key(self, k):
        items = shop_items()
        if k == "up":
            self.sel = (self.sel - 1) % len(items)
        elif k == "down":
            self.sel = (self.sel + 1) % len(items)
        elif k == "return":
            self.buy(items[self.sel])
        elif k in ("space", "n"):
            self.start_level()

    def buy(self, item):
        _, kind, obj = item
        d = self.data
        if kind in ("ship", "weapon"):
            slot = kind
            if obj["id"] in d["owned"]:
                d[slot] = obj["id"]
                self.notify("Εξοπλίστηκε: " + obj["name"], GREEN)
            elif d["coins"] >= obj["price"]:
                d["coins"] -= obj["price"]
                d["owned"].append(obj["id"])
                d[slot] = obj["id"]
                self.notify("Αγοράστηκε: " + obj["name"], GREEN)
            else:
                self.notify("Δεν έχεις αρκετά νομίσματα!", RED)
        elif kind == "upg":
            lvl = d["upg"][obj["id"]]
            cost = obj["base"] * (lvl + 1)
            if lvl >= MAX_UPG:
                self.notify("Μέγιστο επίπεδο!", GOLD)
            elif d["coins"] >= cost:
                d["coins"] -= cost
                d["upg"][obj["id"]] = lvl + 1
                self.notify(f"{obj['name']} → επίπεδο {lvl + 1}", GREEN)
            else:
                self.notify("Δεν έχεις αρκετά νομίσματα!", RED)
        elif kind == "bomb":
            if d["bombs"] >= BOMB_MAX:
                self.notify(f"Μέγιστο {BOMB_MAX} βόμβες!", GOLD)
            elif d["coins"] >= BOMB_PRICE:
                d["coins"] -= BOMB_PRICE
                d["bombs"] += 1
                self.notify("Αγόρασες βόμβα!", GREEN)
            else:
                self.notify("Δεν έχεις αρκετά νομίσματα!", RED)
        self.save()

    # ---------- λογική παιχνιδιού ----------
    def explode(self, x, y, color, n=18):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(1, 5)
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s, random.randint(15, 35), color])

    def hit_player(self):
        if self.invuln > 0:
            return
        self.lives -= 1
        self.invuln = 100
        self.explode(self.px, self.py, "#ffb347", 30)
        if self.lives <= 0:
            self.state = "over"
            self.save()

    def use_bomb(self):
        if self.data["bombs"] <= 0:
            return
        self.data["bombs"] -= 1
        self.ebullets = []
        self.flash = 25
        for en in self.enemies[:]:
            en["hp"] -= 3
            if en["hp"] <= 0:
                self.kill_enemy(en)
        if self.boss:
            self.boss["hp"] -= 20
        self.save()

    def spawn_enemy(self):
        lvl = self.data["level"]
        r = random.random()
        kind = "basic"
        if lvl >= 2 and r < min(0.05 + 0.03 * lvl, 0.25):
            kind = "kamikaze"
        elif r > 1 - min(0.1 + 0.03 * lvl, 0.35):
            kind = "tough"
        hp = {"basic": 1, "tough": 3 + lvl // 4, "kamikaze": 1}[kind]
        vy = {"basic": 1.3 + lvl * 0.18, "tough": 1.0 + lvl * 0.12, "kamikaze": 3.2 + lvl * 0.1}[kind]
        self.enemies.append(dict(
            x=random.uniform(30, W - 30), y=-20, vx=random.choice([-1, -0.6, 0.6, 1]),
            vy=vy, hp=hp, kind=kind, phase=random.uniform(0, math.tau),
        ))

    def spawn_boss(self):
        lvl = self.data["level"]
        hp = 40 + lvl * 25
        self.boss = dict(x=W / 2, y=-60, hp=hp, maxhp=hp, t=0)
        self.boss_spawned = True
        self.banner, self.banner_text = 150, "ΑΡΧΗΓΟΣ!"

    def kill_enemy(self, en):
        if en in self.enemies:
            self.enemies.remove(en)
        self.killed += 1
        self.explode(en["x"], en["y"], ENEMY_COLOR[en["kind"]])
        if random.random() < 0.75:
            self.coins.append([en["x"], en["y"], ENEMY_VALUE[en["kind"]]])

    def kill_boss(self):
        bo = self.boss
        for _ in range(8):
            self.explode(bo["x"] + random.uniform(-40, 40), bo["y"] + random.uniform(-25, 25),
                         random.choice(["#ffd166", "#ff5577", "#ffffff"]), 25)
        for _ in range(12):
            self.coins.append([bo["x"] + random.uniform(-50, 50), bo["y"] + random.uniform(-20, 20), 20])
        self.boss = None
        self.ebullets = []
        self.victory_t = 160

    def level_complete(self):
        lvl = self.data["level"]
        self.bonus = 50 + lvl * 25
        self.data["coins"] += self.bonus
        self.data["level"] = lvl + 1
        self.state = "clear"
        self.save()

    def update(self):
        self.frame += 1
        lvl = self.data["level"]

        # παίκτης
        sp = self.move_speed()
        if self.keys & {"left", "a"}:
            self.px -= sp
        if self.keys & {"right", "d"}:
            self.px += sp
        if self.keys & {"up", "w"}:
            self.py -= sp * 0.8
        if self.keys & {"down", "s"}:
            self.py += sp * 0.8
        self.px = max(22, min(W - 22, self.px))
        self.py = max(H * 0.45, min(H - 40, self.py))

        # πυρά
        self.cooldown -= 1
        if "space" in self.keys and self.cooldown <= 0:
            for ox, vx in self.weapon()["pattern"]:
                self.bullets.append([self.px + ox, self.py - 22, vx])
            self.cooldown = self.fire_delay()
        for b in self.bullets:
            b[0] += b[2]
            b[1] -= 11
        self.bullets = [b for b in self.bullets if b[1] > -10 and -10 < b[0] < W + 10]

        # ροή επιπέδου
        if self.spawned < self.target:
            self.spawn_t -= 1
            if self.spawn_t <= 0:
                self.spawn_enemy()
                self.spawned += 1
                self.spawn_t = max(12, 50 - lvl * 3)
        elif not self.enemies and not self.boss_spawned:
            self.spawn_boss()

        # εχθροί
        for en in self.enemies:
            en["y"] += en["vy"]
            if en["kind"] == "kamikaze":
                if en["y"] < H * 0.55:
                    en["x"] += (self.px - en["x"]) * 0.02
            else:
                en["x"] += en["vx"] + math.sin(self.frame / 20 + en["phase"]) * 0.8
                if en["x"] < 20 or en["x"] > W - 20:
                    en["vx"] *= -1
                    en["x"] = max(20, min(W - 20, en["x"]))
                if en["y"] > 0 and random.random() < 0.0025 + lvl * 0.0006:
                    self.ebullets.append([en["x"], en["y"] + 16, 0, 5 + lvl * 0.1])

        # αρχηγός
        bo = self.boss
        if bo:
            bo["t"] += 1
            if bo["y"] < 110:
                bo["y"] += 1.5
            else:
                bo["x"] = W / 2 + math.sin(bo["t"] / 60) * (W / 2 - 70)
                rate = max(30, 70 - lvl * 3)
                if bo["t"] % rate == 0:
                    n = 3 + min(lvl // 2, 4)
                    for i in range(n):
                        ang = math.pi / 2 + (i - (n - 1) / 2) * 0.3
                        self.ebullets.append([bo["x"], bo["y"] + 30, math.cos(ang) * 4, math.sin(ang) * 4])
                if bo["t"] % (rate * 2 + 20) == 0:
                    dx, dy = self.px - bo["x"], self.py - bo["y"]
                    d = math.hypot(dx, dy) or 1
                    self.ebullets.append([bo["x"], bo["y"] + 30, dx / d * 5.5, dy / d * 5.5])
            for b in self.bullets[:]:
                if abs(b[0] - bo["x"]) < 50 and abs(b[1] - bo["y"]) < 32:
                    self.bullets.remove(b)
                    bo["hp"] -= 1
                    self.explode(b[0], b[1], "#ffffff", 3)
            if bo["hp"] <= 0:
                self.kill_boss()

        # εχθρικά πυρά
        kept = []
        for b in self.ebullets:
            b[0] += b[2]
            b[1] += b[3]
            if -30 < b[0] < W + 30 and -30 < b[1] < H + 30:
                if abs(b[0] - self.px) < 14 and abs(b[1] - self.py) < 18:
                    self.hit_player()
                else:
                    kept.append(b)
        self.ebullets = kept

        # συγκρούσεις εχθρών
        for en in self.enemies[:]:
            for b in self.bullets[:]:
                if abs(b[0] - en["x"]) < 20 and abs(b[1] - en["y"]) < 20:
                    self.bullets.remove(b)
                    en["hp"] -= 1
                    self.explode(b[0], b[1], "#ffffff", 3)
                    if en["hp"] <= 0:
                        break
            if en["hp"] <= 0:
                self.kill_enemy(en)
            elif abs(en["x"] - self.px) < 26 and abs(en["y"] - self.py) < 26:
                self.explode(en["x"], en["y"], ENEMY_COLOR[en["kind"]])
                self.enemies.remove(en)
                self.hit_player()
            elif en["y"] > H + 20:
                self.enemies.remove(en)

        # νομίσματα
        kept = []
        radius = self.magnet_radius()
        for c in self.coins:
            dx, dy = self.px - c[0], self.py - c[1]
            d = math.hypot(dx, dy)
            if 0 < d < radius:
                c[0] += dx / d * 7
                c[1] += dy / d * 7
            else:
                c[1] += 2
            if d < 24:
                self.data["coins"] += c[2]
                self.earned += c[2]
            elif c[1] < H + 20:
                kept.append(c)
        self.coins = kept

        # τέλος επιπέδου
        if self.victory_t > 0:
            self.victory_t -= 1
            if self.victory_t == 0 and self.state == "play":
                self.level_complete()

        self.invuln = max(0, self.invuln - 1)
        self.banner = max(0, self.banner - 1)
        self.flash = max(0, self.flash - 1)

        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[4] -= 1
        self.particles = [p for p in self.particles if p[4] > 0]

    # ---------- σχεδίαση ----------
    def text(self, x, y, s, size=12, color="#e6e6f0", anchor="center", bold=True):
        self.canvas.create_text(x, y, text=s, fill=color, anchor=anchor,
                                font=(FONT, size, "bold" if bold else "normal"))

    def draw_stars(self):
        for s in self.stars:
            if self.state in ("play", "title", "shop"):
                s[1] += s[2]
                if s[1] > H:
                    s[0], s[1] = random.uniform(0, W), 0
            shade = {0.5: "#3a3f66", 1: "#7a82b8", 2: "#ffffff"}[s[2]]
            self.canvas.create_rectangle(s[0], s[1], s[0] + s[2] + 0.5, s[1] + s[2] + 0.5,
                                         fill=shade, outline="")

    def draw_player(self):
        if self.invuln > 0 and (self.frame // 4) % 2:
            return
        c, x, y = self.canvas, self.px, self.py
        s = self.ship()
        col = s["color"]
        if s["id"] in ("ship1", "ship3"):
            c.create_polygon(x - 28, y + 18, x - 8, y - 2, x + 8, y - 2, x + 28, y + 18,
                             x, y + 8, fill=col, outline="#ffffff")
        c.create_polygon(x, y - 24, x + 16, y + 16, x, y + 8, x - 16, y + 16, fill=col, outline="#ffffff")
        flame = 6 + (self.frame % 6)
        c.create_polygon(x - 6, y + 10, x + 6, y + 10, x, y + 10 + flame, fill="#ffb347", outline="")
        if s["id"] == "ship3":
            for ox in (-14, 14):
                c.create_polygon(x + ox - 3, y + 14, x + ox + 3, y + 14, x + ox, y + 14 + flame * 0.7,
                                 fill="#ffb347", outline="")
        if s["id"] == "ship2":
            c.create_oval(x - 30, y - 30, x + 30, y + 30, outline="#fbbf24")

    def draw_enemy(self, en):
        c, x, y = self.canvas, en["x"], en["y"]
        col = ENEMY_COLOR[en["kind"]]
        if en["kind"] == "basic":
            c.create_polygon(x - 18, y - 12, x + 18, y - 12, x, y + 16, fill=col, outline="#ffffff")
            c.create_oval(x - 4, y - 8, x + 4, y, fill="#ffffff", outline="")
        elif en["kind"] == "tough":
            c.create_polygon(x - 24, y - 6, x - 12, y - 18, x + 12, y - 18, x + 24, y - 6,
                             x + 12, y + 18, x - 12, y + 18, fill=col, outline="#ffffff", width=2)
            c.create_oval(x - 6, y - 8, x + 6, y + 4, fill="#ffffff", outline="")
            c.create_rectangle(x - 16, y - 24, x - 16 + min(32, en["hp"] * 8), y - 21, fill=GREEN, outline="")
        else:
            c.create_polygon(x, y + 20, x - 10, y - 14, x, y - 6, x + 10, y - 14, fill=col, outline="#ffffff")

    def draw_boss(self):
        bo, c = self.boss, self.canvas
        x, y = bo["x"], bo["y"]
        c.create_polygon(x - 55, y - 10, x - 30, y - 30, x + 30, y - 30, x + 55, y - 10,
                         x + 35, y + 30, x - 35, y + 30, fill="#7c1d3a", outline="#ff5577", width=3)
        c.create_oval(x - 14, y - 14, x + 14, y + 14, fill="#ffd166", outline="#ffffff", width=2)
        c.create_rectangle(70, 50, W - 70, 62, outline="#ffffff")
        frac = max(0, bo["hp"] / bo["maxhp"])
        c.create_rectangle(71, 51, 71 + (W - 142) * frac, 61, fill=RED, outline="")

    def draw_game(self):
        c = self.canvas
        for x, y, v in self.coins:
            r = 7 if v < 20 else 9
            c.create_oval(x - r, y - r, x + r, y + r, fill=GOLD, outline="#b8860b", width=2)
            c.create_oval(x - r / 2, y - r / 2, x + r / 2, y + r / 2, outline="#b8860b")
        for x, y, _ in self.bullets:
            c.create_rectangle(x - 2, y - 8, x + 2, y + 8, fill="#7cf7ff", outline="")
        for b in self.ebullets:
            c.create_oval(b[0] - 4, b[1] - 4, b[0] + 4, b[1] + 4, fill="#ff9f43", outline="")
        for en in self.enemies:
            self.draw_enemy(en)
        if self.boss:
            self.draw_boss()
        if self.state != "over":
            self.draw_player()
        for x, y, _, _, life, color in self.particles:
            r = max(1, life / 10)
            c.create_oval(x - r, y - r, x + r, y + r, fill=color, outline="")
        if self.flash > 0:
            r = (25 - self.flash) * 28
            c.create_oval(self.px - r, self.py - r, self.px + r, self.py + r, outline="#ffffff", width=4)

        # HUD
        lvl = self.data["level"]
        self.text(12, 12, f"ΕΠΙΠΕΔΟ {lvl}", 13, "#ffffff", "nw")
        self.text(12, 34, f"● {self.data['coins']}", 13, GOLD, "nw")
        self.text(W - 12, 12, "♥ " * self.lives, 14, RED, "ne")
        self.text(W - 12, 34, f"Βόμβες: {self.data['bombs']}", 11, MUTED, "ne")
        if not self.boss_spawned:
            frac = min(1, self.killed / max(1, self.target))
            c.create_rectangle(W / 2 - 60, 16, W / 2 + 60, 24, outline=MUTED)
            c.create_rectangle(W / 2 - 60, 16, W / 2 - 60 + 120 * frac, 24, fill=GREEN, outline="")
        if self.banner > 0 and self.state == "play":
            self.text(W / 2, H / 2 - 60, self.banner_text, 30, GOLD if (self.frame // 8) % 2 else "#ffffff")
        if self.victory_t > 0:
            self.text(W / 2, H / 2 - 60, "ΝΙΚΗ! Μάζεψε τα νομίσματα!", 18, GREEN)
        if self.frame < 240 and self.state == "play":
            self.text(W / 2, H - 14, "βέλη κίνηση · SPACE πυρ · B βόμβα · P παύση", 10, MUTED)

    def overlay(self, title, lines, color="#ffffff"):
        c = self.canvas
        c.create_rectangle(20, H / 2 - 110, W - 20, H / 2 + 110, fill="#05060f", outline="#7c5cff", width=2)
        self.text(W / 2, H / 2 - 65, title, 24, color)
        for i, line in enumerate(lines):
            self.text(W / 2, H / 2 - 15 + i * 28, line, 13, "#e6e6f0" if i < len(lines) - 1 else MUTED)

    def draw_title(self):
        self.text(W / 2, 220, "ΔΙΑΣΤΗΜΙΚΗ", 38, "#ffffff")
        self.text(W / 2, 270, "ΑΠΟΣΤΟΛΗ", 38, GOLD)
        self.text(W / 2, 360, "Νίκησε τους αρχηγούς, μάζεψε νομίσματα", 13, "#e6e6f0")
        self.text(W / 2, 385, "και ξεκλείδωσε νέα σκάφη και όπλα!", 13, "#e6e6f0")
        if (self.frame // 30) % 2 == 0:
            self.text(W / 2, 500, "Πάτα ENTER για έναρξη", 16, GREEN)
        if self.data["level"] > 1 or self.data["coins"] > 0:
            self.text(W / 2, 560, f"Αποθηκευμένη πρόοδος: επίπεδο {self.data['level']} · ● {self.data['coins']}",
                      11, MUTED)

    def item_status(self, kind, obj):
        d = self.data
        if kind in ("ship", "weapon"):
            if d[kind] == obj["id"]:
                return "ΕΝΕΡΓΟ", GREEN
            if obj["id"] in d["owned"]:
                return "ΚΑΤΕΧΕΙΣ", MUTED
            return f"● {obj['price']}", GOLD if d["coins"] >= obj["price"] else RED
        if kind == "upg":
            lvl = d["upg"][obj["id"]]
            if lvl >= MAX_UPG:
                return f"{lvl}/{MAX_UPG} ΜΕΓΙΣΤΟ", GREEN
            cost = obj["base"] * (lvl + 1)
            return f"{lvl}/{MAX_UPG}  ● {cost}", GOLD if d["coins"] >= cost else RED
        return f"x{d['bombs']}  ● {BOMB_PRICE}", GOLD if d["coins"] >= BOMB_PRICE else RED

    def draw_shop(self):
        c = self.canvas
        self.text(W / 2, 28, "ΚΑΤΑΣΤΗΜΑ", 22, "#ffffff")
        self.text(W / 2, 58, f"● {self.data['coins']} νομίσματα", 14, GOLD)
        y = 84
        last_cat = None
        for i, (cat, kind, obj) in enumerate(shop_items()):
            if cat != last_cat:
                self.text(24, y + 8, cat, 10, MUTED, "w")
                y += 22
                last_cat = cat
            selected = i == self.sel
            c.create_rectangle(16, y, W - 16, y + 32, fill="#2a2a3d" if selected else "#12131f",
                               outline="#7c5cff" if selected else "#12131f", width=2)
            self.text(28, y + 11, obj["name"], 12, "#ffffff", "w")
            self.text(28, y + 25, obj["desc"], 9, MUTED, "w", False)
            status, color = self.item_status(kind, obj)
            self.text(W - 28, y + 16, status, 11, color, "e")
            y += 36
        if self.msg_t > 0:
            self.msg_t -= 1
            self.text(W / 2, H - 46, self.msg, 13, self.msg_color)
        self.text(W / 2, H - 22, f"↑↓ επιλογή · ENTER αγορά/εξοπλισμός · SPACE έναρξη επιπέδου {self.data['level']}",
                  10, MUTED)

    def draw(self):
        self.frame += 0 if self.state == "play" else 1
        self.canvas.delete("all")
        self.draw_stars()
        if self.state == "title":
            self.draw_title()
        elif self.state == "shop":
            self.draw_shop()
        else:
            self.draw_game()
            if self.state == "paused":
                self.overlay("ΠΑΥΣΗ", ["P για συνέχεια"])
            elif self.state == "over":
                self.overlay("ΧΑΘΗΚΕΣ", [
                    f"Κέρδισες ● {self.earned} νομίσματα",
                    "ENTER για το κατάστημα",
                    f"Θα ξαναπαίξεις το επίπεδο {self.data['level']}",
                ], RED)
            elif self.state == "clear":
                self.overlay(f"ΕΠΙΠΕΔΟ {self.data['level'] - 1} ΟΛΟΚΛΗΡΩΘΗΚΕ!", [
                    f"Συνέλεξες ● {self.earned}  +  μπόνους ● {self.bonus}",
                    "ENTER για το κατάστημα",
                ], GREEN)

    def tick(self):
        if self.state == "play":
            self.update()
        self.draw()
        self.after(FRAME_MS, self.tick)


if __name__ == "__main__":
    Game().mainloop()