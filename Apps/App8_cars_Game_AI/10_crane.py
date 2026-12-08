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

"""ΓΕΡΑΝΟΣ ΤΟΥ ΛΙΜΑΝΙΟΥ — φόρτωσε κάθε κοντέινερ στη θέση του πλοίου με το ίδιο χρώμα!
←/→ κίνηση γερανού · ↑/↓ σκοινί · Space πιάσιμο/άφημα
Προσοχή: το φορτίο ταλαντεύεται! Περίμενε να ηρεμήσει πριν το αφήσεις.
"""

K = pygame
CW, CH = 70, 34
FLOOR = H - 60
COL_X = [90, 180, 270, 360, 560, 650, 740, 830]      # 0-3 προβλήτα, 4-7 πλοίο
PALETTE = [(230, 70, 70), (70, 140, 240), (80, 200, 100), (245, 200, 60)]


class Crane(App):
    title = "Γερανός του Λιμανιού"
    key = "crane"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_SPACE]

    def setup(self):
        self.level = 1
        self.load()

    def load(self):
        ncol = min(4, 1 + self.level)
        per = 2 + self.level // 2
        boxes = [c for c in range(ncol) for _ in range(per)]
        random.shuffle(boxes)
        self.stacks = [[] for _ in COL_X]
        for i, b in enumerate(boxes):
            self.stacks[i % 4].append(b)
        self.targets = {4 + i: i for i in range(ncol)}
        self.ncol = ncol
        self.tx = 300.0
        self.tv = 0.0
        self.rope = 120.0
        self.ang = 0.0
        self.av = 0.0
        self.carry = None
        self.drop = None
        self.time = 0
        self.moves = 0

    def hook(self):
        return self.tx + math.sin(self.ang) * self.rope, 60 + math.cos(self.ang) * self.rope

    def col_at(self, x):
        best = min(range(len(COL_X)), key=lambda i: abs(COL_X[i] - x))
        return best if abs(COL_X[best] - x) < 26 else None

    def top_y(self, col):
        return FLOOR - len(self.stacks[col]) * CH

    def solved(self):
        for col, colr in self.targets.items():
            want = sum(1 for s in self.stacks for b in s if b == colr)
            if len(self.stacks[col]) != want or any(b != colr for b in self.stacks[col]):
                return False
        return self.carry is None and self.drop is None

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.level = max(1, self.mine.get("level", 1))
                self.load()
                self.state = "play"
            return
        if self.state == "won":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.level += 1
                self.load()
                self.state = "play"
            return
        self.time += 1
        acc = (self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)) * 0.25
        self.tv = clamp((self.tv + acc) * 0.9, -5, 5)
        self.tx = clamp(self.tx + self.tv, 60, W - 60)
        self.rope = clamp(self.rope + (self.held(K.K_DOWN, K.K_s) - self.held(K.K_UP, K.K_w)) * 3, 40, FLOOR - 80)
        # εκκρεμές
        self.av += -math.sin(self.ang) * 0.6 / max(40, self.rope) * 6 - acc * 0.004
        self.av *= 0.97
        self.ang += self.av
        hx, hy = self.hook()
        bottom = hy + (CH if self.carry is not None else 6)
        # μην περνάει μέσα από τις στοίβες
        col = self.col_at(hx)
        if col is not None and bottom > self.top_y(col):
            self.rope -= bottom - self.top_y(col)
            self.av *= 0.5
        if bottom > FLOOR:
            self.rope -= bottom - FLOOR
        if self.pressed(K.K_SPACE):
            if self.carry is None:
                col = self.col_at(hx)
                if col is not None and self.stacks[col] and abs(hy + 6 - self.top_y(col)) < 22:
                    self.carry = self.stacks[col].pop()
                    self.sfx.play("click")
                else:
                    self.sfx.play("hit")
                    self.float_text(hx, hy - 20, "Κατέβασε το γάντζο πάνω σε κοντέινερ", (255, 200, 200), 16)
            else:
                self.drop = dict(x=hx, y=hy, vy=0.0, c=self.carry)
                self.carry = None
                self.moves += 1
        if self.drop:
            d = self.drop
            d["vy"] += 0.5
            d["y"] += d["vy"]
            col = self.col_at(d["x"])
            land = self.top_y(col) - CH if col is not None else FLOOR + 20
            if d["y"] >= land:
                if col is None:
                    # έπεσε στο νερό: ξαναγυρίζει στην πρώτη ελεύθερη στοίβα της προβλήτας
                    back = min(range(4), key=lambda i: len(self.stacks[i]))
                    self.stacks[back].append(d["c"])
                    self.sfx.play("lose")
                    self.float_text(d["x"], FLOOR - 40, "ΠΛΙΤΣ! Γύρισε στην προβλήτα", (150, 200, 255), 20)
                    self.burst(d["x"], FLOOR, (150, 200, 255), 20, 4)
                else:
                    self.stacks[col].append(d["c"])
                    self.sfx.play("hit")
                    self.shake = 3
                    if col in self.targets and self.targets[col] == d["c"]:
                        self.float_text(COL_X[col], self.top_y(col) - 20, "Σωστά!", (120, 255, 140), 20)
                self.drop = None
                if self.solved():
                    self.state = "won"
                    self.sfx.play("level")
                    self.mine["level"] = max(self.mine.get("level", 1), self.level + 1)
                    self.save()

    def draw_box(self, x, y, colr):
        c = self.canvas
        col = PALETTE[colr]
        pygame.draw.rect(c, col, (x - CW / 2, y, CW, CH - 2), border_radius=3)
        for k in range(6):
            pygame.draw.line(c, mix(col, (0, 0, 0), 0.25), (x - CW / 2 + 8 + k * 11, y + 4), (x - CW / 2 + 8 + k * 11, y + CH - 6), 2)

    def draw(self):
        c = self.canvas
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((150, 200, 250), (255, 220, 190), i / H), (0, i, W, 10))
        pygame.draw.rect(c, (40, 110, 180), (420, FLOOR - 20, W - 420, H - FLOOR + 20))
        pygame.draw.rect(c, (150, 150, 150), (0, FLOOR, 420, H - FLOOR))
        pygame.draw.polygon(c, (200, 60, 50), [(500, FLOOR - 10), (W - 40, FLOOR - 10), (W - 80, FLOOR + 40), (530, FLOOR + 40)])
        pygame.draw.rect(c, (240, 240, 240), (500, FLOOR - 14, W - 540, 6))
        for col, colr in self.targets.items():
            pygame.draw.rect(c, PALETTE[colr], (COL_X[col] - CW / 2, FLOOR - 4, CW, 6))
            s = pygame.Surface((CW, 150), pygame.SRCALPHA)
            s.fill((*PALETTE[colr], 35))
            c.blit(s, (COL_X[col] - CW / 2, FLOOR - 150))
        for i, st in enumerate(self.stacks):
            for k, b in enumerate(st):
                self.draw_box(COL_X[i], FLOOR - (k + 1) * CH, b)
        # γερανός
        pygame.draw.rect(c, (250, 190, 40), (20, 40, W - 40, 16))
        for x in range(30, W - 30, 30):
            pygame.draw.line(c, (200, 150, 20), (x, 40), (x + 15, 56), 2)
        pygame.draw.rect(c, (250, 190, 40), (20, 40, 20, FLOOR - 40))
        pygame.draw.rect(c, (60, 60, 70), (self.tx - 20, 52, 40, 16), border_radius=3)
        hx, hy = self.hook()
        pygame.draw.line(c, (40, 40, 40), (self.tx, 64), (hx, hy), 2)
        pygame.draw.rect(c, (80, 80, 90), (hx - 12, hy - 4, 24, 8))
        if self.carry is not None:
            self.draw_box(hx, hy + 4, self.carry)
        if self.drop:
            self.draw_box(self.drop["x"], self.drop["y"], self.drop["c"])
        col = self.col_at(hx)
        if col is not None and self.state == "play":
            pygame.draw.line(c, (255, 255, 255), (COL_X[col], hy + 40), (COL_X[col], self.top_y(col)), 1)
        self.draw_fx()
        self.text(f"Επίπεδο {self.level}", 16, 70, 24, (30, 30, 50), shadow=False)
        self.text(f"Κινήσεις {self.moves}   Χρόνος {self.time // 60}", W - 30, 70, 22, (30, 30, 50), "right", False)
        self.text("ΠΡΟΒΛΗΤΑ", 225, FLOOR + 20, 18, (60, 60, 60), "center", False)
        self.text("ΠΛΟΙΟ", 700, FLOOR + 22, 18, (255, 255, 255), "center", False)
        if self.state == "won":
            self.panel((W // 2 - 220, 150, 440, 110), (0, 0, 0), 200, (120, 255, 140))
            self.text("ΤΟ ΠΛΟΙΟ ΦΟΡΤΩΘΗΚΕ!", W // 2, 185, 30, (120, 255, 140), "center")
            self.text("SPACE επόμενο επίπεδο", W // 2, 228, 20, (255, 255, 255), "center")
        if self.state == "menu":
            self.menu_overlay("ΓΕΡΑΝΟΣ ΤΟΥ ΛΙΜΑΝΙΟΥ", ["←/→ γερανός · ↑/↓ σκοινί · SPACE πιάσιμο/άφημα",
                                                     "Βάλε κάθε κοντέινερ στη θέση του πλοίου με το ίδιο χρώμα",
                                                     "Πιάνεις μόνο το πάνω κοντέινερ κάθε στοίβας", "Το φορτίο ταλαντεύεται: περίμενε να ηρεμήσει!",
                                                     f"Επίπεδο: {self.mine.get('level', 1)} · SPACE"], (255, 200, 60))


if __name__ == "__main__":
    Crane().run()
