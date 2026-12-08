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

"""ΤΡΑΚΤΕΡ — όργωσε το χωράφι πριν τελειώσει ο χρόνος! Μην πατήσεις κοτούλες, απόφυγε πέτρες και δέντρα.
↑ μπροστά · ↓ όπισθεν · ←/→ στροφή · Στόχος: 92% οργωμένο
"""

K = pygame
CELL = 20
FX, FY, FW, FH = 40, 70, W - 80, H - 100
GW, GH = FW // CELL, FH // CELL


class Tractor(App):
    title = "Τρακτέρ"
    key = "tractor"
    test_keys = [K.K_UP, K.K_LEFT, K.K_RIGHT]

    def setup(self):
        self.level = 1
        self.load()

    def load(self):
        rnd = random.Random(self.level * 31)
        self.obst = []
        for _ in range(2 + self.level):
            x = rnd.randint(FX + 80, FX + FW - 80)
            y = rnd.randint(FY + 60, FY + FH - 60)
            self.obst.append((x, y, rnd.randint(16, 26), rnd.random() < 0.5))
        self.cells = {}
        for gx in range(GW):
            for gy in range(GH):
                cx, cy = FX + gx * CELL + CELL / 2, FY + gy * CELL + CELL / 2
                if all(math.hypot(cx - ox, cy - oy) > r + 10 for ox, oy, r, _ in self.obst):
                    self.cells[(gx, gy)] = False
        self.chickens = [dict(x=rnd.randint(FX + 50, FX + FW - 50), y=rnd.randint(FY + 50, FY + FH - 50), a=rnd.random() * 6, t=0)
                         for _ in range(self.level)]
        self.x, self.y, self.ang = FX + 30.0, FY + 30.0, 0.0
        self.speed = 0.0
        self.time = (110 + self.level * 15) * 60
        self.done = 0

    def update(self):
        if self.state in ("menu", "over", "won"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.end_t > 40):
                if self.state == "won":
                    self.level += 1
                elif self.state == "menu":
                    self.level = max(1, self.mine.get("level", 1))
                self.load()
                self.state = "play"
            return
        self.time -= 1
        st = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        if self.held(K.K_UP, K.K_w):
            self.speed = min(2.6, self.speed + 0.1)
        elif self.held(K.K_DOWN, K.K_s):
            self.speed = max(-1.5, self.speed - 0.1)
        else:
            self.speed *= 0.85
        self.ang += st * 0.045 * (1 if self.speed >= 0 else -1) * clamp(abs(self.speed) / 1.5, 0.3, 1)
        nx = clamp(self.x + math.cos(self.ang) * self.speed, FX + 14, FX + FW - 14)
        ny = clamp(self.y + math.sin(self.ang) * self.speed, FY + 14, FY + FH - 14)
        blocked = any(math.hypot(nx - ox, ny - oy) < r + 18 for ox, oy, r, _ in self.obst)
        if blocked:
            self.speed = 0
            if self.frame % 20 == 0:
                self.sfx.play("hit")
        else:
            self.x, self.y = nx, ny
        # το άροτρο πίσω από το τρακτέρ
        bx, by = self.x - math.cos(self.ang) * 26, self.y - math.sin(self.ang) * 26
        px, py = -math.sin(self.ang), math.cos(self.ang)
        for k in [(k, b) for k in range(-3, 4) for b in (0, 1)]:
            k, back = k
            ox_, oy_ = (bx, by) if back else (self.x, self.y)
            wx, wy = ox_ + px * k * 9, oy_ + py * k * 9
            cell = (int((wx - FX) // CELL), int((wy - FY) // CELL))
            if self.cells.get(cell) is False:
                self.cells[cell] = True
                self.done += 1
                if self.done % 25 == 0:
                    self.sfx.play("click")
        for ch in self.chickens:
            ch["t"] -= 1
            if ch["t"] <= 0:
                ch["a"] = random.uniform(0, math.tau)
                ch["t"] = random.randint(40, 120)
            d = math.hypot(ch["x"] - self.x, ch["y"] - self.y)
            if d < 80:
                ch["a"] = math.atan2(ch["y"] - self.y, ch["x"] - self.x)
            ch["x"] = clamp(ch["x"] + math.cos(ch["a"]) * 1.3, FX + 10, FX + FW - 10)
            ch["y"] = clamp(ch["y"] + math.sin(ch["a"]) * 1.3, FY + 10, FY + FH - 10)
            if d < 22 and abs(self.speed) > 0.5:
                self.time -= 300
                self.sfx.play("lose")
                self.float_text(ch["x"], ch["y"] - 20, "ΚΟ-ΚΟ! -5 δλ", (255, 230, 150))
                self.burst(ch["x"], ch["y"], (255, 255, 255), 14, 3)
                ch["x"], ch["y"] = FX + 20, FY + FH - 20
        pct = self.done / len(self.cells)
        if pct >= 0.92:
            self.state = "won"
            self.end_t = self.frame
            self.sfx.play("level")
            self.mine["level"] = max(self.mine.get("level", 1), self.level + 1)
            self.record(self.level, "best_level")
            self.save()
        elif self.time <= 0:
            self.state = "over"
            self.end_t = self.frame
            self.sfx.play("lose")

    def draw(self):
        c = self.canvas
        c.fill((90, 150, 70))
        pygame.draw.rect(c, (120, 90, 60), (FX - 8, FY - 8, FW + 16, FH + 16), 6, border_radius=6)
        for (gx, gy), plowed in self.cells.items():
            r = (FX + gx * CELL, FY + gy * CELL, CELL, CELL)
            if plowed:
                pygame.draw.rect(c, (140, 95, 55), r)
                pygame.draw.line(c, (115, 75, 40), (r[0], r[1] + 6), (r[0] + CELL, r[1] + 6), 2)
                pygame.draw.line(c, (115, 75, 40), (r[0], r[1] + 14), (r[0] + CELL, r[1] + 14), 2)
            else:
                pygame.draw.rect(c, (120, 185, 80) if (gx + gy) % 2 else (112, 178, 74), r)
        for ox, oy, r, tree in self.obst:
            if tree:
                pygame.draw.rect(c, (100, 70, 40), (ox - 5, oy - 4, 10, 20))
                pygame.draw.circle(c, (40, 120, 50), (ox, oy - 8), r)
            else:
                pygame.draw.circle(c, (130, 130, 140), (ox, oy), r)
                pygame.draw.circle(c, (170, 170, 180), (ox - r * 0.3, oy - r * 0.3), r * 0.4)
        for ch in self.chickens:
            x, y = ch["x"], ch["y"]
            pygame.draw.ellipse(c, (250, 250, 250), (x - 9, y - 7, 18, 14))
            pygame.draw.circle(c, (250, 250, 250), (x + 7 * math.cos(ch["a"]), y - 6), 5)
            pygame.draw.circle(c, (230, 40, 40), (x + 7 * math.cos(ch["a"]), y - 11), 3)
        t = pygame.Surface((56, 40), pygame.SRCALPHA)
        pygame.draw.rect(t, (60, 60, 60), (0, 6, 14, 28))
        for k in range(4):
            pygame.draw.line(t, (200, 200, 200), (2, 8 + k * 7), (12, 8 + k * 7), 2)
        pygame.draw.rect(t, (40, 40, 40), (16, 0, 16, 8), border_radius=3)
        pygame.draw.rect(t, (40, 40, 40), (16, 32, 16, 8), border_radius=3)
        pygame.draw.rect(t, (40, 40, 40), (40, 3, 12, 6), border_radius=3)
        pygame.draw.rect(t, (40, 40, 40), (40, 31, 12, 6), border_radius=3)
        pygame.draw.rect(t, (60, 170, 60), (14, 8, 40, 24), border_radius=5)
        pygame.draw.rect(t, (150, 210, 240), (18, 11, 12, 18), border_radius=3)
        rot = pygame.transform.rotate(t, -math.degrees(self.ang))
        c.blit(rot, rot.get_rect(center=(self.x - math.cos(self.ang) * 8, self.y - math.sin(self.ang) * 8)))
        self.draw_fx()
        pct = self.done / max(1, len(self.cells))
        self.text(f"Χωράφι {self.level}", 16, 14, 24)
        self.text(f"Οργωμένο {pct * 100:.0f}% / 92%", W // 2, 26, 26, (255, 255, 255), "center")
        self.text(f"Χρόνος {max(0, self.time) // 60}", W - 16, 14, 26, (255, 120, 120) if self.time < 600 else (255, 255, 255), "right")
        if self.state == "menu":
            self.menu_overlay("ΤΡΑΚΤΕΡ", ["↑ μπροστά · ↓ όπισθεν · ←/→ στροφή", "Το άροτρο πίσω σου οργώνει το χώμα",
                                         "Όργωσε 92% του χωραφιού πριν λήξει ο χρόνος", "Μην πατήσεις κοτούλες (-5 δλ)!",
                                         f"Χωράφι: {self.mine.get('level', 1)} · SPACE"], (180, 255, 120))
        elif self.state == "over":
            self.menu_overlay("ΤΕΛΕΙΩΣΕ Ο ΧΡΟΝΟΣ!", [f"Όργωσες {pct * 100:.0f}%", "SPACE ξανά"], (255, 160, 100))
        elif self.state == "won":
            self.menu_overlay("ΤΟ ΧΩΡΑΦΙ ΕΤΟΙΜΑΣΤΗΚΕ!", [f"Περίσσεψαν {self.time // 60} δευτερόλεπτα", "SPACE επόμενο χωράφι"])


if __name__ == "__main__":
    Tractor().run()
