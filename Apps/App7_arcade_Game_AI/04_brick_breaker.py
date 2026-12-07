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

"""ΤΟΥΒΛΑΚΙΑ — σπάσε όλα τα τούβλα σε 12 πίστες με δυνάμεις.
←/→ ρακέτα · Space εκτόξευση μπάλας / πυρά λέιζερ
Τούβλα: αριθμοί = αντοχή · # άσπαστο · X εκρηκτικό
"""

K = pygame
LEVELS = [
    ["111111111111", "111111111111", "222222222222", "111111111111"],
    ["1 1 1 1 1 1 ", " 2 2 2 2 2 2", "1 1 1 1 1 1 ", " 2 2 2 2 2 2", "1 1 1 1 1 1 "],
    ["     33     ", "    3223    ", "   321123   ", "  32111123  ", "   321123   ", "    3223    ", "     33     "],
    ["XXXXXXXXXXXX", "111111111111", "222222222222", "333333333333"],
    ["#1111111111#", "#2222222222#", "#3333333333#", "#    XX    #", "####    ####"],
    ["1  2  3  2  1", " 1 2 X 2 1  ", "  12XXX21   ", " 1 2 X 2 1  ", "1  2  3  2  1"],
    ["333333333333", "3##########3", "3X11111111X3", "3##########3", "333333333333"],
    [" 2 2    2 2 ", "2X2X2  2X2X2", " 2 2    2 2 ", "            ", "  33333333  ", "  3XXXXXX3  "],
    ["1#1#1#1#1#1#", "#2#2#2#2#2#2", "3#3#3#3#3#3#", "XXXXXXXXXXXX"],
    ["    3333    ", "  33XXXX33  ", " 3XX2222XX3 ", "3X22111122X3", " 3XX2222XX3 ", "  33XXXX33  ", "    3333    "],
    ["#3#3#3#3#3#3", "3X3X3X3X3X3X", "#3#3#3#3#3#3", "222222222222", "111111111111"],
    ["333333333333", "3XXXXXXXXXX3", "3X########X3", "3X#333333#X3", "3X########X3", "3XXXXXXXXXX3", "333333333333"],
]
POWERS = {"W": ("ΦΑΡΔΙΑ", (90, 200, 255)), "M": ("ΤΡΙΠΛΗ ΜΠΑΛΑ", (255, 120, 220)), "L": ("ΛΕΙΖΕΡ", (255, 80, 80)),
          "S": ("ΑΡΓΗ", (120, 255, 150)), "+": ("+1 ΖΩΗ", (255, 230, 90)), "F": ("ΦΩΤΙΑ", (255, 150, 40))}
BW, BH = 72, 26
TOP = 70


class Bricks(App):
    title = "Τουβλάκια"
    key = "bricks"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_SPACE]

    def setup(self):
        self.level_i = 0
        self.lives = 3
        self.score = 0
        self.load_level()

    def load_level(self):
        rows = LEVELS[self.level_i % len(LEVELS)]
        self.bricks = []
        cols = max(len(r) for r in rows)
        bw = min(BW, (W - 40) // cols - 4)
        ox = (W - cols * (bw + 4)) // 2
        hue = (self.level_i * 47) % 360
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch == " ":
                    continue
                hp = {"1": 1, "2": 2, "3": 3, "#": -1, "X": 1}[ch]
                bonus = self.level_i // len(LEVELS)
                if hp > 0 and ch != "X":
                    hp += bonus
                self.bricks.append(dict(r=pygame.Rect(ox + i * (bw + 4), TOP + j * (BH + 4), bw, BH), hp=hp, max=hp, x=ch == "X",
                                        col=hsv(hue + j * 18, 0.7, 1), shake=0))
        self.reset_paddle()
        self.drops = []
        self.lasers = []
        self.message = (f"ΠΙΣΤΑ {self.level_i + 1}", 120)

    def reset_paddle(self):
        self.px = W / 2
        self.pw = 120
        self.balls = [dict(x=W / 2, y=H - 62, vx=0.0, vy=0.0, stuck=True)]
        self.timers = {}

    def speed(self):
        s = 6.0 + self.level_i * 0.35
        return s * (0.65 if "S" in self.timers else 1.0)

    def launch(self, b):
        b["stuck"] = False
        a = random.uniform(-0.5, 0.5) - math.pi / 2
        b["vx"], b["vy"] = math.cos(a) * self.speed(), math.sin(a) * self.speed()

    def update(self):
        go = self.pressed(K.K_SPACE, K.K_RETURN, K.K_UP)
        if self.state == "menu":
            if go:
                self.level_i, self.lives, self.score = 0, 3, 0
                self.load_level()
                self.state = "play"
            return
        if self.state in ("over", "won"):
            if go:
                self.state = "menu"
            return
        # ρακέτα
        mv = (self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)) * 10
        self.px = clamp(self.px + mv, self.pw / 2, W - self.pw / 2)
        target = 180 if "W" in self.timers else 120
        self.pw += (target - self.pw) * 0.15
        for k in list(self.timers):
            self.timers[k] -= 1
            if self.timers[k] <= 0:
                del self.timers[k]
        if go:
            for b in self.balls:
                if b["stuck"]:
                    self.launch(b)
            if "L" in self.timers:
                self.lasers += [[self.px - self.pw / 2 + 8, H - 50], [self.px + self.pw / 2 - 8, H - 50]]
                self.sfx.play("shoot")
        paddle = pygame.Rect(self.px - self.pw / 2, H - 46, self.pw, 14)
        fire = "F" in self.timers
        for b in self.balls:
            if b["stuck"]:
                b["x"], b["y"] = self.px, H - 58
                continue
            # σταθερή ταχύτητα
            sp = math.hypot(b["vx"], b["vy"]) or 1
            want = self.speed()
            b["vx"] *= want / sp
            b["vy"] *= want / sp
            for _ in range(2):                     # δύο υποβήματα για να μην περνάει από τούβλα
                b["x"] += b["vx"] / 2
                b["y"] += b["vy"] / 2
                if b["x"] < 8 or b["x"] > W - 8:
                    b["vx"] *= -1
                    b["x"] = clamp(b["x"], 8, W - 8)
                if b["y"] < 8:
                    b["vy"] = abs(b["vy"])
                br = pygame.Rect(b["x"] - 8, b["y"] - 8, 16, 16)
                if b["vy"] > 0 and br.colliderect(paddle):
                    off = (b["x"] - self.px) / (self.pw / 2)
                    a = -math.pi / 2 + clamp(off, -1, 1) * 1.1
                    b["vx"], b["vy"] = math.cos(a) * want, math.sin(a) * want
                    self.sfx.play("click")
                for bk in self.bricks:
                    if bk["hp"] != 0 and br.colliderect(bk["r"]):
                        if not (fire and bk["hp"] > 0):
                            ox = min(br.right - bk["r"].left, bk["r"].right - br.left)
                            oy = min(br.bottom - bk["r"].top, bk["r"].bottom - br.top)
                            if ox < oy:
                                b["vx"] *= -1
                            else:
                                b["vy"] *= -1
                        self.hit(bk)
                        break
        # χαμένες μπάλες
        self.balls = [b for b in self.balls if b["y"] < H + 20]
        if not self.balls:
            self.lives -= 1
            self.shake = 10
            self.sfx.play("lose")
            if self.lives <= 0:
                self.state = "over"
                self.new_best = self.record(self.score)
                return
            self.reset_paddle()
        # λέιζερ
        for l in self.lasers:
            l[1] -= 12
            for bk in self.bricks:
                if bk["hp"] != 0 and bk["r"].collidepoint(l):
                    self.hit(bk)
                    l[1] = -100
                    break
        self.lasers = [l for l in self.lasers if l[1] > 0]
        # δυνάμεις
        for d in self.drops:
            d[1] += 3
            if paddle.collidepoint(d[0], d[1]):
                d[1] = H + 100
                self.take(d[2])
        self.drops = [d for d in self.drops if d[1] < H + 20]
        self.bricks = [b for b in self.bricks if b["hp"] != 0]
        for bk in self.bricks:
            bk["shake"] = max(0, bk["shake"] - 1)
        if not any(b["hp"] > 0 for b in self.bricks):
            self.score += 500 + self.lives * 100
            self.level_i += 1
            self.sfx.play("level")
            self.flash = 8
            if self.level_i >= len(LEVELS) * 2:
                self.state = "won"
                self.new_best = self.record(self.score)
            else:
                self.load_level()
        if self.message[1] > 0:
            self.message = (self.message[0], self.message[1] - 1)

    def hit(self, bk):
        if bk["hp"] < 0:
            bk["shake"] = 6
            self.sfx.play("click")
            return
        bk["hp"] -= 1
        bk["shake"] = 6
        self.score += 10
        if bk["hp"] <= 0:
            bk["hp"] = 0
            self.score += 40
            cx, cy = bk["r"].center
            self.burst(cx, cy, bk["col"], 14, 4)
            self.sfx.play("hit")
            if random.random() < 0.16:
                self.drops.append([cx, cy, random.choice(list(POWERS))])
            if bk["x"]:
                self.shake = 8
                self.sfx.play("boom")
                self.burst(cx, cy, (255, 150, 40), 30, 7)
                area = bk["r"].inflate(BW * 1.2, BH * 2.4)
                for o in self.bricks:
                    if o is not bk and o["hp"] > 0 and area.colliderect(o["r"]):
                        self.hit(o)

    def take(self, k):
        name, col = POWERS[k]
        self.float_text(self.px, H - 90, name, col, 26)
        self.sfx.play("power")
        if k == "M":
            new = []
            for b in self.balls[:3]:
                for a in (-0.4, 0.4):
                    ang = math.atan2(b["vy"], b["vx"]) + a
                    new.append(dict(x=b["x"], y=b["y"], vx=math.cos(ang), vy=math.sin(ang) if not b["stuck"] else -1, stuck=False))
            self.balls += new
        elif k == "+":
            self.lives += 1
        else:
            self.timers[k] = 600

    def draw(self):
        c = self.canvas
        hue = (self.level_i * 47) % 360
        top, bot = hsv(hue, 0.6, 0.25), hsv(hue + 40, 0.7, 0.08)
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix(top, bot, i / H), (0, i, W, 10))
        for i in range(0, W, 60):
            pygame.draw.line(c, mix(top, (255, 255, 255), 0.05), (i, 0), (i, H))
        for bk in self.bricks:
            r = bk["r"].move(random.randint(-2, 2) if bk["shake"] else 0, 0)
            if bk["hp"] < 0:
                pygame.draw.rect(c, (120, 120, 130), r, border_radius=4)
                pygame.draw.rect(c, (70, 70, 80), r, 3, border_radius=4)
                continue
            col = (255, 120, 40) if bk["x"] else mix(bk["col"], (40, 40, 40), 1 - bk["hp"] / max(1, bk["max"]) * 0.8)
            pygame.draw.rect(c, col, r, border_radius=4)
            pygame.draw.rect(c, mix(col, (255, 255, 255), 0.4), (r.x + 4, r.y + 3, r.w - 8, 5), border_radius=3)
            if bk["x"]:
                self.text("X", r.centerx, r.centery, 18, (60, 20, 0), "center", False)
            elif bk["hp"] > 1:
                self.text(str(bk["hp"]), r.centerx, r.centery, 16, (255, 255, 255), "center")
        for x, y, k in self.drops:
            name, col = POWERS[k]
            pygame.draw.rect(c, col, (x - 20, y - 10, 40, 20), border_radius=10)
            self.text(k, x, y, 16, (20, 20, 20), "center", False)
        for x, y in self.lasers:
            pygame.draw.rect(c, (255, 80, 80), (x - 2, y - 10, 4, 18))
        col = (255, 80, 80) if "L" in self.timers else (220, 230, 255)
        pygame.draw.rect(c, col, (self.px - self.pw / 2, H - 46, self.pw, 14), border_radius=7)
        pygame.draw.rect(c, (255, 255, 255), (self.px - self.pw / 2 + 6, H - 44, self.pw - 12, 4), border_radius=2)
        for b in self.balls:
            bc = (255, 150, 40) if "F" in self.timers else (255, 255, 255)
            pygame.draw.circle(c, mix(bc, (0, 0, 0), 0.6), (b["x"] - b["vx"], b["y"] - b["vy"]), 6)
            pygame.draw.circle(c, bc, (b["x"], b["y"]), 8)
        self.draw_fx()
        self.text(f"Πόντοι {self.score}", 16, 14, 24)
        self.text(f"Πίστα {self.level_i + 1}", W // 2, 26, 24, (255, 255, 255), "center")
        self.text("♥" * self.lives if self.lives < 8 else f"♥ x{self.lives}", W - 16, 12, 26, (255, 90, 110), "right")
        x = 16
        for k, t in self.timers.items():
            self.text(f"{POWERS[k][0]} {t // 60 + 1}", x, H - 26, 16, POWERS[k][1])
            x += 150
        if self.balls and self.balls[0]["stuck"] and self.state == "play":
            self.text("SPACE για εκτόξευση", W // 2, H - 110, 22, (255, 255, 255), "center")
        if self.message[1] > 0 and self.state == "play":
            self.text(self.message[0], W // 2, H // 2 + 40, 50, (255, 230, 90), "center")
        if self.state == "menu":
            self.menu_overlay("ΤΟΥΒΛΑΚΙΑ", ["←/→ ρακέτα · SPACE εκτόξευση", "Μάζεψε δυνάμεις: Φαρδιά, Τριπλή, Λέιζερ, Φωτιά",
                                            "X = εκρηκτικό τούβλο!", f"Ρεκόρ: {self.best()}", "SPACE για αρχή"], (120, 220, 255))
        elif self.state == "over":
            self.menu_overlay("ΤΕΛΟΣ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                        f"Έφτασες στην πίστα {self.level_i + 1}", "SPACE συνέχεια"], (255, 100, 100))
        elif self.state == "won":
            self.menu_overlay("ΤΑ ΕΣΠΑΣΕΣ ΟΛΑ!", [f"Πόντοι: {self.score}", "SPACE συνέχεια"])


if __name__ == "__main__":
    Bricks().run()
