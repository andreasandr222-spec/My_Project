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

"""ΝΑΡΚΑΛΙΕΥΤΗΣ — άνοιξε όλα τα κουτάκια χωρίς να πατήσεις νάρκη.
Βελάκια μετακίνηση · Space άνοιγμα · F σημαία · 1/2/3 δυσκολία στο μενού
Ο αριθμός λέει πόσες νάρκες υπάρχουν γύρω του.
"""

K = pygame
LEVELS = {1: (10, 8, 10, "Εύκολο"), 2: (16, 12, 30, "Μέτριο"), 3: (24, 14, 60, "Δύσκολο")}
NUM_COLS = [None, (60, 120, 255), (40, 160, 60), (230, 60, 60), (120, 50, 180), (160, 60, 40), (40, 160, 160), (40, 40, 40), (120, 120, 120)]


class Mines(App):
    title = "Ναρκαλιευτής"
    key = "mines"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_SPACE, K.K_f]

    def setup(self):
        self.lvl = 1
        self.new()

    def new(self):
        self.gw, self.gh, self.n, _ = LEVELS[self.lvl]
        self.cs = min(36, (W - 40) // self.gw, (H - 100) // self.gh)
        self.ox = (W - self.gw * self.cs) // 2
        self.oy = 80 + (H - 90 - self.gh * self.cs) // 2
        self.mines = set()
        self.open = set()
        self.flags = set()
        self.cx, self.cy = self.gw // 2, self.gh // 2
        self.first = True
        self.time = 0
        self.boom = None

    def around(self, x, y):
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (dx or dy) and 0 <= x + dx < self.gw and 0 <= y + dy < self.gh:
                    yield x + dx, y + dy

    def count(self, x, y):
        return sum(1 for p in self.around(x, y) if p in self.mines)

    def place(self, sx, sy):
        safe = {(sx, sy)} | set(self.around(sx, sy))
        cells = [(x, y) for x in range(self.gw) for y in range(self.gh) if (x, y) not in safe]
        self.mines = set(random.sample(cells, self.n))

    def reveal(self, x, y):
        stack = [(x, y)]
        while stack:
            p = stack.pop()
            if p in self.open or p in self.flags:
                continue
            self.open.add(p)
            if self.count(*p) == 0:
                stack.extend(q for q in self.around(*p) if q not in self.open)

    def update(self):
        if self.state == "menu":
            for k in (1, 2, 3):
                if self.pressed(getattr(K, f"K_{k}")):
                    self.lvl = k
                    self.new()
                    self.state = "play"
            return
        if self.state in ("over", "won"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and self.frame - self.end_t > 30:
                self.state = "menu"
            return
        if not self.first:
            self.time += 1
        self.cx = (self.cx + self.pressed(K.K_RIGHT, K.K_d) - self.pressed(K.K_LEFT, K.K_a)) % self.gw
        self.cy = (self.cy + self.pressed(K.K_DOWN, K.K_s) - self.pressed(K.K_UP, K.K_w)) % self.gh
        p = (self.cx, self.cy)
        if self.pressed(K.K_f) and p not in self.open:
            self.flags ^= {p}
            self.sfx.play("click")
        if self.pressed(K.K_SPACE, K.K_RETURN) and p not in self.flags:
            if self.first:
                self.place(*p)
                self.first = False
            if p in self.open:                       # γρήγορο άνοιγμα γύρω από αριθμό
                if sum(1 for q in self.around(*p) if q in self.flags) == self.count(*p):
                    for q in self.around(*p):
                        if q not in self.flags:
                            if q in self.mines:
                                self.lose(q)
                                return
                            self.reveal(*q)
            elif p in self.mines:
                self.lose(p)
                return
            else:
                self.reveal(*p)
                self.sfx.play("coin" if self.count(*p) == 0 else "click")
            if len(self.open) == self.gw * self.gh - self.n:
                self.state = "won"
                self.end_t = self.frame
                self.sfx.play("level")
                key = f"time{self.lvl}"
                secs = self.time // 60
                self.new_best = not self.mine.get(key) or secs < self.mine[key]
                if self.new_best:
                    self.mine[key] = secs
                    self.save()

    def lose(self, p):
        self.boom = p
        self.state = "over"
        self.end_t = self.frame
        self.shake = 16
        self.flash = 8
        self.sfx.play("boom")
        x, y = self.cell(*p).center
        self.burst(x, y, (255, 140, 40), 40, 8)

    def cell(self, x, y):
        return pygame.Rect(self.ox + x * self.cs, self.oy + y * self.cs, self.cs, self.cs)

    def draw(self):
        c = self.canvas
        c.fill((35, 45, 60))
        show_all = self.state in ("over", "won")
        for x in range(self.gw):
            for y in range(self.gh):
                r = self.cell(x, y)
                p = (x, y)
                if p in self.open:
                    pygame.draw.rect(c, (215, 215, 225), r)
                    pygame.draw.rect(c, (180, 180, 195), r, 1)
                    n = self.count(x, y)
                    if n:
                        self.text(str(n), r.centerx, r.centery, int(self.cs * 0.6), NUM_COLS[n], "center", False)
                else:
                    pygame.draw.rect(c, (110, 150, 210) if (x + y) % 2 else (100, 140, 200), r)
                    pygame.draw.rect(c, (150, 190, 240), (r.x, r.y, r.w, 3))
                    if p in self.flags:
                        pygame.draw.line(c, (40, 40, 40), (r.centerx - 4, r.y + 6), (r.centerx - 4, r.bottom - 6), 2)
                        pygame.draw.polygon(c, (230, 50, 50), [(r.centerx - 4, r.y + 6), (r.centerx + 8, r.y + 11), (r.centerx - 4, r.y + 16)])
                if show_all and p in self.mines:
                    pygame.draw.rect(c, (255, 90, 90) if p == self.boom else (200, 200, 210), r)
                    pygame.draw.circle(c, (25, 25, 30), r.center, self.cs // 3)
        r = self.cell(self.cx, self.cy)
        pygame.draw.rect(c, (255, 230, 80), r.inflate(4, 4), 3)
        self.draw_fx()
        self.text(f"Νάρκες {self.n - len(self.flags)}", 20, 20, 26, (255, 140, 140))
        self.text(f"Χρόνος {self.time // 60}", W - 20, 20, 26, (255, 255, 255), "right")
        self.text(LEVELS[self.lvl][3], W // 2, 34, 22, (200, 210, 230), "center")
        if self.state == "menu":
            self.menu_overlay("ΝΑΡΚΑΛΙΕΥΤΗΣ", ["Βελάκια μετακίνηση · SPACE άνοιγμα · F σημαία",
                                              "Ο αριθμός = πόσες νάρκες έχει γύρω του",
                                              "1 = εύκολο   2 = μέτριο   3 = δύσκολο",
                                              "Ρεκόρ: " + " · ".join(f"{LEVELS[k][3]} {self.mine.get(f'time{k}', '-')}" for k in (1, 2, 3))],
                              (140, 200, 255))
        elif self.state == "over":
            self.menu_overlay("ΜΠΟΥΜ!", ["Πάτησες νάρκη!", "SPACE μενού"], (255, 100, 80))
        elif self.state == "won":
            self.menu_overlay("ΚΑΘΑΡΙΣΕΣ ΤΟ ΝΑΡΚΟΠΕΔΙΟ!", [f"Χρόνος: {self.time // 60} δευτερόλεπτα" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                                          "SPACE μενού"])


if __name__ == "__main__":
    Mines().run()
