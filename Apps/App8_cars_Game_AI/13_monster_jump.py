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

"""ΤΕΡΑΣΤΙΟ ΦΟΡΤΗΓΟ — πήδα πάνω από τη σειρά με τα αυτοκίνητα! 7 πίστες, κάθε μία με περισσότερα.
→ γκάζι · ← φρένο · Στον αέρα: ↑/↓ γέρνεις μπρος-πίσω
Πρέπει να προσγειωθείς στη ράμπα απέναντι, ίσια. Πολύ αργά = πέφτεις πάνω στα αυτοκίνητα, πολύ γρήγορα = πέφτεις μακριά!
"""

K = pygame
GROUND = H - 80
RAMP_X, RAMP_L, RAMP_H = 520, 160, 90
CAR_W = 62


class Monster(App):
    title = "Τεράστιο Φορτηγό"
    key = "monster"
    test_keys = [K.K_RIGHT, K.K_UP]

    def setup(self):
        self.level = 1
        self.load()

    def load(self):
        self.ncars = 2 + self.level
        self.gap_l = RAMP_X + RAMP_L
        self.gap_r = self.gap_l + self.ncars * CAR_W + 40
        self.land_l = self.gap_r
        self.land_r = self.land_l + 220 + max(0, 140 - self.level * 12)
        self.x, self.y = 80.0, float(GROUND)
        self.vx = self.vy = 0.0
        self.ang = 0.0
        self.av = 0.0
        self.air = False
        self.phase = "drive"
        self.colors = [hsv(random.randint(0, 360), 0.7, 0.9) for _ in range(self.ncars)]
        self.crushed = set()

    def surface(self, x):
        if RAMP_X <= x <= self.gap_l:
            t = (x - RAMP_X) / RAMP_L
            return GROUND - RAMP_H * t, math.atan2(-RAMP_H, RAMP_L)
        if self.gap_l < x < self.land_l:
            return None, 0
        if self.land_l <= x <= self.land_l + 120:
            t = (x - self.land_l) / 120
            return GROUND - 60 * (1 - t), math.atan2(60, 120)
        if x > self.land_r + 400:
            return None, 0
        return GROUND, 0.0

    def update(self):
        if self.state == "won":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.level = min(7, max(1, self.mine.get("level", 1)))
                self.load()
                self.state = "play"
            return
        if self.phase in ("crash", "done"):
            if self.phase == "done":
                self.vx *= 0.96
                self.x += self.vx
            if self.pressed(K.K_SPACE, K.K_RETURN):
                if self.phase == "done":
                    if self.level >= 7:
                        self.state = "won"
                        return
                    self.level += 1
                self.load()
            return
        if not self.air:
            if self.held(K.K_RIGHT, K.K_d):
                self.vx = min(16, self.vx + 0.18)
            elif self.held(K.K_LEFT, K.K_a):
                self.vx = max(0, self.vx - 0.4)
            else:
                self.vx = max(0, self.vx - 0.03)
            sy, sa = self.surface(self.x)
            if sy is None:
                self.air = True
                self.vy = math.sin(self.ang) * self.vx
                self.vx = math.cos(self.ang) * self.vx
                self.sfx.play("jump")
            else:
                self.y = sy
                self.ang = sa
                self.x += self.vx * math.cos(sa)
        else:
            self.vy += 0.35
            self.av = clamp(self.av + (self.held(K.K_DOWN, K.K_s) - self.held(K.K_UP, K.K_w)) * 0.004, -0.06, 0.06) * 0.98
            self.ang += self.av
            self.x += self.vx
            self.y += self.vy
            sy, sa = self.surface(self.x)
            if self.gap_l < self.x < self.gap_r - 20 and self.y > GROUND - 50:
                self.crash("Έπεσες πάνω στα αυτοκίνητα!")
                return
            if sy is not None and self.y >= sy:
                diff = abs((self.ang - sa + math.pi) % math.tau - math.pi)
                if diff > 0.55:
                    self.crash("Προσγειώθηκες στραβά!")
                    return
                self.air = False
                self.y = sy
                self.vx = math.hypot(self.vx, self.vy) * 0.8
                self.shake = 6
                self.sfx.play("hit")
                self.burst(self.x, sy, (150, 120, 80), 14, 4)
                if self.x > self.land_r:
                    self.crash("Πήδηξες πολύ μακριά!")
                    return
                if self.land_l <= self.x:
                    self.phase = "done"
                    self.sfx.play("level")
                    self.flash = 8
                    self.mine["level"] = max(self.mine.get("level", 1), self.level + 1)
                    self.record(self.ncars, "best_cars")
                    self.save()
            if self.y > H + 60:
                self.crash("Έπεσες στο κενό!")

    def crash(self, why):
        self.phase = "crash"
        self.why = why
        self.shake = 14
        self.sfx.play("boom")
        self.burst(self.x, self.y - 20, (255, 150, 50), 30, 6)
        for i in range(self.ncars):
            cx = self.gap_l + 20 + i * CAR_W + CAR_W / 2
            if abs(cx - self.x) < 60:
                self.crushed.add(i)

    def draw(self):
        c = self.canvas
        camx = clamp(self.x - 300, 0, 800)
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((60, 70, 110), (240, 150, 110), i / H), (0, i, W, 10))
        for k in range(30):
            x = (k * 80 - camx * 0.3) % 2400 - 100
            pygame.draw.circle(c, hsv(k * 37, 0.6, 0.9), (x, 150 + (k % 3) * 12), 8)
        pygame.draw.rect(c, (70, 60, 70), (0, 170, W, 20))
        pts = [(0, H)]
        for sx in range(0, W + 10, 5):
            sy, _ = self.surface(camx + sx)
            pts.append((sx, sy if sy is not None else H))
        pts.append((W, H))
        pygame.draw.polygon(c, (110, 85, 60), pts)
        for i, col in enumerate(self.colors):
            cx = self.gap_l + 20 + i * CAR_W - camx
            if i in self.crushed:
                pygame.draw.rect(c, col, (cx + 2, GROUND - 16, CAR_W - 6, 16), border_radius=4)
            else:
                pygame.draw.rect(c, col, (cx + 2, GROUND - 40, CAR_W - 6, 30), border_radius=7)
                pygame.draw.rect(c, (150, 200, 240), (cx + 14, GROUND - 36, CAR_W - 30, 12), border_radius=3)
                pygame.draw.circle(c, (30, 30, 30), (cx + 14, GROUND - 10), 9)
                pygame.draw.circle(c, (30, 30, 30), (cx + CAR_W - 18, GROUND - 10), 9)
        pygame.draw.rect(c, (40, 40, 40), (self.gap_l - camx, GROUND, self.gap_r - self.gap_l, H - GROUND))
        pygame.draw.rect(c, (90, 230, 120), (self.land_l - camx, GROUND + 4, self.land_r - self.land_l, 8))
        self.text("ΠΡΟΣΓΕΙΩΣΗ", (self.land_l + self.land_r) / 2 - camx, GROUND + 30, 18, (120, 255, 150), "center")
        if self.phase != "crash":
            self.draw_truck(self.x - camx, self.y)
        self.draw_fx(camx, 0)
        self.text(f"Πίστα {self.level} · {self.ncars} αυτοκίνητα", 16, 10, 24)
        self.text(f"{self.vx * 10:.0f} χλμ/ω", W - 16, 10, 26, (255, 255, 255), "right")
        if self.phase == "drive" and not self.air:
            self.text("Κράτα → για ταχύτητα πριν τη ράμπα", W // 2, 60, 20, (255, 255, 255), "center")
        if self.phase == "crash":
            self.panel((W // 2 - 250, 120, 500, 100), (0, 0, 0), 200, (255, 100, 100))
            self.text(self.why, W // 2, 152, 26, (255, 120, 120), "center")
            self.text("SPACE ξανά", W // 2, 194, 20, (255, 255, 255), "center")
        elif self.phase == "done":
            self.panel((W // 2 - 250, 120, 500, 100), (0, 0, 0), 200, (120, 255, 140))
            self.text(f"ΠΗΔΗΞΕΣ {self.ncars} ΑΥΤΟΚΙΝΗΤΑ!", W // 2, 152, 28, (120, 255, 140), "center")
            self.text("SPACE επόμενη πίστα", W // 2, 194, 20, (255, 255, 255), "center")
        if self.state == "menu":
            self.menu_overlay("ΤΕΡΑΣΤΙΟ ΦΟΡΤΗΓΟ", ["→ γκάζι · ← φρένο", "Πάρε φόρα, ανέβα τη ράμπα και πέτα πάνω από τα αυτοκίνητα",
                                                  "Προσγειώσου στην πράσινη ζώνη · ↑/↓ στον αέρα για ίσιωμα",
                                                  f"Ρεκόρ: {self.best('best_cars')} αυτοκίνητα (7 πίστες)", "SPACE για αρχή"], (255, 160, 80))
        elif self.state == "won":
            self.menu_overlay("ΒΑΣΙΛΙΑΣ ΤΩΝ ΑΛΜΑΤΩΝ!", ["Πήδηξες 9 αυτοκίνητα στη σειρά!", "SPACE μενού"])

    def draw_truck(self, x, y):
        s = pygame.Surface((110, 80), pygame.SRCALPHA)
        for wx in (24, 86):
            pygame.draw.circle(s, (25, 25, 25), (wx, 58), 22)
            pygame.draw.circle(s, (120, 120, 130), (wx, 58), 9)
        pygame.draw.rect(s, (60, 60, 60), (20, 36, 70, 8))
        pygame.draw.rect(s, (40, 160, 230), (10, 14, 92, 26), border_radius=8)
        pygame.draw.rect(s, (40, 160, 230), (50, 0, 40, 22), border_radius=6)
        pygame.draw.rect(s, (180, 220, 250), (60, 4, 24, 12), border_radius=3)
        pygame.draw.polygon(s, (255, 230, 90), [(16, 20), (30, 30), (16, 34)])
        rot = pygame.transform.rotate(s, -math.degrees(self.ang))
        self.canvas.blit(rot, rot.get_rect(center=(x, y - 40)))


if __name__ == "__main__":
    Monster().run()
