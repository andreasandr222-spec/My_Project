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

"""ΚΥΒΟΙ — πέφτουν τουβλάκια, γέμισε γραμμές!
←/→ κίνηση · ↑ ή X περιστροφή · Z αντίθετη περιστροφή · ↓ γρήγορη πτώση · Space άμεση πτώση · C κράτημα
"""

K = pygame
CW = 24
BW, BH = 10, 20
OX, OY = (W - BW * CW) // 2, (H - BH * CW) // 2
SHAPES = {
    "I": ([(0, 1), (1, 1), (2, 1), (3, 1)], (60, 220, 240)),
    "O": ([(1, 0), (2, 0), (1, 1), (2, 1)], (250, 220, 60)),
    "T": ([(1, 0), (0, 1), (1, 1), (2, 1)], (190, 90, 240)),
    "S": ([(1, 0), (2, 0), (0, 1), (1, 1)], (90, 220, 90)),
    "Z": ([(0, 0), (1, 0), (1, 1), (2, 1)], (240, 70, 80)),
    "J": ([(0, 0), (0, 1), (1, 1), (2, 1)], (70, 120, 250)),
    "L": ([(2, 0), (0, 1), (1, 1), (2, 1)], (250, 150, 50)),
}
POINTS = {1: 100, 2: 300, 3: 500, 4: 800}
NAMES = {1: "ΓΡΑΜΜΗ", 2: "ΔΙΠΛΗ!", 3: "ΤΡΙΠΛΗ!", 4: "ΤΕΤΡΑΠΛΗ!!!"}


def rotate(cells, kind, times):
    if kind == "O":
        return cells
    size = 4 if kind == "I" else 3
    out = cells
    for _ in range(times % 4):
        out = [(size - 1 - y, x) for x, y in out]
    return out


class Blocks(App):
    title = "Κύβοι"
    key = "blocks"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_SPACE, K.K_c]

    def setup(self):
        self.new_game()

    def new_game(self):
        self.grid = [[None] * BW for _ in range(BH)]
        self.bag = []
        self.queue = [self.next_kind() for _ in range(4)]
        self.hold = None
        self.can_hold = True
        self.score = 0
        self.lines = 0
        self.level = 1
        self.combo = -1
        self.clearing = []
        self.clear_t = 0
        self.das = 0
        self.spawn()

    def next_kind(self):
        if not self.bag:
            self.bag = list(SHAPES)
            random.shuffle(self.bag)
        return self.bag.pop()

    def spawn(self, kind=None):
        self.kind = kind or self.queue.pop(0)
        if kind is None:
            self.queue.append(self.next_kind())
        self.rot = 0
        self.x, self.y = 3, -1 if self.kind == "I" else 0
        self.fall = 0
        self.lock = 0
        if not self.fits(self.x, self.y, self.rot):
            self.state = "over"
            self.new_best = self.record(self.score)
            self.sfx.play("lose")

    def cells(self, x=None, y=None, rot=None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        rot = self.rot if rot is None else rot
        return [(x + cx, y + cy) for cx, cy in rotate(SHAPES[self.kind][0], self.kind, rot)]

    def fits(self, x, y, rot):
        for cx, cy in self.cells(x, y, rot):
            if cx < 0 or cx >= BW or cy >= BH:
                return False
            if cy >= 0 and self.grid[cy][cx]:
                return False
        return True

    def try_rotate(self, d):
        nr = (self.rot + d) % 4
        for kick in (0, -1, 1, -2, 2):
            for up in (0, -1):
                if self.fits(self.x + kick, self.y + up, nr):
                    self.x += kick
                    self.y += up
                    self.rot = nr
                    self.lock = 0
                    self.sfx.play("click")
                    return

    def ghost_y(self):
        y = self.y
        while self.fits(self.x, y + 1, self.rot):
            y += 1
        return y

    def place(self):
        col = SHAPES[self.kind][1]
        for cx, cy in self.cells():
            if cy < 0:
                self.state = "over"
                self.new_best = self.record(self.score)
                self.sfx.play("lose")
                return
            self.grid[cy][cx] = col
        full = [y for y in range(BH) if all(self.grid[y])]
        if full:
            self.clearing = full
            self.clear_t = 18
            n = len(full)
            self.combo += 1
            pts = POINTS[n] * self.level + 50 * self.combo * self.level
            self.score += pts
            self.lines += n
            self.float_text(W // 2, OY + full[0] * CW, NAMES[n] + (f" σερί x{self.combo}" if self.combo > 0 else ""),
                            (255, 230, 90), 30 if n < 4 else 40)
            self.sfx.play("level" if n == 4 else "coin")
            if n == 4:
                self.shake = 10
                self.flash = 6
            for y in full:
                for x in range(BW):
                    self.burst(OX + x * CW + 12, OY + y * CW + 12, self.grid[y][x], 3, 4, 25, 4)
            nl = self.lines // 10 + 1
            if nl > self.level:
                self.level = nl
                self.float_text(W // 2, H // 2, f"ΕΠΙΠΕΔΟ {nl}!", (120, 255, 200), 44)
        else:
            self.combo = -1
            self.sfx.play("hit")
        self.can_hold = True
        self.spawn()

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.new_game()
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.new_game()
                self.state = "play"
            return
        if self.clear_t:
            self.clear_t -= 1
            if self.clear_t == 0:
                for y in self.clearing:
                    del self.grid[y]
                    self.grid.insert(0, [None] * BW)
                self.clearing = []
            return
        # οριζόντια με επανάληψη
        dx = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        if self.pressed(K.K_LEFT, K.K_a, K.K_RIGHT, K.K_d):
            self.das = 0
            if self.fits(self.x + dx, self.y, self.rot):
                self.x += dx
                self.lock = 0
        elif dx:
            self.das += 1
            if self.das > 10 and self.das % 3 == 0 and self.fits(self.x + dx, self.y, self.rot):
                self.x += dx
                self.lock = 0
        if self.pressed(K.K_UP, K.K_x, K.K_w):
            self.try_rotate(1)
        if self.pressed(K.K_z):
            self.try_rotate(-1)
        if self.pressed(K.K_c, K.K_LSHIFT, K.K_RSHIFT) and self.can_hold:
            old = self.hold
            self.hold = self.kind
            self.can_hold = False
            self.spawn(old)
            self.sfx.play("click")
            return
        if self.pressed(K.K_SPACE):
            gy = self.ghost_y()
            self.score += (gy - self.y) * 2
            for cx, cy in self.cells(y=gy):
                self.burst(OX + cx * CW + 12, OY + cy * CW, (255, 255, 255), 2, 2, 12, 3)
            self.y = gy
            self.shake = 3
            self.place()
            return
        speed = max(2, 48 - (self.level - 1) * 4)
        if self.held(K.K_DOWN, K.K_s):
            speed = 2
        self.fall += 1
        if self.fall >= speed:
            self.fall = 0
            if self.fits(self.x, self.y + 1, self.rot):
                self.y += 1
                if self.held(K.K_DOWN, K.K_s):
                    self.score += 1
        if not self.fits(self.x, self.y + 1, self.rot):
            self.lock += 1
            if self.lock > 30:
                self.place()

    def block(self, x, y, col, alpha=255, size=CW):
        c = self.canvas
        if alpha < 255:
            pygame.draw.rect(c, col, (x + 2, y + 2, size - 4, size - 4), 2, border_radius=4)
            return
        pygame.draw.rect(c, col, (x + 1, y + 1, size - 2, size - 2), border_radius=4)
        pygame.draw.rect(c, mix(col, (255, 255, 255), 0.45), (x + 4, y + 3, size - 8, 4), border_radius=2)
        pygame.draw.rect(c, mix(col, (0, 0, 0), 0.35), (x + 1, y + size - 6, size - 2, 4), border_radius=2)

    def mini(self, kind, x, y):
        if not kind:
            return
        cells, col = SHAPES[kind]
        for cx, cy in cells:
            self.block(x + cx * 18, y + cy * 18, col, size=18)

    def draw(self):
        c = self.canvas
        hue = (self.level * 35) % 360
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix(hsv(hue, 0.6, 0.25), hsv(hue + 60, 0.7, 0.08), i / H), (0, i, W, 10))
        for i in range(12):
            x = (i * 97 + self.frame * (0.3 + i % 3 * 0.2)) % (W + 60) - 30
            y = (i * 53 + self.frame * 0.4) % (H + 60) - 30
            pygame.draw.rect(c, hsv(hue + i * 20, 0.4, 0.35), (x, y, 20, 20), 2, border_radius=4)
        pygame.draw.rect(c, (10, 10, 20), (OX - 6, OY - 6, BW * CW + 12, BH * CW + 12), border_radius=6)
        pygame.draw.rect(c, hsv(hue, 0.5, 0.9), (OX - 6, OY - 6, BW * CW + 12, BH * CW + 12), 3, border_radius=6)
        for y in range(BH):
            for x in range(BW):
                col = self.grid[y][x]
                if col:
                    if y in self.clearing and self.clear_t % 6 < 3:
                        col = (255, 255, 255)
                    self.block(OX + x * CW, OY + y * CW, col)
                else:
                    pygame.draw.rect(c, (22, 22, 34), (OX + x * CW, OY + y * CW, CW, CW), 1)
        if self.state in ("play", "pause") and not self.clear_t:
            col = SHAPES[self.kind][1]
            gy = self.ghost_y()
            for cx, cy in self.cells(y=gy):
                if cy >= 0:
                    self.block(OX + cx * CW, OY + cy * CW, col, 80)
            for cx, cy in self.cells():
                if cy >= 0:
                    self.block(OX + cx * CW, OY + cy * CW, col)
        # πλαϊνά
        lx = OX - 190
        self.text("ΚΡΑΤΗΜΑ (C)", lx, OY, 20, (200, 200, 220))
        self.panel((lx, OY + 30, 110, 70), (10, 10, 20), 200)
        self.mini(self.hold, lx + 18, OY + 42)
        self.text(f"Πόντοι", lx, OY + 140, 20, (200, 200, 220))
        self.text(f"{self.score}", lx, OY + 165, 30)
        self.text(f"Γραμμές {self.lines}", lx, OY + 220, 22)
        self.text(f"Επίπεδο {self.level}", lx, OY + 255, 22, (120, 255, 200))
        self.text(f"Ρεκόρ {self.best()}", lx, OY + 300, 20, (255, 215, 80))
        rx = OX + BW * CW + 40
        self.text("ΕΠΟΜΕΝΑ", rx, OY, 20, (200, 200, 220))
        for i, k in enumerate(self.queue[:3]):
            self.panel((rx, OY + 30 + i * 80, 110, 70), (10, 10, 20), 200)
            self.mini(k, rx + 18, OY + 42 + i * 80)
        self.draw_fx()
        if self.state == "menu":
            self.menu_overlay("ΚΥΒΟΙ", ["←/→ κίνηση · ↑ περιστροφή · ↓ γρήγορα", "SPACE άμεση πτώση · C κράτημα κομματιού",
                                       "Γέμισε 4 γραμμές μαζί για ΤΕΤΡΑΠΛΗ!", f"Ρεκόρ: {self.best()}", "SPACE για αρχή"], (120, 220, 255))
        elif self.state == "over":
            self.menu_overlay("ΓΕΜΙΣΕ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                         f"Γραμμές: {self.lines} · Επίπεδο {self.level}", "SPACE ξανά"], (255, 100, 100))


if __name__ == "__main__":
    Blocks().run()
