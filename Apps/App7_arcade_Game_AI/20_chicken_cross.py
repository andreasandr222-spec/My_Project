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

"""ΚΟΤΟΠΟΥΛΟ ΣΤΟΝ ΔΡΟΜΟ — πέρνα δρόμους, ποτάμια και ράγες όσο πιο μακριά μπορείς!
Βελάκια ή WASD: ένα πήδημα τη φορά · Πάνω στους κορμούς στο ποτάμι · Μην μείνεις πίσω!
"""

K = pygame
CELL = 48
COLS = W // CELL


class Chicken(App):
    title = "Κοτόπουλο στον Δρόμο"
    key = "chicken"
    test_keys = [K.K_UP, K.K_UP, K.K_LEFT, K.K_RIGHT]

    def setup(self):
        self.reset()

    def reset(self):
        self.rows = {}
        self.px, self.py = COLS // 2, 0
        self.draw_x, self.draw_y = float(self.px * CELL), 0.0
        self.best_row = 0
        self.cam = -2.0 * CELL
        self.dead = False
        self.coins = 0
        self.hop = 0
        for r in range(-4, 20):
            self.make_row(r)

    def make_row(self, r):
        if r <= 2:
            kind = "grass"
        else:
            roll = random.random()
            prev = self.rows.get(r - 1, {}).get("k")
            if roll < 0.32:
                kind = "road"
            elif roll < 0.5:
                kind = "river"
            elif roll < 0.58 and prev != "rail":
                kind = "rail"
            else:
                kind = "grass"
        diff = min(1.0, r / 150)
        row = dict(k=kind, objs=[], trees=set(), coin=None)
        d = random.choice((-1, 1))
        if kind == "road":
            sp = random.uniform(1.5, 3.2) + diff * 3
            n = random.randint(1, 3)
            for i in range(n):
                row["objs"].append(dict(x=random.uniform(0, W) + i * 300, w=random.choice((70, 70, 130)), sp=sp * d,
                                        col=hsv(random.randint(0, 360), 0.7, 0.95)))
        elif kind == "river":
            sp = random.uniform(1.0, 2.2) + diff * 1.5
            x = random.uniform(0, 200)
            while x < W + 200:
                w = random.choice((2, 3, 4)) * CELL
                row["objs"].append(dict(x=x, w=w, sp=sp * d))
                x += w + random.randint(2, 4) * CELL - diff * CELL
        elif kind == "rail":
            row["train"] = dict(x=-3000.0, timer=random.randint(120, 400), d=d)
        else:
            for _ in range(random.randint(0, 4) if r > 2 else 0):
                c = random.randrange(COLS)
                if c != COLS // 2 or r > 3:
                    row["trees"].add(c)
            if random.random() < 0.25 and r > 2:
                row["coin"] = random.randrange(COLS)
        self.rows[r] = row

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.over_t > 30):
                self.reset()
                self.state = "play"
            return
        for r, row in self.rows.items():
            for o in row["objs"]:
                o["x"] += o["sp"]
                if o["sp"] > 0 and o["x"] > W + 100:
                    o["x"] -= W + o["w"] + 250
                elif o["sp"] < 0 and o["x"] + o["w"] < -100:
                    o["x"] += W + o["w"] + 250
            if "train" in row:
                t = row["train"]
                t["timer"] -= 1
                if t["timer"] == 60 and abs(r - self.py) < 8:
                    self.sfx.play("power")
                if t["timer"] <= 0:
                    t["x"] = -900.0 if t["d"] > 0 else W + 100.0
                    t["timer"] = random.randint(300, 600)
                    t["run"] = True
                if t.get("run"):
                    t["x"] += 25 * t["d"]
                    if t["x"] > W + 1000 or t["x"] < -1900:
                        t["run"] = False
        moves = ((K.K_UP, K.K_w, 0, 1), (K.K_DOWN, K.K_s, 0, -1), (K.K_LEFT, K.K_a, -1, 0), (K.K_RIGHT, K.K_d, 1, 0))
        for k1, k2, dx, dy in moves:
            if self.pressed(k1, k2) and self.hop <= 0:
                nx, ny = self.px + dx, self.py + dy
                row = self.rows.get(ny)
                if 0 <= nx < COLS and row and nx not in row["trees"] and ny > self.best_row - 4:
                    self.px, self.py = nx, ny
                    self.hop = 6
                    self.sfx.play("jump")
                    if ny > self.best_row:
                        self.best_row = ny
                    if row.get("coin") == nx:
                        row["coin"] = None
                        self.coins += 1
                        self.sfx.play("coin")
                break
        self.hop -= 1
        row = self.rows[self.py]
        # πάνω σε κορμό
        if row["k"] == "river" and self.hop <= 0:
            cx = self.draw_x + CELL / 2
            log = next((o for o in row["objs"] if o["x"] < cx < o["x"] + o["w"]), None)
            if log:
                self.draw_x += log["sp"]
                self.px = int(clamp(self.draw_x + CELL / 2, 0, W - 1) // CELL)
                if self.draw_x < -CELL / 2 or self.draw_x > W - CELL / 2:
                    self.die("Σε πήρε το ποτάμι!")
                    return
            else:
                self.die("ΠΛΟΥΦ! Έπεσες στο νερό!")
                return
        else:
            self.draw_x += (self.px * CELL - self.draw_x) * 0.4
        self.draw_y += (self.py * CELL - self.draw_y) * 0.4
        me = pygame.Rect(self.draw_x + 10, 0, CELL - 20, 10)
        if row["k"] == "road":
            for o in row["objs"]:
                if me.colliderect((o["x"], 0, o["w"], 10)):
                    self.die("Σε πάτησε αυτοκίνητο!")
                    return
        if row["k"] == "rail" and row["train"].get("run"):
            t = row["train"]
            if me.colliderect((t["x"], 0, 900, 10)):
                self.die("Σε πάτησε το τρένο!")
                return
        # η κάμερα προχωράει μόνη της
        target = self.py * CELL - 2 * CELL
        auto = 0.35 + self.best_row / 500 if self.best_row > 2 else 0.0
        if target > self.cam:
            self.cam += max(auto, (target - self.cam) * 0.1)
        else:
            self.cam += auto
        if self.py * CELL < self.cam - CELL / 2:
            self.die("Έμεινες πίσω!")
            return
        top = int((self.cam + H) // CELL) + 2
        for r in range(top - 25, top + 1):
            if r not in self.rows:
                self.make_row(r)
        for r in [r for r in self.rows if r < self.cam // CELL - 3]:
            del self.rows[r]

    def die(self, why):
        self.state = "over"
        self.over_t = self.frame
        self.why = why
        self.shake = 12
        self.sfx.play("lose")
        self.burst(self.draw_x + CELL / 2, self.sy(self.draw_y) + CELL / 2, (255, 255, 255), 30, 6)
        self.new_best = self.record(self.best_row)
        self.mine["coins"] = self.mine.get("coins", 0) + self.coins
        self.save()

    def sy(self, wy):
        return H - (wy - self.cam) - CELL

    def draw(self):
        c = self.canvas
        c.fill((100, 180, 80))
        for r, row in sorted(self.rows.items()):
            y = self.sy(r * CELL)
            if y < -CELL or y > H:
                continue
            k = row["k"]
            if k == "grass":
                pygame.draw.rect(c, (110, 190, 90) if r % 2 else (100, 180, 80), (0, y, W, CELL))
                for t in row["trees"]:
                    x = t * CELL
                    pygame.draw.rect(c, (110, 70, 40), (x + 18, y + 26, 12, 18))
                    pygame.draw.circle(c, (40, 130, 60), (x + 24, y + 20), 20)
                    pygame.draw.circle(c, (60, 160, 80), (x + 18, y + 14), 8)
                if row["coin"] is not None:
                    w = abs(math.sin(self.frame / 8)) * 18 + 4
                    pygame.draw.ellipse(c, (255, 210, 50), (row["coin"] * CELL + 24 - w / 2, y + 12, w, 24))
            elif k == "road":
                pygame.draw.rect(c, (70, 70, 80), (0, y, W, CELL))
                for x in range(0, W, 60):
                    pygame.draw.rect(c, (200, 200, 200), (x, y + CELL // 2 - 2, 30, 4))
                for o in row["objs"]:
                    pygame.draw.rect(c, o["col"], (o["x"], y + 8, o["w"], CELL - 16), border_radius=8)
                    pygame.draw.rect(c, (40, 60, 90), (o["x"] + (o["w"] - 26 if o["sp"] > 0 else 8), y + 12, 18, CELL - 24), border_radius=4)
                    pygame.draw.circle(c, (20, 20, 20), (o["x"] + 14, y + CELL - 8), 6)
                    pygame.draw.circle(c, (20, 20, 20), (o["x"] + o["w"] - 14, y + CELL - 8), 6)
            elif k == "river":
                pygame.draw.rect(c, (60, 130, 220), (0, y, W, CELL))
                for x in range(int(self.frame % 40) - 40, W, 40):
                    pygame.draw.line(c, (110, 170, 240), (x, y + 12 + (x // 40 % 2) * 20), (x + 16, y + 12 + (x // 40 % 2) * 20), 2)
                for o in row["objs"]:
                    pygame.draw.rect(c, (130, 85, 45), (o["x"], y + 6, o["w"], CELL - 12), border_radius=14)
                    pygame.draw.rect(c, (160, 110, 60), (o["x"] + 6, y + 10, o["w"] - 12, 6), border_radius=3)
            else:
                pygame.draw.rect(c, (120, 100, 90), (0, y, W, CELL))
                for x in range(0, W, 24):
                    pygame.draw.rect(c, (90, 60, 40), (x, y + 6, 10, CELL - 12))
                pygame.draw.rect(c, (180, 180, 190), (0, y + 12, W, 4))
                pygame.draw.rect(c, (180, 180, 190), (0, y + CELL - 16, W, 4))
                t = row["train"]
                if 0 < t["timer"] < 70 and self.frame % 16 < 8:
                    pygame.draw.circle(c, (255, 40, 40), (20, y + CELL // 2), 10)
                if t.get("run"):
                    for i in range(5):
                        pygame.draw.rect(c, (200, 50, 50) if i == 0 else (60, 90, 160), (t["x"] + i * 180, y + 4, 170, CELL - 8), border_radius=6)
        x, y = self.draw_x, self.sy(self.draw_y)
        if self.state != "over":
            hop = math.sin(max(0, self.hop) / 6 * math.pi) * 12
            pygame.draw.ellipse(c, (0, 0, 0), (x + 10, y + 36, 28, 8))
            pygame.draw.rect(c, (250, 250, 250), (x + 10, y + 10 - hop, 28, 28), border_radius=6)
            pygame.draw.rect(c, (230, 40, 40), (x + 20, y + 4 - hop, 8, 8))
            pygame.draw.polygon(c, (255, 160, 30), [(x + 24, y + 22 - hop), (x + 32, y + 26 - hop), (x + 24, y + 30 - hop)])
            pygame.draw.circle(c, (0, 0, 0), (x + 18, y + 20 - hop), 3)
        self.draw_fx()
        self.text(str(self.best_row), 20, 10, 48)
        self.text(f"● {self.coins}", 20, 66, 22, (255, 215, 60))
        self.text(f"Ρεκόρ {self.best()}", W - 16, 14, 22, (255, 255, 255), "right")
        if self.state == "menu":
            self.menu_overlay("ΚΟΤΟΠΟΥΛΟ ΣΤΟΝ ΔΡΟΜΟ", ["Βελάκια: ένα πήδημα τη φορά", "Στο ποτάμι πήδα ΠΑΝΩ στους κορμούς",
                                                      "Όταν αναβοσβήνει κόκκινο, έρχεται τρένο!", "Μην αργείς, η οθόνη προχωράει",
                                                      f"Ρεκόρ: {self.best()}"], (255, 255, 255))
        elif self.state == "over":
            self.menu_overlay(self.why, [f"Έφτασες: {self.best_row}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"],
                              (255, 140, 100))


if __name__ == "__main__":
    Chicken().run()
