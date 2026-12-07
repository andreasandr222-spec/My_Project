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

"""Ο ΜΙΚΡΟΣ ΙΠΠΟΤΗΣ — πλατφόρμες σε 8 κόσμους: λιβάδι, σπηλιά, χιόνι, κάστρο...
←/→ κίνηση · Space/↑ άλμα (κράτα για ψηλότερο) · Πάτα τους εχθρούς από πάνω!
"""

K = pygame
T = 32
ROWS = 17
CHUNKS = {
    "flat": ["            ", "            ", "   C C C    ", "            ", "            ", "            ", "############", "############"],
    "gap": ["              ", "     CCC      ", "              ", "              ", "              ", "              ",
            "#####   ######", "#####   ######"],
    "spikes": ["            ", "     CC     ", "            ", "    ====    ", "            ", "            ", "###^^^^^####",
               "############"],
    "walkers": ["              ", "              ", "     C  C     ", "              ", "              ", "   E     E    ",
                "##############", "##############"],
    "stairs": ["              ", "           C  ", "         ###  ", "      C  ###  ", "      ######  ", "   #########  ",
               "##############", "##############"],
    "floaters": ["                ", "                ", "       CC       ", "      ===       ", "  C        C    ",
                 " ===      ===   ", "###          ###", "###          ###"],
    "boxes": ["            ", "            ", "    ?  ?    ", "            ", "            ", "    E       ", "############",
              "############"],
    "bats": ["              ", "     b        ", "          b   ", "   CCCCCCCC   ", "              ", "              ",
             "##############", "##############"],
    "mover": ["                  ", "                  ", "        CCC       ", "                  ", "    M             ",
              "                  ", "###            ###", "###            ###"],
    "spikepit": ["              ", "              ", "      C       ", "     ===      ", "  ==     ==   ", "              ",
                 "##^^^^^^^^^^##", "##############"],
    "tower": ["              ", "              ", "              ", "      CC   E  ", "  E  ####     ", "     #  #     ",
              "##############", "##############"],
}
DIFFICULTY = {"flat": 0, "walkers": 1, "boxes": 1, "gap": 1, "stairs": 1, "spikes": 2, "bats": 2, "floaters": 2,
              "tower": 2, "mover": 3, "spikepit": 3}
WORLDS = [
    ("Πράσινο Λιβάδι", (130, 200, 255), (90, 170, 70), (120, 80, 50)),
    ("Σκοτεινή Σπηλιά", (30, 25, 40), (110, 100, 120), (70, 60, 80)),
    ("Χρυσή Έρημος", (255, 200, 130), (230, 190, 100), (190, 140, 70)),
    ("Χιονισμένη Κορυφή", (190, 215, 240), (240, 245, 255), (150, 170, 200)),
    ("Στοιχειωμένο Δάσος", (60, 40, 80), (90, 130, 80), (60, 50, 60)),
    ("Λάβα", (80, 20, 20), (120, 60, 50), (70, 30, 30)),
    ("Σύννεφα", (180, 220, 255), (255, 255, 255), (210, 220, 240)),
    ("Το Κάστρο", (40, 40, 60), (140, 140, 160), (90, 90, 110)),
]


def build_level(n):
    rnd = random.Random(n * 7919 + 3)
    start = ["      ", "      ", "      ", "      ", "      ", " P    ", "######", "######"]
    parts = [start, CHUNKS["flat"]]
    pool = [k for k, d in DIFFICULTY.items() if d <= 1 + n // 2]
    for _ in range(7 + n):
        parts.append(CHUNKS[rnd.choice(pool)])
    parts.append(["          ", "          ", "          ", "          ", "          ", "       F  ", "##########", "##########"])
    rows = ["" for _ in range(ROWS)]
    pad = ROWS - 8
    for p in parts:
        w = len(p[0])
        for r in range(ROWS):
            rows[r] += (" " * w) if r < pad else p[r - pad].ljust(w)
    return rows


class Knight(App):
    title = "Ο Μικρός Ιππότης"
    key = "knight"
    test_keys = [K.K_RIGHT, K.K_RIGHT, K.K_SPACE, K.K_LEFT]

    def setup(self):
        self.level_n = 0
        self.lives = 5
        self.coins = 0
        self.load(0)

    def load(self, n):
        self.level_n = n
        rows = build_level(n)
        self.tiles = {}
        self.coin_set = set()
        self.enemies = []
        self.movers = []
        self.w = len(rows[0])
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch in "#=?^":
                    self.tiles[(x, y)] = ch
                elif ch == "C":
                    self.coin_set.add((x, y))
                elif ch == "P":
                    self.spawn = (x * T, y * T)
                elif ch == "F":
                    self.flag = (x * T, y * T)
                elif ch == "E":
                    self.enemies.append(dict(k="walk", x=x * T + 4.0, y=y * T + 8.0, vx=-1.0 - n * 0.1, dead=0))
                elif ch == "b":
                    self.enemies.append(dict(k="bat", x=x * T, y=y * T, ox=x * T, oy=y * T, t=random.random() * 6, dead=0))
                elif ch == "M":
                    self.movers.append(dict(x=x * T, y=y * T, ox=x * T, t=0.0, dx=0.0))
        self.px, self.py = self.spawn
        self.vx = self.vy = 0.0
        self.cam = 0.0
        self.coyote = 0
        self.buffer = 0
        self.facing = 1
        self.on_mover = None
        self.timer = 0
        self.level_coins = 0
        self.inv = 60

    def solid(self, x, y, vy=0.0, prev_bottom=None):
        t = self.tiles.get((int(x // T), int(y // T)))
        if t in ("#", "?", "#u"):
            return True
        if t == "=" and vy >= 0 and prev_bottom is not None and prev_bottom <= (y // T) * T + 2:
            return True
        return False

    def move_player(self):
        pw, ph = 22, 30
        self.px += self.vx
        for yy in (self.py + 2, self.py + ph - 2):
            if self.vx > 0 and self.solid(self.px + pw, yy):
                self.px = (self.px + pw) // T * T - pw - 0.01
                self.vx = 0
            elif self.vx < 0 and self.solid(self.px, yy):
                self.px = (self.px // T + 1) * T
                self.vx = 0
        prev_bottom = self.py + ph
        self.py += self.vy
        ground = False
        if self.vy >= 0:
            for xx in (self.px + 2, self.px + pw - 2):
                if self.solid(xx, self.py + ph, self.vy, prev_bottom):
                    self.py = (self.py + ph) // T * T - ph
                    self.vy = 0
                    ground = True
                    break
        else:
            for xx in (self.px + 2, self.px + pw - 2):
                if self.solid(xx, self.py):
                    cell = (int(xx // T), int(self.py // T))
                    self.py = (self.py // T + 1) * T
                    self.vy = 1
                    if self.tiles.get(cell) == "?":
                        self.tiles[cell] = "#u"
                        self.get_coin(cell[0] * T + 16, cell[1] * T - 10, 3)
                        self.sfx.play("power")
                    else:
                        self.sfx.play("click")
                    break
        self.on_mover = None
        for m in self.movers:
            if self.vy >= 0 and m["x"] - 20 < self.px < m["x"] + 3 * T - 2 and abs(self.py + ph - m["y"]) < 10 and prev_bottom <= m["y"] + 8:
                self.py = m["y"] - ph
                self.vy = 0
                ground = True
                self.on_mover = m
        return ground

    def get_coin(self, x, y, n=1):
        self.coins += n
        self.level_coins += n
        self.sfx.play("coin")
        self.burst(x, y, (255, 215, 60), 6 * n, 3, 20, 3)
        if self.coins >= 100:
            self.coins -= 100
            self.lives += 1
            self.float_text(self.px, self.py - 30, "+1 ΖΩΗ!", (120, 255, 120), 28)

    def die(self):
        self.lives -= 1
        self.shake = 12
        self.sfx.play("lose")
        self.burst(self.px + 11, self.py + 15, (220, 220, 240), 30, 6)
        if self.lives <= 0:
            self.state = "over"
            self.new_best = self.record(self.level_n + 1, "best_world")
        else:
            self.load(self.level_n)

    def update(self):
        go = self.pressed(K.K_SPACE, K.K_RETURN)
        if self.state == "menu":
            if go:
                self.lives, self.coins = 5, 0
                self.load(0)
                self.state = "play"
            return
        if self.state in ("over", "won"):
            if go:
                self.state = "menu"
            return
        if self.state == "clear":
            self.clear_t -= 1
            if self.clear_t <= 0:
                if self.level_n + 1 >= len(WORLDS):
                    self.state = "won"
                    self.record(len(WORLDS) + 1, "best_world")
                else:
                    self.load(self.level_n + 1)
                    self.state = "play"
            return
        self.timer += 1
        self.inv = max(0, self.inv - 1)
        for m in self.movers:
            m["t"] += 0.02
            nx = m["ox"] + (math.sin(m["t"]) * 0.5 + 0.5) * 6 * T
            m["dx"] = nx - m["x"]
            m["x"] = nx
        mv = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        if mv:
            self.facing = mv
        self.vx += mv * 1.0
        self.vx *= 0.82
        if self.on_mover:
            self.px += self.on_mover["dx"]
        jump_held = self.held(K.K_SPACE, K.K_UP, K.K_w)
        if self.pressed(K.K_SPACE, K.K_UP, K.K_w):
            self.buffer = 8
        self.buffer -= 1
        self.vy = min(12, self.vy + 0.55)
        if not jump_held and self.vy < -3:
            self.vy += 0.9
        ground = self.move_player()
        self.coyote = 7 if ground else self.coyote - 1
        if self.buffer > 0 and self.coyote > 0:
            self.vy = -11.8
            self.buffer = 0
            self.coyote = 0
            self.sfx.play("jump")
        self.px = max(0, self.px)
        if self.py > ROWS * T + 40:
            self.die()
            return
        me = pygame.Rect(self.px, self.py, 22, 30)
        # κέρματα και αγκάθια
        for cx in range(int(self.px // T), int((self.px + 22) // T) + 1):
            for cy in range(int(self.py // T), int((self.py + 30) // T) + 1):
                if (cx, cy) in self.coin_set:
                    self.coin_set.discard((cx, cy))
                    self.get_coin(cx * T + 16, cy * T + 16)
                if self.tiles.get((cx, cy)) == "^" and me.colliderect((cx * T + 4, cy * T + 12, T - 8, T - 12)):
                    self.die()
                    return
        # εχθροί
        for e in self.enemies:
            if e["dead"]:
                e["dead"] += 1
                continue
            if e["k"] == "walk":
                e["vy"] = e.get("vy", 0) + 0.5
                e["y"] += e["vy"]
                if self.solid(e["x"] + 12, e["y"] + 24):
                    e["y"] = (e["y"] + 24) // T * T - 24
                    e["vy"] = 0
                ahead = e["x"] + (26 if e["vx"] > 0 else -2)
                if self.solid(ahead, e["y"] + 12) or (e["vy"] == 0 and not self.solid(ahead, e["y"] + 30)):
                    e["vx"] *= -1
                e["x"] += e["vx"]
                r = pygame.Rect(e["x"], e["y"], 24, 24)
            else:
                e["t"] += 0.03
                e["x"] = e["ox"] + math.sin(e["t"]) * 90
                e["y"] = e["oy"] + math.sin(e["t"] * 2.3) * 30
                r = pygame.Rect(e["x"], e["y"], 26, 18)
            if me.colliderect(r):
                if self.vy > 1 and me.bottom < r.centery + 4:
                    e["dead"] = 1
                    self.vy = -9 if not jump_held else -12
                    self.get_coin(r.centerx, r.y, 2)
                    self.float_text(r.centerx, r.y - 10, "ΠΑΤΗΜΑ!", (255, 230, 90))
                    self.burst(r.centerx, r.centery, (200, 120, 80), 14, 4)
                    self.sfx.play("hit")
                elif not self.inv:
                    self.die()
                    return
            if e["y"] > ROWS * T + 60:
                e["dead"] = 99
        self.enemies = [e for e in self.enemies if e["dead"] < 30]
        if me.colliderect((self.flag[0], self.flag[1] - 4 * T, 20, 5 * T)):
            self.state = "clear"
            self.clear_t = 120
            self.sfx.play("level")
            self.flash = 8
            for i in range(5):
                self.burst(self.flag[0], self.flag[1] - i * 30, hsv(i * 60), 15, 6)
        self.cam += (clamp(self.px - W * 0.4, 0, self.w * T - W) - self.cam) * 0.12

    def draw(self):
        c = self.canvas
        name, sky, top, dirt = WORLDS[self.level_n]
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix(sky, (255, 255, 255), i / H * 0.4), (0, i, W, 10))
        cam = int(self.cam)
        for i in range(8):
            x = (i * 260 - cam * 0.3) % (8 * 260) - 260
            pygame.draw.circle(c, mix(sky, top, 0.35), (x + 130, H - 60), 160)
        for i in range(6):
            x = (i * 340 - cam * 0.15) % (6 * 340) - 200
            for dx, r in ((0, 24), (28, 32), (60, 22)):
                pygame.draw.circle(c, mix(sky, (255, 255, 255), 0.6), (x + dx, 80 + (i % 3) * 30), r)
        x0, x1 = cam // T, (cam + W) // T + 1
        for (tx, ty), ch in self.tiles.items():
            if not (x0 - 1 <= tx <= x1):
                continue
            x, y = tx * T - cam, ty * T - 0
            if ch == "#":
                above = self.tiles.get((tx, ty - 1)) == "#"
                pygame.draw.rect(c, dirt, (x, y, T, T))
                pygame.draw.rect(c, mix(dirt, (0, 0, 0), 0.2), (x, y, T, T), 1)
                if not above:
                    pygame.draw.rect(c, top, (x, y, T, 9))
            elif ch == "=":
                pygame.draw.rect(c, (160, 110, 60), (x, y, T, 10), border_radius=3)
                pygame.draw.line(c, (110, 70, 40), (x + 4, y + 10), (x + 4, y + 18), 3)
            elif ch == "?":
                pygame.draw.rect(c, (250, 190, 40), (x + 1, y + 1, T - 2, T - 2), border_radius=4)
                self.text("?", x + 16, y + 16, 22, (120, 60, 0), "center", False)
            elif ch == "#u":
                pygame.draw.rect(c, (140, 110, 80), (x + 1, y + 1, T - 2, T - 2), border_radius=4)
            elif ch == "^":
                for k in range(3):
                    pygame.draw.polygon(c, (220, 220, 230), [(x + k * 11, y + T), (x + k * 11 + 5, y + 12), (x + k * 11 + 11, y + T)])
        for cx, cy in self.coin_set:
            if x0 - 1 <= cx <= x1:
                w = abs(math.sin(self.frame / 8 + cx)) * 14 + 3
                pygame.draw.ellipse(c, (255, 210, 50), (cx * T + 16 - w / 2 - cam, cy * T + 6, w, 20))
        for m in self.movers:
            pygame.draw.rect(c, (120, 120, 140), (m["x"] - cam, m["y"], 3 * T, 12), border_radius=4)
            pygame.draw.rect(c, (180, 180, 200), (m["x"] - cam, m["y"], 3 * T, 4), border_radius=2)
        fx, fy = self.flag
        pygame.draw.rect(c, (230, 230, 230), (fx - cam + 8, fy - 4 * T, 5, 5 * T))
        wave = math.sin(self.frame / 8) * 4
        pygame.draw.polygon(c, (255, 60, 80), [(fx - cam + 13, fy - 4 * T), (fx - cam + 55, fy - 4 * T + 12 + wave), (fx - cam + 13, fy - 4 * T + 26)])
        for e in self.enemies:
            x, y = e["x"] - cam, e["y"]
            sq = 0.4 if e["dead"] else 1
            if e["k"] == "walk":
                pygame.draw.ellipse(c, (150, 80, 50), (x, y + 24 * (1 - sq), 24, 24 * sq))
                if not e["dead"]:
                    pygame.draw.circle(c, (255, 255, 255), (x + 8, y + 9), 4)
                    pygame.draw.circle(c, (255, 255, 255), (x + 16, y + 9), 4)
                    pygame.draw.circle(c, (0, 0, 0), (x + 8 + (e["vx"] > 0) * 2, y + 9), 2)
                    pygame.draw.circle(c, (0, 0, 0), (x + 16 + (e["vx"] > 0) * 2, y + 9), 2)
                    step = (self.frame // 6) % 2 * 3
                    pygame.draw.rect(c, (60, 30, 20), (x + 2 + step, y + 20, 8, 5))
                    pygame.draw.rect(c, (60, 30, 20), (x + 14 - step, y + 20, 8, 5))
            else:
                flap = math.sin(self.frame / 3) * 8
                pygame.draw.polygon(c, (90, 60, 130), [(x + 13, y + 9), (x - 8, y + flap), (x + 4, y + 14)])
                pygame.draw.polygon(c, (90, 60, 130), [(x + 13, y + 9), (x + 34, y + flap), (x + 22, y + 14)])
                pygame.draw.circle(c, (120, 80, 160), (x + 13, y + 9), 9)
                pygame.draw.circle(c, (255, 80, 80), (x + 10, y + 7), 2)
                pygame.draw.circle(c, (255, 80, 80), (x + 16, y + 7), 2)
        if self.state not in ("menu",) and not (self.inv and self.frame % 6 < 3):
            self.draw_knight(self.px - cam, self.py)
        self.draw_fx(cam, 0)
        if name in ("Σκοτεινή Σπηλιά", "Στοιχειωμένο Δάσος"):
            dark = pygame.Surface((W, H), pygame.SRCALPHA)
            dark.fill((0, 0, 10, 140))
            pygame.draw.circle(dark, (0, 0, 0, 0), (int(self.px - cam + 11), int(self.py + 15)), 220)
            c.blit(dark, (0, 0))
        self.text(f"Κόσμος {self.level_n + 1}: {name}", 16, 12, 22)
        self.text(f"● {self.coins}", 16, 42, 22, (255, 215, 60))
        self.text("♥" * self.lives, W - 16, 10, 28, (255, 90, 110), "right")
        progress = clamp(self.px / max(1, self.flag[0]), 0, 1)
        pygame.draw.rect(c, (0, 0, 0), (W // 2 - 150, 20, 300, 8), border_radius=4)
        pygame.draw.rect(c, (255, 220, 80), (W // 2 - 150, 20, 300 * progress, 8), border_radius=4)
        if self.state == "clear":
            self.text("ΠΙΣΤΑ ΟΛΟΚΛΗΡΩΘΗΚΕ!", W // 2, H // 2 - 40, 48, (255, 230, 90), "center")
        elif self.state == "menu":
            self.menu_overlay("Ο ΜΙΚΡΟΣ ΙΠΠΟΤΗΣ", ["8 κόσμοι γεμάτοι εμπόδια", "←/→ κίνηση · SPACE άλμα (κράτα για ψηλότερο)",
                                                  "Πάτα τους εχθρούς από πάνω · 100 κέρματα = +1 ζωή",
                                                  f"Καλύτερο: κόσμος {max(1, self.best('best_world'))}", "SPACE για αρχή"], (255, 200, 90))
        elif self.state == "over":
            self.menu_overlay("ΤΕΛΟΣ ΖΩΩΝ", [f"Έφτασες στον κόσμο {self.level_n + 1}", "SPACE μενού"], (255, 100, 100))
        elif self.state == "won":
            self.menu_overlay("ΕΣΩΣΕΣ ΤΟ ΒΑΣΙΛΕΙΟ!", ["Τερμάτισες και τους 8 κόσμους!", "SPACE μενού"])

    def draw_knight(self, x, y):
        c = self.canvas
        f = self.facing
        run = math.sin(self.frame / 3) * 4 if abs(self.vx) > 0.5 and self.vy == 0 else 0
        pygame.draw.rect(c, (60, 60, 80), (x + 4 + run, y + 22, 6, 8))
        pygame.draw.rect(c, (60, 60, 80), (x + 12 - run, y + 22, 6, 8))
        pygame.draw.rect(c, (190, 195, 210), (x + 2, y + 10, 18, 14), border_radius=4)
        pygame.draw.rect(c, (60, 120, 230), (x + 2, y + 16, 18, 4))
        pygame.draw.rect(c, (210, 215, 230), (x + 2, y, 18, 13), border_radius=6)
        pygame.draw.rect(c, (30, 30, 40), (x + (10 if f > 0 else 4), y + 5, 8, 3))
        pygame.draw.polygon(c, (230, 50, 60), [(x + 11, y), (x + 11 - f * 12, y - 6), (x + 11 - f * 4, y + 2)])
        sx = x + (22 if f > 0 else -6)
        pygame.draw.line(c, (230, 230, 240), (sx, y + 18), (sx + f * 4, y + 4), 3)


if __name__ == "__main__":
    Knight().run()
