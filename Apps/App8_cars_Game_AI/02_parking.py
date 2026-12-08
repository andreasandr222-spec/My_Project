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

"""ΠΑΡΚΑΡΙΣΜΑ — βάλε το αυτοκίνητο ΜΕΣΑ στην πράσινη θέση χωρίς να ακουμπήσεις τίποτα. 10 πίστες.
↑ μπροστά · ↓ όπισθεν · ←/→ τιμόνι · R ξανά
Σταμάτα μέσα στη θέση για 1 δευτερόλεπτο. Αστέρια: λιγότερος χρόνος = περισσότερα αστέρια.
"""

K = pygame
CAR_L, CAR_W = 70, 34
# (αρχή x, y, γωνία) · θέση (x, y, w, h) · εμπόδια [(x, y, w, h)] · κώνοι [(x, y)] · χρόνος για 3 αστέρια (δλ)
LEVELS = [
    ((150, 270, 0), (700, 230, 110, 80), [], [], 6),
    ((150, 400, 0), (640, 120, 60, 110), [(560, 120, 70, 110), (710, 120, 70, 110)], [], 9),
    ((150, 270, 0), (760, 380, 110, 60), [(760, 300, 110, 60), (760, 460, 110, 60)], [(600, 200), (600, 340)], 10),
    ((480, 460, -90), (450, 60, 60, 110), [(370, 60, 70, 110), (520, 60, 70, 110), (300, 260, 360, 30)], [], 12),
    ((120, 120, 0), (520, 420, 120, 58), [(380, 420, 130, 58), (650, 420, 130, 58)], [(300, 300), (330, 300), (360, 300)], 12),
    ((820, 450, 180), (120, 100, 60, 110), [(40, 100, 70, 110), (190, 100, 70, 110), (350, 230, 30, 300)], [(600, 300), (600, 200)], 14),
    ((150, 450, -90), (780, 90, 60, 110), [(700, 90, 70, 110), (850, 90, 70, 110), (300, 120, 40, 250), (560, 280, 40, 250)], [], 16),
    ((480, 270, 90), (450, 420, 60, 110), [(370, 420, 70, 110), (520, 420, 70, 110)], [(380, 200), (580, 200), (480, 150)], 12),
    ((100, 460, 0), (800, 240, 120, 58), [(800, 170, 120, 58), (800, 310, 120, 58), (450, 60, 30, 330)],
     [(650, 120), (650, 400), (300, 300)], 16),
    ((480, 470, -90), (430, 230, 100, 60), [(300, 130, 360, 30), (300, 320, 120, 30), (540, 320, 120, 30), (300, 130, 30, 220),
                                            (630, 130, 30, 220)], [], 18),
]


class Parking(App):
    title = "Παρκάρισμα"
    key = "parking"
    test_keys = [K.K_UP, K.K_DOWN, K.K_LEFT, K.K_RIGHT]

    def setup(self):
        self.lvl = 0
        self.load()

    def load(self):
        sx, sy, sa, spot, obs, cones, par = (*LEVELS[self.lvl][0], *LEVELS[self.lvl][1:])
        self.x, self.y, self.ang = float(sx), float(sy), math.radians(sa)
        self.spot = pygame.Rect(spot)
        self.obs = [pygame.Rect(o) for o in obs]
        self.cones = [list(cn) + [False] for cn in cones]
        self.par = par
        self.speed = 0.0
        self.steer = 0.0
        self.time = 0
        self.inside = 0
        self.crashed = 0
        self.done = False

    def corners(self, x=None, y=None, ang=None):
        x = self.x if x is None else x
        y = self.y if y is None else y
        ang = self.ang if ang is None else ang
        fx, fy = math.cos(ang), math.sin(ang)
        pts = []
        for a in (-0.5, -0.25, 0, 0.25, 0.5):
            for b in (-0.5, 0.5):
                pts.append((x + fx * a * CAR_L - fy * b * CAR_W, y + fy * a * CAR_L + fx * b * CAR_W))
        for b in (-0.25, 0.25):
            for a in (-0.5, 0.5):
                pts.append((x + fx * a * CAR_L - fy * b * CAR_W, y + fy * a * CAR_L + fx * b * CAR_W))
        return pts

    def hits(self, pts):
        for px, py in pts:
            if px < 0 or px > W or py < 0 or py > H:
                return True
            for o in self.obs:
                if o.collidepoint(px, py):
                    return True
        return False

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.lvl = min(self.mine.get("unlocked", 0), len(LEVELS) - 1)
                self.load()
                self.state = "play"
            return
        if self.state == "won":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        if self.pressed(K.K_r):
            self.load()
        if self.done:
            if self.pressed(K.K_SPACE, K.K_RETURN):
                if self.lvl + 1 >= len(LEVELS):
                    self.state = "won"
                else:
                    self.lvl += 1
                    self.load()
            return
        if self.crashed:
            self.crashed -= 1
            if self.crashed == 0:
                self.load()
            return
        self.time += 1
        st = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        if st:
            self.steer = clamp(self.steer + st * 0.06, -0.6, 0.6)
        else:
            self.steer *= 0.85
        if self.held(K.K_UP, K.K_w):
            self.speed = min(3.2, self.speed + 0.08)
        elif self.held(K.K_DOWN, K.K_s):
            self.speed = max(-2.4, self.speed - 0.08)
        else:
            self.speed *= 0.9
            if abs(self.speed) < 0.03:
                self.speed = 0
        nang = self.ang + self.speed / (CAR_L * 0.8) * math.tan(self.steer)
        nx = self.x + math.cos(nang) * self.speed
        ny = self.y + math.sin(nang) * self.speed
        pts = self.corners(nx, ny, nang)
        if self.hits(pts):
            self.crashed = 70
            self.shake = 10
            self.sfx.play("boom")
            self.burst(nx, ny, (255, 160, 60), 24, 5)
            self.speed = 0
            return
        self.x, self.y, self.ang = nx, ny, nang
        for cn in self.cones:
            if not cn[2] and any(math.hypot(px - cn[0], py - cn[1]) < 11 for px, py in pts):
                cn[2] = True
                self.crashed = 70
                self.sfx.play("hit")
                self.burst(cn[0], cn[1], (255, 140, 40), 16, 4)
                return
        inside = all(self.spot.collidepoint(px, py) for px, py in self.corners())
        if inside and abs(self.speed) < 0.4:
            self.inside += 1
            if self.inside > 60:
                self.done = True
                secs = self.time / 60
                stars = 3 if secs <= self.par else 2 if secs <= self.par * 1.8 else 1
                self.stars = stars
                k = f"s{self.lvl}"
                self.mine[k] = max(self.mine.get(k, 0), stars)
                self.mine["unlocked"] = max(self.mine.get("unlocked", 0), self.lvl + 1)
                self.save()
                self.sfx.play("level")
                self.burst(self.spot.centerx, self.spot.centery, (120, 255, 140), 30, 6)
        else:
            self.inside = 0

    def star(self, x, y, r, col):
        pts = [(x + math.cos(k * math.pi / 5 - math.pi / 2) * (r if k % 2 == 0 else r * 0.45),
                y + math.sin(k * math.pi / 5 - math.pi / 2) * (r if k % 2 == 0 else r * 0.45)) for k in range(10)]
        pygame.draw.polygon(self.canvas, col, pts)

    def draw(self):
        c = self.canvas
        c.fill((75, 78, 85))
        for x in range(0, W, 120):
            pygame.draw.line(c, (85, 88, 95), (x, 0), (x, H), 1)
        col = (90, 230, 120) if self.inside else (70, 190, 100)
        pygame.draw.rect(c, col, self.spot, 4)
        s = pygame.Surface(self.spot.size, pygame.SRCALPHA)
        s.fill((*col, 60 + min(100, self.inside * 2)))
        c.blit(s, self.spot)
        self.text("P", self.spot.centerx, self.spot.centery, 34, (255, 255, 255), "center")
        for i, o in enumerate(self.obs):
            if o.w < 60 or o.h < 60 and (o.w > 200 or o.h > 200):
                pygame.draw.rect(c, (150, 150, 160), o)
                pygame.draw.rect(c, (110, 110, 120), o, 3)
            else:
                pygame.draw.rect(c, hsv(i * 70 + 200, 0.5, 0.8), o.inflate(-6, -6), border_radius=10)
                pygame.draw.rect(c, (40, 50, 70), o.inflate(-o.w * 0.5, -o.h * 0.5), border_radius=4)
                pygame.draw.rect(c, (240, 240, 240), o, 2)
        for x, y, hit in self.cones:
            if not hit:
                pygame.draw.polygon(c, (255, 130, 30), [(x, y - 12), (x + 9, y + 9), (x - 9, y + 9)])
                pygame.draw.line(c, (255, 255, 255), (x - 5, y), (x + 5, y), 3)
        car = pygame.Surface((CAR_L, CAR_W), pygame.SRCALPHA)
        pygame.draw.rect(car, (60, 120, 230) if not self.crashed else (120, 120, 120), (0, 0, CAR_L, CAR_W), border_radius=9)
        pygame.draw.rect(car, (40, 50, 70), (CAR_L * 0.55, 4, CAR_L * 0.2, CAR_W - 8), border_radius=3)
        pygame.draw.rect(car, (40, 50, 70), (CAR_L * 0.12, 5, CAR_L * 0.14, CAR_W - 10), border_radius=3)
        pygame.draw.rect(car, (255, 255, 200), (CAR_L - 5, 4, 5, 7))
        pygame.draw.rect(car, (255, 255, 200), (CAR_L - 5, CAR_W - 11, 5, 7))
        pygame.draw.rect(car, (230, 40, 40), (0, 4, 4, 7))
        pygame.draw.rect(car, (230, 40, 40), (0, CAR_W - 11, 4, 7))
        rot = pygame.transform.rotate(car, -math.degrees(self.ang))
        c.blit(rot, rot.get_rect(center=(self.x, self.y)))
        fx, fy = math.cos(self.ang), math.sin(self.ang)
        wx, wy = self.x + fx * CAR_L * 0.5, self.y + fy * CAR_L * 0.5
        a2 = self.ang + self.steer
        pygame.draw.line(c, (255, 255, 255), (wx, wy), (wx + math.cos(a2) * 22, wy + math.sin(a2) * 22), 2)
        self.draw_fx()
        self.text(f"Πίστα {self.lvl + 1}/{len(LEVELS)}", 16, 10, 24)
        self.text(f"Χρόνος {self.time / 60:.1f}  (3 αστέρια σε {self.par} δλ)", W - 16, 10, 22, (255, 255, 255), "right")
        if self.speed < -0.1:
            self.text("ΟΠΙΣΘΕΝ", 16, 42, 20, (255, 200, 120))
        if self.crashed:
            self.text("ΤΡΑΚΑΡΕΣ! Ξανά...", W // 2, H // 2, 40, (255, 120, 100), "center")
        if self.done:
            self.panel((W // 2 - 230, H // 2 - 70, 460, 140), (0, 0, 0), 210, (120, 255, 140))
            self.text("ΠΑΡΚΑΡΙΣΤΗΚΕ!", W // 2, H // 2 - 40, 36, (120, 255, 140), "center")
            for i in range(3):
                self.star(W // 2 - 50 + i * 50, H // 2 + 6, 18, (255, 220, 60) if i < self.stars else (90, 90, 90))
            self.text("SPACE επόμενη πίστα", W // 2, H // 2 + 48, 20, (255, 255, 255), "center")
        if self.state == "menu":
            stars = sum(self.mine.get(f"s{i}", 0) for i in range(len(LEVELS)))
            self.menu_overlay("ΠΑΡΚΑΡΙΣΜΑ", ["↑ μπροστά · ↓ όπισθεν · ←/→ τιμόνι", "Σταμάτα ολόκληρο το αμάξι μέσα στο πράσινο",
                                             "Μην ακουμπήσεις αυτοκίνητα, τοίχους ή κώνους!", f"Αστέρια: {stars}/{len(LEVELS) * 3}",
                                             "SPACE συνέχεια · R ξανά την πίστα"], (120, 255, 140))
        elif self.state == "won":
            self.menu_overlay("ΑΣΤΕΡΙ ΤΟΥ ΠΑΡΚΑΡΙΣΜΑΤΟΣ!", ["Πέρασες και τις 10 πίστες!", "SPACE μενού"])


if __name__ == "__main__":
    Parking().run()
