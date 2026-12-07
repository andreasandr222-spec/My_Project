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

"""ΧΤΥΠΑ ΤΟΝ ΤΥΦΛΟΠΟΝΤΙΚΑ — 9 τρύπες, 9 πλήκτρα!
Πλήκτρα 1-9 (ή αριθμητικό πληκτρολόγιο): η θέση τους ταιριάζει με τις τρύπες.
Μην χτυπήσεις τον λαγό! Ο χρυσός τυφλοπόντικας δίνει 50.
"""

K = pygame
# διάταξη όπως στο αριθμητικό πληκτρολόγιο: 7 8 9 πάνω, 1 2 3 κάτω
LAYOUT = [7, 8, 9, 4, 5, 6, 1, 2, 3]
KEYS = {n: (getattr(K, f"K_{n}"), getattr(K, f"K_KP{n}")) for n in range(1, 10)}
GAME_TIME = 60 * 60


class Mole(App):
    title = "Χτύπα τον Τυφλοπόντικα"
    key = "mole"
    test_keys = [KEYS[n][0] for n in range(1, 10)]

    def setup(self):
        rnd = random.Random(4)
        self.spots = [(rnd.randint(0, W), rnd.randint(0, H), rnd.randint(5, 20)) for _ in range(60)]
        self.reset()

    def reset(self):
        self.holes = {n: None for n in range(1, 10)}
        self.score = 0
        self.time = GAME_TIME
        self.combo = 0
        self.hammer = {}

    def hole_pos(self, n):
        i = LAYOUT.index(n)
        return 250 + (i % 3) * 230, 160 + (i // 3) * 130

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.reset()
                self.state = "play"
            return
        self.time -= 1
        speed = 1 + (GAME_TIME - self.time) / GAME_TIME
        if random.random() < 0.03 * speed:
            free = [n for n, m in self.holes.items() if m is None]
            if free:
                r = random.random()
                kind = "gold" if r < 0.08 else "bunny" if r < 0.25 else "mole"
                self.holes[random.choice(free)] = dict(k=kind, t=0, up=int(70 / speed) + 20, hit=0)
        for n, m in self.holes.items():
            if m:
                m["t"] += 1
                if m["hit"]:
                    m["hit"] += 1
                    if m["hit"] > 15:
                        self.holes[n] = None
                elif m["t"] > m["up"] + 30:
                    if m["k"] != "bunny":
                        self.combo = 0
                    self.holes[n] = None
        for n in range(1, 10):
            if self.pressed(*KEYS[n]):
                self.hammer[n] = 10
                m = self.holes[n]
                x, y = self.hole_pos(n)
                if m and not m["hit"] and m["t"] > 5:
                    m["hit"] = 1
                    if m["k"] == "bunny":
                        self.score = max(0, self.score - 30)
                        self.combo = 0
                        self.float_text(x, y - 60, "-30 Ο ΛΑΓΟΣ!", (255, 120, 120))
                        self.sfx.play("lose")
                        self.shake = 8
                    else:
                        self.combo += 1
                        pts = (50 if m["k"] == "gold" else 10) + self.combo * 2
                        self.score += pts
                        self.float_text(x, y - 60, f"+{pts}", (255, 230, 90))
                        self.burst(x, y - 20, (255, 255, 255), 12, 4)
                        self.sfx.play("hit")
                        self.shake = 4
                else:
                    self.sfx.play("click")
                    self.combo = 0
        for n in list(self.hammer):
            self.hammer[n] -= 1
            if self.hammer[n] <= 0:
                del self.hammer[n]
        if self.time <= 0:
            self.state = "over"
            self.new_best = self.record(self.score)
            self.sfx.play("level")

    def draw(self):
        c = self.canvas
        c.fill((110, 190, 90))
        for x, y, r in self.spots:
            pygame.draw.circle(c, (95, 170, 75), (x, y), r)
        for n in range(1, 10):
            x, y = self.hole_pos(n)
            pygame.draw.ellipse(c, (70, 45, 25), (x - 70, y - 10, 140, 50))
            m = self.holes[n]
            if m:
                rise = min(1.0, m["t"] / 8) if m["t"] < m["up"] else max(0.0, 1 - (m["t"] - m["up"]) / 20)
                if m["hit"]:
                    rise = max(0, 1 - m["hit"] / 10)
                top = y + 15 - rise * 70
                clip = pygame.Rect(x - 70, top - 40, 140, y + 15 - top + 40)
                c.set_clip(clip)
                if m["k"] == "bunny":
                    pygame.draw.ellipse(c, (245, 245, 245), (x - 14, top - 40, 10, 40))
                    pygame.draw.ellipse(c, (245, 245, 245), (x + 4, top - 40, 10, 40))
                    body = (245, 245, 245)
                else:
                    body = (255, 210, 60) if m["k"] == "gold" else (130, 90, 60)
                pygame.draw.ellipse(c, body, (x - 38, top, 76, 90))
                pygame.draw.ellipse(c, mix(body, (255, 255, 255), 0.4), (x - 24, top + 30, 48, 50))
                eyes = "x" if m["hit"] else "o"
                for ex in (-14, 14):
                    if eyes == "x":
                        pygame.draw.line(c, (0, 0, 0), (x + ex - 5, top + 18), (x + ex + 5, top + 28), 3)
                        pygame.draw.line(c, (0, 0, 0), (x + ex + 5, top + 18), (x + ex - 5, top + 28), 3)
                    else:
                        pygame.draw.circle(c, (0, 0, 0), (x + ex, top + 23), 5)
                pygame.draw.circle(c, (255, 120, 150) if m["k"] == "bunny" else (60, 30, 30), (x, top + 36), 7)
                c.set_clip(None)
            pygame.draw.ellipse(c, (90, 60, 35), (x - 70, y + 15, 140, 22))
            self.text(str(n), x + 62, y + 22, 22, (255, 255, 255), "center")
            if n in self.hammer:
                a = self.hammer[n] / 10
                pygame.draw.line(c, (120, 80, 40), (x + 40, y - 80 + a * 30), (x + 90, y - 120 + a * 20), 8)
                pygame.draw.rect(c, (90, 90, 100), (x - 10 + a * 20, y - 105 + a * 30, 60, 34), border_radius=6)
        self.draw_fx()
        self.text(f"Πόντοι {self.score}", 16, 12, 30)
        self.text(f"{self.time // 60 + (1 if self.time % 60 else 0)} δλ", W - 16, 12, 30, (255, 255, 255), "right")
        if self.combo > 2:
            self.text(f"Σερί x{self.combo}", W // 2, 20, 26, (255, 230, 90), "center")
        if self.state == "menu":
            self.menu_overlay("ΧΤΥΠΑ ΤΟΝ ΤΥΦΛΟΠΟΝΤΙΚΑ", ["Πλήκτρα 1-9: κάθε αριθμός είναι μια τρύπα", "Μην χτυπήσεις τον άσπρο λαγό!",
                                                         "60 δευτερόλεπτα", f"Ρεκόρ: {self.best()}", "SPACE για αρχή"], (255, 200, 120))
        elif self.state == "over":
            self.menu_overlay("ΤΕΛΟΣ ΧΡΟΝΟΥ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"])


if __name__ == "__main__":
    Mole().run()
