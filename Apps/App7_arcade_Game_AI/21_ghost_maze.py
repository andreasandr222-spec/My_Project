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

"""ΛΑΒΥΡΙΝΘΟΣ ΦΑΝΤΑΣΜΑΤΩΝ — φάε όλες τις τελίτσες, απόφυγε τα φαντάσματα!
Βελάκια/WASD κίνηση · Η μεγάλη τελεία κάνει τα φαντάσματα μπλε: τότε τα τρως εσύ!
"""

K = pygame
MAZE = [
    "###################",
    "#o.......#.......o#",
    "#.##.###.#.###.##.#",
    "#.................#",
    "#.##.#.#####.#.##.#",
    "#....#...#...#....#",
    "####.### # ###.####",
    "   #.#   G   #.#   ",
    "####.# ##-## #.####",
    "    .  #GGG#  .    ",
    "####.# ##### #.####",
    "   #.#       #.#   ",
    "####.# ##### #.####",
    "#........#........#",
    "#.##.###.#.###.##.#",
    "#o.#.....P.....#.o#",
    "##.#.#.#####.#.#.##",
    "#....#...#...#....#",
    "#.######.#.######.#",
    "#.................#",
    "###################",
]
CS = 25
OX = (W - len(MAZE[0]) * CS) // 2
OY = (H - len(MAZE) * CS) // 2 + 4
GHOST_COLS = [(255, 60, 60), (255, 150, 220), (80, 230, 255), (255, 170, 60)]
DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]


class Maze(App):
    title = "Λαβύρινθος Φαντασμάτων"
    key = "maze"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN]

    def setup(self):
        self.level = 1
        self.score = 0
        self.lives = 3
        self.load()

    def load(self):
        self.walls = set()
        self.dots = set()
        self.power = set()
        ghosts = []
        for y, row in enumerate(MAZE):
            for x, ch in enumerate(row):
                if ch == "#":
                    self.walls.add((x, y))
                elif ch == ".":
                    self.dots.add((x, y))
                elif ch == "o":
                    self.power.add((x, y))
                elif ch == "P":
                    self.start = (x, y)
                elif ch == "G":
                    ghosts.append((x, y))
                elif ch == "-":
                    self.door = (x, y)
        self.ghost_home = ghosts
        self.reset_actors()

    def reset_actors(self):
        self.px, self.py = float(self.start[0]), float(self.start[1])
        self.d = (0, 0)
        self.want = (0, 0)
        self.ghosts = [dict(x=float(gx), y=float(gy), d=(0, -1), col=GHOST_COLS[i], out=i * 120, eaten=False)
                       for i, (gx, gy) in enumerate(self.ghost_home)]
        self.fright = 0
        self.ready = 90
        self.chain = 0

    def free(self, x, y, ghost=False):
        x %= len(MAZE[0])
        if (x, y) in self.walls:
            return False
        if (x, y) == self.door and not ghost:
            return False
        return 0 <= y < len(MAZE)

    def at_cell(self, x, y, tol=0.01):
        return abs(x - round(x)) < tol and abs(y - round(y)) < tol

    def step_actor(self, a, speed):
        a["x"] += a["d"][0] * speed
        a["y"] += a["d"][1] * speed
        w = len(MAZE[0])
        if a["x"] < -0.5:
            a["x"] += w
        elif a["x"] > w - 0.5:
            a["x"] -= w

    def update(self):
        if self.state in ("menu", "over", "won"):
            if self.pressed(K.K_SPACE, K.K_RETURN):
                if self.state == "menu":
                    self.level, self.score, self.lives = 1, 0, 3
                    self.load()
                self.state = "play" if self.state == "menu" else "menu"
            return
        for keys, d in (((K.K_LEFT, K.K_a), (-1, 0)), ((K.K_RIGHT, K.K_d), (1, 0)), ((K.K_UP, K.K_w), (0, -1)), ((K.K_DOWN, K.K_s), (0, 1))):
            if self.held(*keys):
                self.want = d
        if self.ready:
            self.ready -= 1
            return
        speed = 0.125
        p = dict(x=self.px, y=self.py, d=self.d)
        if self.want == (-self.d[0], -self.d[1]):
            self.d = self.want
        if self.at_cell(self.px, self.py):
            self.px, self.py = round(self.px), round(self.py)
            cx, cy = int(self.px) % len(MAZE[0]), int(self.py)
            if (cx, cy) in self.dots:
                self.dots.discard((cx, cy))
                self.score += 10
                if self.frame % 2:
                    self.sfx.play("click")
            if (cx, cy) in self.power:
                self.power.discard((cx, cy))
                self.score += 50
                self.fright = max(180, 480 - self.level * 50)
                self.chain = 0
                self.sfx.play("power")
                for g in self.ghosts:
                    g["d"] = (-g["d"][0], -g["d"][1])
            if self.free(cx + self.want[0], cy + self.want[1]):
                self.d = self.want
            if not self.free(cx + self.d[0], cy + self.d[1]):
                self.d = (0, 0)
        p["d"] = self.d
        self.step_actor(p, speed)
        self.px, self.py = p["x"], p["y"]
        if not self.dots and not self.power:
            self.level += 1
            self.sfx.play("level")
            self.flash = 10
            self.load()
            return
        self.fright = max(0, self.fright - 1)
        for i, g in enumerate(self.ghosts):
            if g["out"] > 0:
                g["out"] -= 1
                continue
            gs = 0.06 if (self.fright and not g["eaten"]) else 0.25 if g["eaten"] else min(0.125, 0.09 + self.level * 0.008)
            if self.at_cell(g["x"], g["y"], gs / 2 + 1e-6):
                g["x"], g["y"] = round(g["x"]), round(g["y"])
                gx, gy = int(g["x"]) % len(MAZE[0]), int(g["y"])
                if g["eaten"] and (gx, gy) == self.ghost_home[1]:
                    g["eaten"] = False
                if g["eaten"]:
                    tx, ty = self.ghost_home[1]
                elif self.fright:
                    tx, ty = random.randrange(19), random.randrange(21)
                elif i == 0 or i == 3 and math.hypot(gx - self.px, gy - self.py) > 8:
                    tx, ty = self.px, self.py
                elif i == 1:
                    tx, ty = self.px + self.d[0] * 4, self.py + self.d[1] * 4
                elif i == 2:
                    tx, ty = self.px * 2 - self.ghosts[0]["x"], self.py * 2 - self.ghosts[0]["y"]
                else:
                    tx, ty = 0, 20
                options = [d for d in DIRS if d != (-g["d"][0], -g["d"][1]) and self.free(gx + d[0], gy + d[1], True)]
                if not options:
                    options = [(-g["d"][0], -g["d"][1])]
                g["d"] = min(options, key=lambda d: (gx + d[0] - tx) ** 2 + (gy + d[1] - ty) ** 2)
            self.step_actor(g, gs)
            if abs(g["x"] - self.px) < 0.6 and abs(g["y"] - self.py) < 0.6 and not g["eaten"]:
                if self.fright:
                    g["eaten"] = True
                    self.chain += 1
                    pts = 200 * 2 ** (self.chain - 1)
                    self.score += pts
                    sx, sy = OX + g["x"] * CS + CS / 2, OY + g["y"] * CS + CS / 2
                    self.float_text(sx, sy, str(pts), (120, 220, 255))
                    self.sfx.play("coin")
                else:
                    self.lives -= 1
                    self.sfx.play("lose")
                    self.shake = 10
                    if self.lives <= 0:
                        self.state = "over"
                        self.new_best = self.record(self.score)
                    else:
                        self.reset_actors()
                    return

    def draw(self):
        c = self.canvas
        c.fill((5, 5, 20))
        wall_col = hsv(220 + self.level * 40, 0.7, 0.9)
        for x, y in self.walls:
            pygame.draw.rect(c, mix(wall_col, (0, 0, 0), 0.6), (OX + x * CS, OY + y * CS, CS, CS))
            pygame.draw.rect(c, wall_col, (OX + x * CS + 2, OY + y * CS + 2, CS - 4, CS - 4), 2, border_radius=5)
        dx, dy = self.door
        pygame.draw.rect(c, (255, 180, 220), (OX + dx * CS, OY + dy * CS + CS // 2 - 2, CS, 4))
        for x, y in self.dots:
            pygame.draw.circle(c, (255, 220, 190), (OX + x * CS + CS // 2, OY + y * CS + CS // 2), 3)
        for x, y in self.power:
            r = 7 + math.sin(self.frame / 6) * 2
            pygame.draw.circle(c, (255, 220, 190), (OX + x * CS + CS // 2, OY + y * CS + CS // 2), r)
        for g in self.ghosts:
            gx, gy = OX + g["x"] * CS + CS / 2, OY + g["y"] * CS + CS / 2
            if g["eaten"]:
                col = None
            elif self.fright:
                col = (60, 60, 255) if self.fright > 120 or self.frame % 20 < 10 else (240, 240, 255)
            else:
                col = g["col"]
            if col:
                pygame.draw.circle(c, col, (gx, gy - 2), 11)
                pygame.draw.rect(c, col, (gx - 11, gy - 2, 22, 12))
                for k in range(3):
                    off = (self.frame // 6 + k) % 2 * 2
                    pygame.draw.polygon(c, (5, 5, 20), [(gx - 11 + k * 8, gy + 10), (gx - 7 + k * 8, gy + 5 + off), (gx - 3 + k * 8, gy + 10)])
            for ex in (-4, 4):
                pygame.draw.circle(c, (255, 255, 255), (gx + ex, gy - 4), 4)
                pygame.draw.circle(c, (20, 20, 120), (gx + ex + g["d"][0] * 2, gy - 4 + g["d"][1] * 2), 2)
        px, py = OX + self.px * CS + CS / 2, OY + self.py * CS + CS / 2
        mouth = abs(math.sin(self.frame / 4)) * 0.8 if self.d != (0, 0) else 0.3
        ang = {(1, 0): 0, (-1, 0): math.pi, (0, -1): math.pi / 2, (0, 1): -math.pi / 2}.get(self.d, 0)
        pts = [(px, py)]
        for k in range(21):
            a = ang + mouth / 2 + (math.tau - mouth) * k / 20
            pts.append((px + math.cos(a) * 11, py - math.sin(a) * 11))
        pygame.draw.polygon(c, (255, 230, 50), pts)
        self.draw_fx()
        self.text(f"Πόντοι {self.score}", 16, 12, 24)
        self.text(f"Πίστα {self.level}", 16, 44, 20, (200, 200, 230))
        self.text(f"Ρεκόρ {self.best()}", W - 16, 12, 22, (255, 220, 120), "right")
        self.text("♥" * self.lives, W - 16, 44, 26, (255, 230, 50), "right")
        if self.ready and self.state == "play":
            self.text("ΕΤΟΙΜΟΣ!", W // 2, OY + 11 * CS + 12, 28, (255, 230, 50), "center")
        if self.state == "menu":
            self.menu_overlay("ΛΑΒΥΡΙΝΘΟΣ ΦΑΝΤΑΣΜΑΤΩΝ", ["Βελάκια: κίνηση", "Φάε όλες τις τελίτσες",
                                                         "Η μεγάλη τελεία κάνει τα φαντάσματα μπλε: φάε τα!",
                                                         f"Ρεκόρ: {self.best()}", "SPACE για αρχή"], (255, 230, 50))
        elif self.state == "over":
            self.menu_overlay("ΣΕ ΕΠΙΑΣΑΝ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                             f"Έφτασες στην πίστα {self.level}", "SPACE μενού"], (255, 100, 100))


if __name__ == "__main__":
    Maze().run()
