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

"""ΦΙΔΑΚΙ ΑΡΕΝΑ — το κλασικό φιδάκι με χρυσά μήλα, τοίχους, πύλες και 1 ή 2 παίκτες!
Παίκτης 1: βελάκια · Παίκτης 2: WASD · 1 μονό παιχνίδι · 2 μονομαχία
"""

K = pygame
CELL = 24
GW, GH = W // CELL, (H - 40) // CELL
ARENAS = [
    ("Ανοιχτό Λιβάδι", []),
    ("Τα Τέσσερα Κουτιά", [(x, y) for x in (8, 31) for y in range(5, 17)]),
    ("Ο Σταυρός", [(20, y) for y in range(3, 19) if not 9 < y < 13] + [(x, 11) for x in range(6, 34) if not 17 < x < 23]),
    ("Λαβύρινθος", [(x, y) for y in (5, 16) for x in range(4, 36) if x % 9]),
]
FRUITS = {"apple": ((230, 40, 50), 1, 0.75), "gold": ((255, 210, 40), 5, 0.15), "blue": ((60, 160, 255), 2, 0.1)}


class Snake(App):
    title = "Φιδάκι Αρένα"
    key = "snake"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_a, K.K_d]

    def setup(self):
        self.players = 1
        self.arena = 0
        self.start()

    def start(self):
        self.walls = set(ARENAS[self.arena][1])
        self.snakes = [self.new_snake((10, GH // 2), (1, 0), (80, 220, 100), [K.K_UP, K.K_DOWN, K.K_LEFT, K.K_RIGHT])]
        if self.players == 2:
            self.snakes[0]["keys"] = [K.K_w, K.K_s, K.K_a, K.K_d]
            self.snakes.append(self.new_snake((GW - 11, GH // 2), (-1, 0), (80, 150, 255), [K.K_UP, K.K_DOWN, K.K_LEFT, K.K_RIGHT]))
            self.snakes[0]["name"], self.snakes[1]["name"] = "Πράσινος (WASD)", "Μπλε (βελάκια)"
        self.fruits = []
        self.portals = []
        self.tick = 0
        self.rate = 8
        for _ in range(3):
            self.add_fruit()
        self.winner = None

    def new_snake(self, pos, d, col, keys):
        x, y = pos
        return dict(body=[(x - d[0] * i, y - d[1] * i) for i in range(4)], d=d, q=[], col=col, keys=keys, grow=0, score=0,
                    alive=True, name="Εσύ")

    def free_cell(self):
        occupied = set(self.walls) | {f[0] for f in self.fruits} | set(self.portals)
        for s in self.snakes:
            occupied |= set(s["body"])
        for _ in range(500):
            p = (random.randrange(1, GW - 1), random.randrange(1, GH - 1))
            if p not in occupied:
                return p
        return (1, 1)

    def add_fruit(self):
        r = random.random()
        kind = "gold" if r < 0.12 else "blue" if r < 0.22 else "apple"
        self.fruits.append([self.free_cell(), kind, 600 if kind != "apple" else -1])

    def update(self):
        if self.state == "menu":
            for i in range(len(ARENAS)):
                if self.pressed(K.K_3 + i):
                    self.arena = i
                    self.sfx.play("click")
            if self.pressed(K.K_1, K.K_2):
                self.players = 1 if self.pressed(K.K_1) else 2
                self.start()
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.start()
                self.state = "play"
            return
        for s in self.snakes:
            up, down, left, right = s["keys"]
            for key, d in ((up, (0, -1)), (down, (0, 1)), (left, (-1, 0)), (right, (1, 0))):
                if self.pressed(key):
                    last = s["q"][-1] if s["q"] else s["d"]
                    if (d[0] != -last[0] or d[1] != -last[1]) and d != last and len(s["q"]) < 3:
                        s["q"].append(d)
            if self.players == 1 and s is self.snakes[0]:
                for key, d in ((K.K_w, (0, -1)), (K.K_s, (0, 1)), (K.K_a, (-1, 0)), (K.K_d, (1, 0))):
                    if self.pressed(key):
                        last = s["q"][-1] if s["q"] else s["d"]
                        if (d[0] != -last[0] or d[1] != -last[1]) and d != last and len(s["q"]) < 3:
                            s["q"].append(d)
        self.tick += 1
        if self.tick < self.rate:
            return
        self.tick = 0
        # πύλες
        if len(self.portals) == 0 and random.random() < 0.01:
            self.portals = [self.free_cell(), self.free_cell()]
            self.portal_t = 500
        if self.portals:
            self.portal_t -= self.rate
            if self.portal_t <= 0:
                self.portals = []
        heads = []
        for s in self.snakes:
            if not s["alive"]:
                continue
            if s["q"]:
                s["d"] = s["q"].pop(0)
            hx, hy = s["body"][0]
            nh = ((hx + s["d"][0]) % GW, (hy + s["d"][1]) % GH)
            if self.portals and nh in self.portals:
                other = self.portals[1 - self.portals.index(nh)]
                nh = ((other[0] + s["d"][0]) % GW, (other[1] + s["d"][1]) % GH)
                self.sfx.play("power")
            heads.append((s, nh))
        for s, nh in heads:
            blocked = nh in self.walls
            for o in self.snakes:
                body = o["body"][:-1] if o["grow"] == 0 else o["body"]
                if nh in body:
                    blocked = True
            if sum(1 for _, h in heads if h == nh) > 1:
                blocked = True
            if blocked:
                s["alive"] = False
                self.burst(nh[0] * CELL + 12, nh[1] * CELL + 52, s["col"], 30, 6)
                self.shake = 12
                self.sfx.play("lose")
                continue
            s["body"].insert(0, nh)
            if s["grow"]:
                s["grow"] -= 1
            else:
                s["body"].pop()
            for f in self.fruits:
                if f[0] == nh:
                    col, val, _ = FRUITS[f[1]]
                    s["grow"] += val
                    s["score"] += val * 10
                    self.fruits.remove(f)
                    self.add_fruit()
                    self.burst(nh[0] * CELL + 12, nh[1] * CELL + 52, col, 12, 3)
                    self.float_text(nh[0] * CELL + 12, nh[1] * CELL + 30, f"+{val * 10}", col)
                    self.sfx.play("coin" if f[1] == "apple" else "power")
                    if f[1] == "blue":
                        self.rate = min(12, self.rate + 2)       # επιβράδυνση
                    break
        for f in self.fruits[:]:
            if f[2] > 0:
                f[2] -= self.rate
                if f[2] <= 0:
                    self.fruits.remove(f)
                    self.add_fruit()
        longest = max(len(s["body"]) for s in self.snakes)
        target = max(3, 8 - longest // 10)
        if self.rate > target:
            self.rate -= 0.02 if self.rate - target > 0.01 else 0
        alive = [s for s in self.snakes if s["alive"]]
        if (self.players == 1 and not alive) or (self.players == 2 and len(alive) <= 1):
            self.state = "over"
            self.over_t = self.frame
            if self.players == 2:
                self.winner = alive[0]["name"] if alive else "Ισοπαλία"
                if alive:
                    self.mine["duels_" + ("g" if alive[0] is self.snakes[0] else "b")] = self.mine.get("duels_" + ("g" if alive[0] is self.snakes[0] else "b"), 0) + 1
                    self.save()
            else:
                self.new_best = self.record(self.snakes[0]["score"], f"best{self.arena}")

    def draw(self):
        c = self.canvas
        c.fill((18, 24, 22))
        for y in range(GH):
            for x in range(GW):
                if (x + y) % 2:
                    pygame.draw.rect(c, (24, 32, 28), (x * CELL, 40 + y * CELL, CELL, CELL))
        for x, y in self.walls:
            pygame.draw.rect(c, (90, 80, 110), (x * CELL, 40 + y * CELL, CELL, CELL), border_radius=4)
            pygame.draw.rect(c, (130, 120, 160), (x * CELL + 3, 40 + y * CELL + 3, CELL - 6, 5), border_radius=2)
        for i, p in enumerate(self.portals):
            r = 10 + math.sin(self.frame / 6 + i * 3) * 3
            pygame.draw.circle(c, (200, 100, 255), (p[0] * CELL + 12, 52 + p[1] * CELL), r, 3)
            pygame.draw.circle(c, (255, 200, 255), (p[0] * CELL + 12, 52 + p[1] * CELL), r / 2)
        for (x, y), kind, t in self.fruits:
            col = FRUITS[kind][0]
            if 0 < t < 150 and self.frame % 10 < 5:
                continue
            bob = math.sin(self.frame / 10 + x) * 2
            pygame.draw.circle(c, col, (x * CELL + 12, 52 + y * CELL + bob), 9)
            pygame.draw.circle(c, (255, 255, 255), (x * CELL + 9, 49 + y * CELL + bob), 3)
            pygame.draw.line(c, (100, 60, 20), (x * CELL + 12, 43 + y * CELL + bob), (x * CELL + 14, 39 + y * CELL + bob), 2)
        for s in self.snakes:
            n = len(s["body"])
            for i, (x, y) in enumerate(reversed(s["body"])):
                t = i / max(1, n - 1)
                col = mix(mix(s["col"], (0, 0, 0), 0.45), s["col"], t) if s["alive"] else (80, 80, 80)
                pad = 2 if i == n - 1 else 3
                pygame.draw.rect(c, col, (x * CELL + pad, 40 + y * CELL + pad, CELL - pad * 2, CELL - pad * 2), border_radius=7)
            hx, hy = s["body"][0]
            dx, dy = s["d"]
            for side in (-1, 1):
                ex = hx * CELL + 12 + dx * 4 + dy * side * 5
                ey = 52 + hy * CELL + dy * 4 + dx * side * 5
                pygame.draw.circle(c, (255, 255, 255), (ex, ey), 4)
                pygame.draw.circle(c, (0, 0, 0), (ex + dx * 1.5, ey + dy * 1.5), 2)
        self.draw_fx()
        pygame.draw.rect(c, (10, 14, 12), (0, 0, W, 40))
        if self.players == 1:
            self.text(f"Πόντοι {self.snakes[0]['score']}", 14, 6, 24)
            self.text(f"Ρεκόρ {self.best(f'best{self.arena}')}", W - 14, 8, 22, (220, 220, 230), "right")
        else:
            self.text(f"{self.snakes[0]['name']}: {self.snakes[0]['score']}", 14, 8, 22, self.snakes[0]["col"])
            self.text(f"{self.snakes[1]['name']}: {self.snakes[1]['score']}", W - 14, 8, 22, self.snakes[1]["col"], "right")
        self.text(ARENAS[self.arena][0], W // 2, 20, 20, (180, 180, 200), "center")
        if self.state == "menu":
            self.menu_overlay("ΦΙΔΑΚΙ ΑΡΕΝΑ", ["1 = ένας παίκτης   ·   2 = μονομαχία 2 παικτών",
                                              f"Αρένα: {ARENAS[self.arena][0]}  (άλλαξε με 3, 4, 5, 6)",
                                              "Κόκκινο μήλο +1 · Χρυσό +5 · Μπλε επιβραδύνει",
                                              "Οι μωβ πύλες σε τηλεμεταφέρουν!"], (120, 255, 140))
        elif self.state == "over":
            if self.players == 2:
                self.menu_overlay("ΚΕΡΔΙΣΕ: " + self.winner if self.winner != "Ισοπαλία" else "ΙΣΟΠΑΛΙΑ!",
                                  [f"Νίκες Πράσινου {self.mine.get('duels_g', 0)} - Μπλε {self.mine.get('duels_b', 0)}",
                                   "SPACE ξανά · Esc μενού"], (255, 230, 90))
            else:
                self.menu_overlay("ΤΕΛΟΣ!", [f"Πόντοι: {self.snakes[0]['score']}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                            f"Μήκος: {len(self.snakes[0]['body'])}", "SPACE ξανά · Esc μενού"], (255, 100, 100))


if __name__ == "__main__":
    Snake().run()
