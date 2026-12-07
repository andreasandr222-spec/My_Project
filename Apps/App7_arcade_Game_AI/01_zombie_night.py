# -*- coding: utf-8 -*-
# Χρειάζεται: Python 3 και pygame   ->   pip install pygame
# Πλήκτρα παντού: F11 πλήρης οθόνη/παράθυρο · M ήχος on/off · Esc πίσω/έξοδος
import array
import json
import math
import os
import random
import sys
from pathlib import Path

import pygame

W, H = 960, 540
FPS = 60
SAVE_FILE = Path.home() / ".andreas_arcade.json"
TEST = int(os.environ.get("ARCADE_TEST", "0"))   # αυτόματη δοκιμή (για τον προγραμματιστή)
MUTE = [False]


def clamp(v, a, b):
    return a if v < a else b if v > b else v


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(int(lerp(a, b, t)) for a, b in zip(c1, c2))


def hsv(h, s=0.8, v=1.0):
    c = pygame.Color(0)
    c.hsva = (h % 360, s * 100, v * 100, 100)
    return (c.r, c.g, c.b)


def load_save():
    try:
        return json.loads(SAVE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_save(data):
    try:
        SAVE_FILE.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


class Sfx:
    """Ήχοι που δημιουργούνται με κώδικα (δεν χρειάζονται αρχεία ήχου)."""

    def __init__(self):
        self.ok = False
        self.sounds = {}
        try:
            pygame.mixer.init(22050, -16, 1, 512)
            self.rate, _, self.ch = pygame.mixer.get_init()
            self.ok = True
        except pygame.error:
            pass

    def make(self, name, freq, dur, wave="square", vol=0.25, slide=0.0):
        if not self.ok:
            return
        rate = self.rate
        n = int(rate * dur)
        buf = array.array("h")
        ph = 0.0
        for i in range(n):
            t = i / n
            ph += (freq + slide * t) / rate
            if wave == "noise":
                s = random.uniform(-1, 1)
            elif wave == "square":
                s = 1.0 if ph % 1 < 0.5 else -1.0
            elif wave == "tri":
                s = 4 * abs(ph % 1 - 0.5) - 1
            else:
                s = math.sin(ph * math.tau)
            v = int(s * (1 - t) ** 1.6 * min(1.0, i / 60 + 0.01) * vol * 32767)
            for _ in range(self.ch):
                buf.append(v)
        self.sounds[name] = pygame.mixer.Sound(buffer=buf.tobytes())

    def standard(self):
        self.make("jump", 300, 0.15, "square", 0.18, 500)
        self.make("coin", 880, 0.12, "square", 0.15, 600)
        self.make("hit", 180, 0.15, "noise", 0.35)
        self.make("boom", 90, 0.45, "noise", 0.45, -60)
        self.make("shoot", 700, 0.08, "square", 0.12, -500)
        self.make("power", 400, 0.35, "tri", 0.3, 900)
        self.make("lose", 300, 0.7, "square", 0.22, -250)
        self.make("click", 600, 0.05, "square", 0.12)
        self.make("level", 520, 0.5, "tri", 0.3, 520)

    def play(self, name):
        if self.ok and not MUTE[0] and name in self.sounds:
            self.sounds[name].play()


class App:
    title = "Παιχνίδι"
    key = "game"
    letters = False          # True σε παιχνίδια πληκτρολόγησης: τα M και P γράφουν γράμματα

    def __init__(self):
        if TEST:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        pygame.init()
        pygame.display.set_caption(self.title)
        try:
            flags = pygame.SCALED | (0 if TEST else pygame.FULLSCREEN)
            self.screen = pygame.display.set_mode((W, H), flags)
        except pygame.error:
            self.screen = pygame.display.set_mode((W, H))
        self.canvas = pygame.Surface((W, H))
        self.clock = pygame.time.Clock()
        self.sfx = Sfx()
        self.sfx.standard()
        self.fonts = {}
        self.data = load_save()
        self.mine = self.data.setdefault(self.key, {})
        self.particles = []
        self.floats = []
        self.shake = 0
        self.flash = 0
        self.frame = 0
        self.just = set()
        self.typed = []
        self.fake_held = set()
        self.state = "menu"
        self.setup()

    # ---------- βοηθητικά ----------
    def save(self):
        write_save(self.data)

    def best(self, name="best"):
        return self.mine.get(name, 0)

    def record(self, value, name="best"):
        if value > self.mine.get(name, 0):
            self.mine[name] = value
            self.save()
            return True
        return False

    def font(self, size):
        if size not in self.fonts:
            path = pygame.font.match_font("segoeui,arial,dejavusans,freesans")
            self.fonts[size] = pygame.font.Font(path, size) if path else pygame.font.Font(None, int(size * 1.3))
        return self.fonts[size]

    def text(self, s, x, y, size=26, col=(255, 255, 255), align="left", shadow=True, surf=None):
        surf = surf or self.canvas
        img = self.font(size).render(str(s), True, col)
        r = img.get_rect()
        if align == "center":
            r.center = (x, y)
        elif align == "right":
            r.topright = (x, y)
        else:
            r.topleft = (x, y)
        if shadow:
            sh = self.font(size).render(str(s), True, (0, 0, 0))
            surf.blit(sh, (r.x + 2, r.y + 2))
        surf.blit(img, r)
        return r

    def burst(self, x, y, col, n=14, speed=4.0, life=32, size=5, grav=0.0):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(0.3, 1.0) * speed
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s, life + random.randint(-8, 8), life, col, size, grav])

    def float_text(self, x, y, s, col=(255, 255, 255), size=22):
        self.floats.append([x, y, s, col, 50, size])

    def update_fx(self):
        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[2] *= 0.96
            p[3] = p[3] * 0.96 + p[8]
            p[4] -= 1
        self.particles = [p for p in self.particles if p[4] > 0]
        for f in self.floats:
            f[1] -= 0.8
            f[4] -= 1
        self.floats = [f for f in self.floats if f[4] > 0]
        self.shake = max(0, self.shake - 1)
        self.flash = max(0, self.flash - 1)

    def draw_fx(self, ox=0, oy=0):
        c = self.canvas
        for x, y, _, _, life, mx, col, size, _ in self.particles:
            r = max(1, size * life / mx)
            pygame.draw.circle(c, col, (int(x - ox), int(y - oy)), int(r))
        for x, y, s, col, life, size in self.floats:
            self.text(s, x - ox, y - oy, size, col, "center")

    def held(self, *keys):
        kp = pygame.key.get_pressed()
        return any(kp[k] or k in self.fake_held for k in keys)

    def pressed(self, *keys):
        return any(k in self.just for k in keys)

    def panel(self, rect, col=(10, 10, 20), alpha=200, border=None):
        s = pygame.Surface(rect[2:], pygame.SRCALPHA)
        s.fill((*col, alpha))
        self.canvas.blit(s, rect[:2])
        if border:
            pygame.draw.rect(self.canvas, border, rect, 3, border_radius=8)

    def menu_overlay(self, title, lines, col=(255, 210, 90), sub_col=(230, 230, 240)):
        self.panel((0, 0, W, H), (0, 0, 0), 150)
        bob = math.sin(self.frame / 20) * 6
        self.text(title, W // 2, 150 + bob, 64, col, "center")
        for i, ln in enumerate(lines):
            self.text(ln, W // 2, 250 + i * 38, 26, sub_col, "center")
        self.text("F11 πλήρης οθόνη · M ήχος · Esc έξοδος", W // 2, H - 28, 18, (150, 150, 170), "center")

    # ---------- κύκλος ----------
    def setup(self):
        pass

    def update(self):
        pass

    def draw(self):
        pass

    def on_escape(self):
        if self.state in ("play",):
            self.state = "pause"
        elif self.state == "pause":
            self.state = "play"
        elif self.state == "menu":
            self.quit()
        else:
            self.state = "menu"

    def quit(self):
        self.save()
        pygame.quit()
        sys.exit()

    def test_input(self):
        """Τυχαία πλήκτρα για αυτόματη δοκιμή."""
        if self.frame % 20 == 0:
            pool = getattr(self, "test_keys", [pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN, pygame.K_SPACE])
            self.fake_held = set(random.sample(pool, k=min(2, len(pool))))
        if self.frame % 7 == 0:
            self.just.add(random.choice(getattr(self, "test_keys", [pygame.K_SPACE])))
        if self.state in ("menu", "over") and self.frame % 30 == 0:
            self.just |= {pygame.K_SPACE, pygame.K_RETURN, pygame.K_1}

    def run(self):
        while True:
            self.just = set()
            self.typed = []
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    self.quit()
                elif e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_F11:
                        pygame.display.toggle_fullscreen()
                    elif e.key == pygame.K_m and not self.letters:
                        MUTE[0] = not MUTE[0]
                    elif e.key == pygame.K_ESCAPE:
                        self.on_escape()
                    else:
                        self.just.add(e.key)
                        if e.unicode and e.unicode.isprintable():
                            self.typed.append(e.unicode)
            if TEST:
                self.test_input()
            self.frame += 1
            if self.state == "pause":
                if self.pressed(pygame.K_SPACE, pygame.K_RETURN, pygame.K_p):
                    self.state = "play"
            else:
                if self.state == "play" and self.pressed(pygame.K_p) and not self.letters:
                    self.state = "pause"
                else:
                    self.update()
            self.update_fx()
            self.draw()
            if self.state == "pause":
                self.menu_overlay("ΠΑΥΣΗ", ["Space για συνέχεια", "Esc για συνέχεια"])
            if self.flash:
                self.panel((0, 0, W, H), (255, 255, 255), int(12 * self.flash))
            ox = random.randint(-self.shake, self.shake) if self.shake else 0
            oy = random.randint(-self.shake, self.shake) if self.shake else 0
            self.screen.fill((0, 0, 0))
            self.screen.blit(self.canvas, (ox, oy))
            pygame.display.flip()
            self.clock.tick(0 if TEST else FPS)
            if TEST and self.frame >= TEST:
                pygame.image.save(self.canvas, os.environ.get("ARCADE_SHOT", "shot.png"))
                print("TEST OK", self.title, "state", self.state, "frames", self.frame)
                pygame.quit()
                return

# ============================================================================
#  ΤΟ ΠΑΙΧΝΙΔΙ
# ============================================================================

"""ΝΥΧΤΑ ΤΩΝ ΖΟΜΠΙ — επιβίωσε 10 λεπτά. Τα όπλα πυροβολούν ΜΟΝΑ τους, εσύ μόνο κινείσαι.
Βελάκια/WASD κίνηση · 1/2/3 επιλογή αναβάθμισης · Space έναρξη · S κατάστημα
"""

K = pygame
WEAPONS = {
    "pistol": dict(name="Πιστόλι", desc="Πυροβολεί τον πιο κοντινό εχθρό", col=(255, 230, 120)),
    "shotgun": dict(name="Καραμπίνα", desc="Βεντάλια από σφαίρες", col=(255, 160, 80)),
    "blades": dict(name="Ιπτάμενα Μαχαίρια", desc="Γυρίζουν γύρω σου", col=(180, 220, 255)),
    "aura": dict(name="Σκόρδο", desc="Καίει όσους πλησιάζουν", col=(200, 255, 200)),
    "lightning": dict(name="Κεραυνός", desc="Χτυπά τυχαίους εχθρούς", col=(150, 200, 255)),
    "bomb": dict(name="Βόμβα Φωτιάς", desc="Εκρήγνυται σε ομάδες", col=(255, 100, 60)),
}
PASSIVES = {
    "speed": dict(name="Παπούτσια", desc="+12% ταχύτητα", col=(120, 255, 200)),
    "heart": dict(name="Καρδιά", desc="+25 ζωή και γιατρειά", col=(255, 90, 110)),
    "magnet": dict(name="Μαγνήτης", desc="Μαζεύεις από πιο μακριά", col=(200, 120, 255)),
    "power": dict(name="Δύναμη", desc="+15% ζημιά", col=(255, 120, 60)),
    "haste": dict(name="Βιασύνη", desc="Όπλα 10% πιο γρήγορα", col=(255, 255, 120)),
}
ENEMIES = {
    #       hp  speed  dmg  r   color            xp
    "zombie": (10, 0.9, 8, 14, (90, 160, 80), 1),
    "runner": (6, 1.9, 6, 11, (200, 80, 70), 1),
    "brute": (60, 0.6, 18, 24, (70, 110, 60), 5),
    "spitter": (16, 0.7, 6, 14, (170, 200, 60), 3),
    "bat": (5, 2.4, 5, 9, (120, 90, 160), 1),
    "boss": (900, 0.8, 30, 46, (120, 40, 60), 60),
}
SHOP = [("hp", "Ζωή +10", 60), ("spd", "Ταχύτητα +4%", 80), ("dmg", "Ζημιά +6%", 100), ("mag", "Μαγνήτης +10%", 50)]
WIN_TIME = 10 * 60 * 60


class ZombieNight(App):
    title = "Νύχτα των Ζόμπι"
    key = "zombie"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_1, K.K_2]

    def setup(self):
        self.mine.setdefault("gold", 0)
        self.mine.setdefault("perm", {})
        self.ground = self.make_ground()
        self.reset()

    def make_ground(self):
        tile = pygame.Surface((256, 256))
        tile.fill((28, 40, 30))
        rnd = random.Random(7)
        for _ in range(140):
            x, y = rnd.randrange(256), rnd.randrange(256)
            c = rnd.choice([(34, 52, 36), (24, 34, 26), (40, 58, 40)])
            pygame.draw.circle(tile, c, (x, y), rnd.randint(2, 9))
        for _ in range(30):
            x, y = rnd.randrange(256), rnd.randrange(256)
            pygame.draw.line(tile, (60, 90, 55), (x, y), (x + rnd.randint(-3, 3), y - 6), 2)
        return tile

    def perm(self, k):
        return self.mine["perm"].get(k, 0)

    def reset(self):
        self.px, self.py = 0.0, 0.0
        self.max_hp = 100 + 10 * self.perm("hp")
        self.hp = self.max_hp
        self.speed = 2.6 * (1 + 0.04 * self.perm("spd"))
        self.dmg_mult = 1 + 0.06 * self.perm("dmg")
        self.magnet = 70 * (1 + 0.1 * self.perm("mag"))
        self.haste = 1.0
        self.level, self.xp, self.xp_need = 1, 0, 5
        self.weapons = {"pistol": 1}
        self.passives = {}
        self.cd = {}
        self.enemies, self.bullets, self.ebullets, self.gems, self.bombs, self.bolts = [], [], [], [], [], []
        self.time = 0
        self.kills = 0
        self.inv = 0
        self.face = (1, 0)
        self.choices = []
        self.next_boss = 2 * 60 * 60
        self.boss_alive = False
        self.gold_run = 0
        self.message = ("Επιβίωσε 10 λεπτά!", 180)

    # ---------- εχθροί ----------
    def spawn(self, kind, x=None, y=None):
        hp, sp, dmg, r, col, xp = ENEMIES[kind]
        if x is None:
            a = random.uniform(0, math.tau)
            d = random.uniform(560, 680)
            x, y = self.px + math.cos(a) * d, self.py + math.sin(a) * d
        scale = 1 + self.time / (60 * 60) * 0.35
        self.enemies.append(dict(k=kind, x=x, y=y, hp=hp * scale, max=hp * scale, sp=sp * random.uniform(0.9, 1.1), dmg=dmg,
                                 r=r, col=col, xp=xp, hit=0, kx=0.0, ky=0.0, cd=random.randint(60, 160), wob=random.random() * 9))

    def spawner(self):
        t = self.time / 60
        rate = max(4, int(40 - t * 0.09))
        if self.frame % rate == 0 and len(self.enemies) < 260:
            n = 1 + int(t / 60)
            for _ in range(n):
                roll = random.random()
                if t > 200 and roll < 0.12:
                    self.spawn("brute")
                elif t > 90 and roll < 0.3:
                    self.spawn("spitter" if random.random() < 0.4 else "runner")
                elif t > 300 and roll < 0.45:
                    self.spawn("bat")
                else:
                    self.spawn("zombie")
        if self.frame % 1500 == 0 and t > 20:          # ορδή σε κύκλο
            for i in range(24):
                a = i / 24 * math.tau
                self.spawn("zombie" if t < 240 else "runner", self.px + math.cos(a) * 520, self.py + math.sin(a) * 520)
            self.message = ("ΟΡΔΗ!", 90)
        if self.time >= self.next_boss:
            self.next_boss += 2 * 60 * 60
            self.spawn("boss")
            self.boss_alive = True
            self.message = ("Ο ΓΙΓΑΝΤΑΣ ΞΥΠΝΗΣΕ!", 150)
            self.sfx.play("boom")
            self.shake = 12

    def hurt(self, e, dmg, kx=0.0, ky=0.0):
        dmg *= self.dmg_mult
        e["hp"] -= dmg
        e["hit"] = 6
        e["kx"] += kx
        e["ky"] += ky
        if random.random() < 0.35:
            self.float_text(e["x"], e["y"] - e["r"], f"{dmg:.0f}", (255, 255, 255), 16)
        if e["hp"] <= 0 and not e.get("dead"):
            e["dead"] = True
            self.kills += 1
            self.burst(e["x"], e["y"], e["col"], 10 if e["k"] != "boss" else 60, 4 if e["k"] != "boss" else 9)
            self.gems.append([e["x"], e["y"], e["xp"]])
            if random.random() < 0.012 or e["k"] == "boss":
                self.gems.append([e["x"] + 20, e["y"], -1])       # μπουτάκι (ζωή)
            if random.random() < 0.05 or e["k"] in ("brute", "boss"):
                self.gems.append([e["x"] - 15, e["y"] + 10, -2 if e["k"] != "boss" else -3])  # χρυσός
            if e["k"] == "boss":
                self.boss_alive = False
                self.shake = 20
                self.flash = 10
                self.sfx.play("boom")
                self.message = ("ΝΙΚΗΣΕΣ ΤΟΝ ΓΙΓΑΝΤΑ!", 150)
            else:
                self.sfx.play("hit")

    def nearest(self, maxd=9999):
        best, bd = None, maxd * maxd
        for e in self.enemies:
            d = (e["x"] - self.px) ** 2 + (e["y"] - self.py) ** 2
            if d < bd:
                best, bd = e, d
        return best

    # ---------- όπλα ----------
    def ready(self, name, base):
        self.cd[name] = self.cd.get(name, 0) - 1
        if self.cd[name] <= 0:
            self.cd[name] = int(base * self.haste)
            return True
        return False

    def fire(self, ang, spd=9, dmg=6, pierce=1, col=(255, 230, 120), r=4, life=70):
        self.bullets.append(dict(x=self.px, y=self.py, vx=math.cos(ang) * spd, vy=math.sin(ang) * spd, dmg=dmg, p=pierce,
                                 col=col, r=r, life=life, hits=set()))

    def weapons_update(self):
        w = self.weapons
        if "pistol" in w:
            lv = w["pistol"]
            if self.ready("pistol", 34 - lv * 4):
                t = self.nearest(520)
                if t:
                    a = math.atan2(t["y"] - self.py, t["x"] - self.px)
                    for i in range(1 + (lv >= 3) + (lv >= 5)):
                        self.fire(a + (i - (lv >= 3) * 0.5) * 0.12, 10, 7 + lv * 2, 1 + lv // 2)
                    self.sfx.play("shoot")
        if "shotgun" in w:
            lv = w["shotgun"]
            if self.ready("shotgun", 70 - lv * 6):
                a = math.atan2(self.face[1], self.face[0])
                n = 3 + lv
                for i in range(n):
                    self.fire(a + (i - (n - 1) / 2) * 0.16, 8, 6 + lv * 2, 1, (255, 160, 80), 4, 35)
                self.sfx.play("shoot")
        if "blades" in w:
            lv = w["blades"]
            n = 1 + lv
            rad = 70 + lv * 6
            for i in range(n):
                a = self.frame * (0.06 + lv * 0.006) + i / n * math.tau
                bx, by = self.px + math.cos(a) * rad, self.py + math.sin(a) * rad
                for e in self.enemies:
                    if (e["x"] - bx) ** 2 + (e["y"] - by) ** 2 < (e["r"] + 12) ** 2 and e["hit"] <= 0:
                        self.hurt(e, 8 + lv * 3, math.cos(a) * 4, math.sin(a) * 4)
        if "aura" in w:
            lv = w["aura"]
            if self.frame % 20 == 0:
                rad = 60 + lv * 12
                for e in self.enemies:
                    if (e["x"] - self.px) ** 2 + (e["y"] - self.py) ** 2 < (rad + e["r"]) ** 2:
                        self.hurt(e, 3 + lv * 2)
        if "lightning" in w:
            lv = w["lightning"]
            if self.ready("lightning", 100 - lv * 10) and self.enemies:
                near = [e for e in self.enemies if abs(e["x"] - self.px) < 480 and abs(e["y"] - self.py) < 280]
                for e in random.sample(near, min(len(near), lv + 1)):
                    self.bolts.append([e["x"], e["y"], 14])
                    self.hurt(e, 20 + lv * 8)
                if near:
                    self.sfx.play("power")
        if "bomb" in w:
            lv = w["bomb"]
            if self.ready("bomb", 150 - lv * 15):
                t = self.nearest(420)
                tx, ty = (t["x"], t["y"]) if t else (self.px + random.uniform(-200, 200), self.py + random.uniform(-150, 150))
                self.bombs.append([self.px, self.py, tx, ty, 0, 40, 60 + lv * 12, 25 + lv * 10])

    def update_bullets(self):
        for b in self.bullets:
            b["x"] += b["vx"]
            b["y"] += b["vy"]
            b["life"] -= 1
            for e in self.enemies:
                if id(e) in b["hits"]:
                    continue
                if (e["x"] - b["x"]) ** 2 + (e["y"] - b["y"]) ** 2 < (e["r"] + b["r"]) ** 2:
                    b["hits"].add(id(e))
                    self.hurt(e, b["dmg"], b["vx"] * 0.4, b["vy"] * 0.4)
                    b["p"] -= 1
                    if b["p"] <= 0:
                        b["life"] = 0
                        break
        self.bullets = [b for b in self.bullets if b["life"] > 0]
        for bm in self.bombs:
            bm[4] += 1
            if bm[4] == bm[5]:
                x, y, rad = bm[2], bm[3], bm[6]
                self.burst(x, y, (255, 140, 40), 30, 7)
                self.shake = max(self.shake, 6)
                self.sfx.play("boom")
                for e in self.enemies:
                    if (e["x"] - x) ** 2 + (e["y"] - y) ** 2 < (rad + e["r"]) ** 2:
                        self.hurt(e, bm[7])
        self.bombs = [b for b in self.bombs if b[4] < b[5]]
        for bl in self.bolts:
            bl[2] -= 1
        self.bolts = [b for b in self.bolts if b[2] > 0]
        for b in self.ebullets:
            b[0] += b[2]
            b[1] += b[3]
            b[4] -= 1
            if (b[0] - self.px) ** 2 + (b[1] - self.py) ** 2 < 18 ** 2:
                b[4] = 0
                self.damage(8)
        self.ebullets = [b for b in self.ebullets if b[4] > 0]

    def damage(self, d):
        if self.inv > 0:
            return
        self.hp -= d
        self.inv = 30
        self.shake = 6
        self.sfx.play("hit")
        self.burst(self.px, self.py, (255, 60, 60), 8)
        if self.hp <= 0:
            self.end(False)

    def end(self, won):
        self.state = "won" if won else "over"
        bonus = self.kills // 10 + self.time // 600 + (200 if won else 0)
        self.gold_run += bonus
        self.mine["gold"] += self.gold_run
        self.new_record = self.record(self.time, "best_time")
        self.record(self.kills, "best_kills")
        self.save()
        self.sfx.play("level" if won else "lose")

    def update_enemies(self):
        grid = {}
        for e in self.enemies:
            grid.setdefault((int(e["x"] // 40), int(e["y"] // 40)), []).append(e)
        for e in self.enemies:
            dx, dy = self.px - e["x"], self.py - e["y"]
            d = math.hypot(dx, dy) or 1
            sp = e["sp"]
            if e["k"] == "bat":
                ang = math.atan2(dy, dx) + math.sin(self.frame / 10 + e["wob"]) * 0.9
                mx, my = math.cos(ang) * sp, math.sin(ang) * sp
            elif e["k"] == "spitter" and d < 260:
                mx, my = -dx / d * sp * 0.5, -dy / d * sp * 0.5
            else:
                mx, my = dx / d * sp, dy / d * sp
            if e["k"] in ("spitter", "boss"):
                e["cd"] -= 1
                if e["cd"] <= 0:
                    e["cd"] = 110 if e["k"] == "spitter" else 70
                    a = math.atan2(dy, dx)
                    shots = [0] if e["k"] == "spitter" else [-0.3, -0.15, 0, 0.15, 0.3]
                    for s in shots:
                        self.ebullets.append([e["x"], e["y"], math.cos(a + s) * 3.4, math.sin(a + s) * 3.4, 180])
                    if e["k"] == "boss" and random.random() < 0.4:
                        for _ in range(4):
                            self.spawn("zombie", e["x"] + random.uniform(-60, 60), e["y"] + random.uniform(-60, 60))
            # απώθηση από γείτονες
            cx, cy = int(e["x"] // 40), int(e["y"] // 40)
            for o in grid.get((cx, cy), ()):
                if o is e:
                    continue
                ox, oy = e["x"] - o["x"], e["y"] - o["y"]
                dd = ox * ox + oy * oy
                rr = (e["r"] + o["r"]) * 0.9
                if 0 < dd < rr * rr:
                    dd = math.sqrt(dd)
                    push = (rr - dd) / dd * 0.25
                    mx += ox * push
                    my += oy * push
            e["x"] += mx + e["kx"]
            e["y"] += my + e["ky"]
            e["kx"] *= 0.8
            e["ky"] *= 0.8
            e["hit"] = max(0, e["hit"] - 1)
            if d < e["r"] + 14:
                self.damage(e["dmg"])
            if d > 1100 and e["k"] != "boss":        # πολύ μακριά → ξαναεμφάνιση κοντά
                a = random.uniform(0, math.tau)
                e["x"], e["y"] = self.px + math.cos(a) * 600, self.py + math.sin(a) * 600
        self.enemies = [e for e in self.enemies if not e.get("dead")]

    def update_gems(self):
        for g in self.gems:
            dx, dy = self.px - g[0], self.py - g[1]
            d = math.hypot(dx, dy) or 1
            if d < self.magnet or (g[2] == -3):
                g[0] += dx / d * 7
                g[1] += dy / d * 7
            if d < 18:
                g.append("got")
                if g[2] == -1:
                    self.hp = min(self.max_hp, self.hp + 30)
                    self.float_text(self.px, self.py - 30, "+30 ζωή", (255, 120, 140))
                    self.sfx.play("power")
                elif g[2] in (-2, -3):
                    v = 5 if g[2] == -2 else 50
                    self.gold_run += v
                    self.float_text(self.px, self.py - 30, f"+{v} χρυσός", (255, 215, 80))
                    self.sfx.play("coin")
                else:
                    self.xp += g[2]
                    self.sfx.play("coin")
                    if self.xp >= self.xp_need:
                        self.xp -= self.xp_need
                        self.level += 1
                        self.xp_need = int(5 + self.level * 4.5 + self.level ** 1.6)
                        self.open_levelup()
        self.gems = [g for g in self.gems if len(g) == 3]
        if len(self.gems) > 400:                    # συγχώνευση για ταχύτητα
            total = sum(g[2] for g in self.gems[:200] if g[2] > 0)
            self.gems = self.gems[200:] + [[self.px + 300, self.py, total]]

    def open_levelup(self):
        pool = []
        for k in WEAPONS:
            lv = self.weapons.get(k, 0)
            if lv < 5 and (lv or len(self.weapons) < 4):
                pool.append(("w", k, lv + 1))
        for k in PASSIVES:
            lv = self.passives.get(k, 0)
            if lv < 5:
                pool.append(("p", k, lv + 1))
        random.shuffle(pool)
        self.choices = pool[:3] or [("p", "heart", 1)]
        self.state = "levelup"
        self.sfx.play("level")
        self.flash = 6

    def take(self, ch):
        kind, k, lv = ch
        if kind == "w":
            self.weapons[k] = lv
        else:
            self.passives[k] = lv
            if k == "speed":
                self.speed *= 1.12
            elif k == "heart":
                self.max_hp += 25
                self.hp = min(self.max_hp, self.hp + 50)
            elif k == "magnet":
                self.magnet *= 1.4
            elif k == "power":
                self.dmg_mult *= 1.15
            elif k == "haste":
                self.haste *= 0.9
        self.state = "play"

    # ---------- κύκλος ----------
    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.reset()
                self.state = "play"
            if self.pressed(K.K_s):
                self.state = "shop"
            return
        if self.state == "shop":
            for i, (k, name, cost) in enumerate(SHOP):
                price = cost * (1 + self.perm(k))
                if self.pressed(K.K_1 + i) and self.mine["gold"] >= price and self.perm(k) < 10:
                    self.mine["gold"] -= price
                    self.mine["perm"][k] = self.perm(k) + 1
                    self.save()
                    self.sfx.play("power")
            if self.pressed(K.K_SPACE, K.K_RETURN, K.K_BACKSPACE):
                self.state = "menu"
            return
        if self.state in ("over", "won"):
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        if self.state == "levelup":
            for i in range(len(self.choices)):
                if self.pressed(K.K_1 + i, K.K_KP1 + i):
                    self.take(self.choices[i])
            return
        # παιχνίδι
        dx = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        dy = self.held(K.K_DOWN, K.K_s) - self.held(K.K_UP, K.K_w)
        if dx or dy:
            n = math.hypot(dx, dy)
            self.px += dx / n * self.speed
            self.py += dy / n * self.speed
            self.face = (dx / n, dy / n)
        self.time += 1
        self.inv = max(0, self.inv - 1)
        self.spawner()
        self.weapons_update()
        self.update_bullets()
        self.update_enemies()
        self.update_gems()
        if self.time >= WIN_TIME and self.state == "play":
            self.end(True)
        if self.message[1] > 0:
            self.message = (self.message[0], self.message[1] - 1)

    def draw(self):
        c = self.canvas
        camx, camy = self.px - W / 2, self.py - H / 2
        gx, gy = -int(camx) % 256, -int(camy) % 256
        for x in range(gx - 256, W, 256):
            for y in range(gy - 256, H, 256):
                c.blit(self.ground, (x, y))
        # νύχτα που βαθαίνει
        if self.state != "menu":
            for g in self.gems:
                x, y = g[0] - camx, g[1] - camy
                if -10 < x < W + 10 and -10 < y < H + 10:
                    if g[2] == -1:
                        pygame.draw.circle(c, (255, 80, 100), (x, y), 8)
                        pygame.draw.circle(c, (255, 200, 210), (x - 2, y - 2), 3)
                    elif g[2] in (-2, -3):
                        pygame.draw.circle(c, (255, 210, 60), (x, y), 7 if g[2] == -2 else 12)
                        pygame.draw.circle(c, (255, 250, 180), (x - 2, y - 2), 2)
                    else:
                        col = (80, 200, 255) if g[2] < 3 else (120, 255, 120) if g[2] < 10 else (255, 90, 220)
                        pygame.draw.polygon(c, col, [(x, y - 7), (x + 5, y), (x, y + 7), (x - 5, y)])
            if "aura" in self.weapons:
                rad = 60 + self.weapons["aura"] * 12
                s = pygame.Surface((rad * 2, rad * 2), pygame.SRCALPHA)
                pygame.draw.circle(s, (180, 255, 180, 40 + int(10 * math.sin(self.frame / 8))), (rad, rad), rad)
                c.blit(s, (W / 2 - rad, H / 2 - rad))
            for bm in self.bombs:
                t = bm[4] / bm[5]
                x = lerp(bm[0], bm[2], t) - camx
                y = lerp(bm[1], bm[3], t) - camy - math.sin(t * math.pi) * 90
                pygame.draw.circle(c, (90, 30, 20), (bm[2] - camx, bm[3] - camy), int(bm[6] * t), 1)
                pygame.draw.circle(c, (255, 120, 40), (x, y), 7)
            for e in self.enemies:
                self.draw_enemy(e, camx, camy)
            for b in self.ebullets:
                pygame.draw.circle(c, (170, 230, 60), (b[0] - camx, b[1] - camy), 6)
            for b in self.bullets:
                pygame.draw.circle(c, b["col"], (b["x"] - camx, b["y"] - camy), b["r"])
            for bx, by, life in self.bolts:
                pts = [(bx - camx + random.randint(-10, 10), by - camy - 300 + i * 60) for i in range(5)] + [(bx - camx, by - camy)]
                pygame.draw.lines(c, (200, 230, 255), False, pts, 3)
            if "blades" in self.weapons:
                lv = self.weapons["blades"]
                n, rad = 1 + lv, 70 + lv * 6
                for i in range(n):
                    a = self.frame * (0.06 + lv * 0.006) + i / n * math.tau
                    bx, by = W / 2 + math.cos(a) * rad, H / 2 + math.sin(a) * rad
                    pts = [(bx + math.cos(a + k * 2.1 + self.frame * 0.3) * 12, by + math.sin(a + k * 2.1 + self.frame * 0.3) * 12) for k in range(3)]
                    pygame.draw.polygon(c, (200, 230, 255), pts)
            self.draw_player()
        self.draw_fx(camx, camy)
        # σκοτάδι γύρω από την οθόνη
        dark = pygame.Surface((W, H), pygame.SRCALPHA)
        night = min(150, 40 + self.time // 400)
        dark.fill((0, 0, 20, night))
        pygame.draw.circle(dark, (0, 0, 0, 0), (W // 2, H // 2), 330)
        c.blit(dark, (0, 0))
        if self.state == "menu":
            self.menu_overlay("ΝΥΧΤΑ ΤΩΝ ΖΟΜΠΙ", ["Επιβίωσε 10 λεπτά μέσα στην ορδή!", "Τα όπλα πυροβολούν μόνα τους · εσύ κινείσαι",
                                                  "SPACE παιχνίδι     S κατάστημα",
                                                  f"Ρεκόρ: {self.fmt_time(self.best('best_time'))}   ·   Χρυσός: {self.mine['gold']}"], (140, 255, 120))
            return
        if self.state == "shop":
            self.draw_shop()
            return
        self.draw_hud()
        if self.state == "levelup":
            self.draw_levelup()
        elif self.state in ("over", "won"):
            title = "ΝΙΚΗ! ΕΠΕΖΗΣΕΣ!" if self.state == "won" else "ΣΕ ΕΦΑΓΑΝ!"
            col = (255, 220, 90) if self.state == "won" else (255, 90, 90)
            self.menu_overlay(title, [f"Χρόνος: {self.fmt_time(self.time)}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_record else ""),
                                      f"Εχθροί: {self.kills}   Επίπεδο: {self.level}", f"Χρυσός: +{self.gold_run} (σύνολο {self.mine['gold']})",
                                      "SPACE συνέχεια"], col)

    def draw_player(self):
        c = self.canvas
        x, y = W // 2, H // 2
        if self.inv and self.frame % 6 < 3:
            return
        bob = math.sin(self.frame / 5) * 2 if (self.held(K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_a, K.K_d, K.K_w, K.K_s)) else 0
        pygame.draw.ellipse(c, (0, 0, 0), (x - 14, y + 12, 28, 8))
        pygame.draw.rect(c, (60, 90, 200), (x - 10, y - 6 + bob, 20, 20), border_radius=5)
        pygame.draw.circle(c, (255, 210, 170), (x, y - 12 + bob), 10)
        pygame.draw.rect(c, (140, 70, 30), (x - 10, y - 22 + bob, 20, 7), border_radius=3)
        fx, fy = self.face
        pygame.draw.circle(c, (20, 20, 20), (x + fx * 4 - 3, y - 12 + bob + fy * 2), 2)
        pygame.draw.circle(c, (20, 20, 20), (x + fx * 4 + 3, y - 12 + bob + fy * 2), 2)

    def draw_enemy(self, e, camx, camy):
        c = self.canvas
        x, y = e["x"] - camx, e["y"] - camy
        r = e["r"]
        if x < -60 or x > W + 60 or y < -60 or y > H + 60:
            return
        col = (255, 255, 255) if e["hit"] else e["col"]
        bob = math.sin(self.frame / 6 + e["wob"]) * 2
        pygame.draw.ellipse(c, (0, 0, 0), (x - r, y + r * 0.7, r * 2, r * 0.5))
        if e["k"] == "bat":
            flap = math.sin(self.frame / 3 + e["wob"]) * 8
            pygame.draw.polygon(c, col, [(x, y), (x - 20, y - 6 + flap), (x - 8, y + 4)])
            pygame.draw.polygon(c, col, [(x, y), (x + 20, y - 6 + flap), (x + 8, y + 4)])
            pygame.draw.circle(c, col, (x, y), r)
            pygame.draw.circle(c, (255, 60, 60), (x - 3, y - 2), 2)
            pygame.draw.circle(c, (255, 60, 60), (x + 3, y - 2), 2)
            return
        pygame.draw.circle(c, col, (x, y + bob), r)
        arm = math.sin(self.frame / 8 + e["wob"]) * 3
        dirx = 1 if self.px > e["x"] else -1
        pygame.draw.line(c, col, (x, y + bob), (x + dirx * (r + 8), y - 4 + arm), max(3, r // 3))
        pygame.draw.circle(c, (255, 240, 120) if e["k"] != "boss" else (255, 60, 60), (x + dirx * r * 0.35 - 3, y - r * 0.25 + bob), max(2, r // 6))
        pygame.draw.circle(c, (255, 240, 120) if e["k"] != "boss" else (255, 60, 60), (x + dirx * r * 0.35 + 4, y - r * 0.25 + bob), max(2, r // 6))
        if e["k"] == "boss" or e["k"] == "brute":
            w = r * 2
            pygame.draw.rect(c, (40, 0, 0), (x - w / 2, y - r - 14, w, 6))
            pygame.draw.rect(c, (255, 60, 60), (x - w / 2, y - r - 14, w * max(0, e["hp"]) / e["max"], 6))

    def draw_hud(self):
        c = self.canvas
        pygame.draw.rect(c, (20, 20, 40), (0, 0, W, 12))
        pygame.draw.rect(c, (80, 200, 255), (0, 0, W * self.xp / self.xp_need, 12))
        self.text(f"Επ. {self.level}", 10, 16, 20, (180, 230, 255))
        pygame.draw.rect(c, (60, 0, 0), (W // 2 - 30, H // 2 + 24, 60, 6))
        pygame.draw.rect(c, (255, 60, 80), (W // 2 - 30, H // 2 + 24, 60 * max(0, self.hp) / self.max_hp, 6))
        self.text(self.fmt_time(self.time), W // 2, 30, 34, (255, 255, 255), "center")
        self.text(f"Εχθροί {self.kills}", W - 12, 16, 22, (255, 200, 200), "right")
        self.text(f"● {self.gold_run}", W - 12, 42, 20, (255, 215, 80), "right")
        x = 10
        for k, lv in list(self.weapons.items()) + list(self.passives.items()):
            d = WEAPONS.get(k) or PASSIVES[k]
            pygame.draw.rect(c, (20, 20, 30), (x, H - 44, 36, 36), border_radius=6)
            pygame.draw.rect(c, d["col"], (x, H - 44, 36, 36), 2, border_radius=6)
            self.text(d["name"][0], x + 18, H - 30, 20, d["col"], "center")
            self.text(str(lv), x + 32, H - 22, 13, (255, 255, 255), "right")
            x += 42
        if self.message[1] > 0:
            self.text(self.message[0], W // 2, 110, 40, (255, 220, 90), "center")

    def draw_levelup(self):
        self.panel((0, 0, W, H), (0, 0, 0), 150)
        self.text("ΑΝΕΒΗΚΕΣ ΕΠΙΠΕΔΟ! Διάλεξε με 1, 2 ή 3", W // 2, 90, 34, (255, 230, 100), "center")
        for i, (kind, k, lv) in enumerate(self.choices):
            d = WEAPONS[k] if kind == "w" else PASSIVES[k]
            x = W // 2 - 420 + i * 290
            y = 160 + math.sin(self.frame / 15 + i) * 5
            self.panel((x, y, 260, 260), (25, 25, 45), 240, d["col"])
            self.text(str(i + 1), x + 22, y + 12, 34, d["col"])
            self.text(d["name"], x + 130, y + 90, 26, d["col"], "center")
            self.text("ΝΕΟ!" if lv == 1 else f"Επίπεδο {lv}", x + 130, y + 130, 22, (255, 255, 255), "center")
            self.text(d["desc"], x + 130, y + 180, 17, (200, 200, 220), "center")

    def draw_shop(self):
        self.panel((0, 0, W, H), (0, 0, 0), 190)
        self.text("ΚΑΤΑΣΤΗΜΑ — μόνιμες αναβαθμίσεις", W // 2, 70, 36, (255, 215, 80), "center")
        self.text(f"Χρυσός: {self.mine['gold']}", W // 2, 120, 26, (255, 215, 80), "center")
        for i, (k, name, cost) in enumerate(SHOP):
            price = cost * (1 + self.perm(k))
            y = 170 + i * 70
            self.panel((W // 2 - 300, y, 600, 58), (25, 25, 45), 230, (120, 120, 160))
            self.text(f"{i + 1}.  {name}", W // 2 - 280, y + 14, 26)
            self.text(f"επ. {self.perm(k)}/10", W // 2 + 60, y + 16, 22, (180, 180, 200))
            ok = self.mine["gold"] >= price and self.perm(k) < 10
            self.text("ΜΕΓΙΣΤΟ" if self.perm(k) >= 10 else f"● {price}", W // 2 + 280, y + 14, 26,
                      (120, 255, 120) if ok else (150, 150, 150), "right")
        self.text("Πάτα 1-4 για αγορά · SPACE πίσω", W // 2, H - 50, 22, (200, 200, 220), "center")

    @staticmethod
    def fmt_time(f):
        s = f // 60
        return f"{s // 60:02d}:{s % 60:02d}"


if __name__ == "__main__":
    ZombieNight().run()
