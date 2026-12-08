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

"""ΟΔΗΓΟΣ ΛΕΩΦΟΡΕΙΟΥ — σταμάτα ακριβώς στις στάσεις και πρόσεχε τα φανάρια!
→ γκάζι · ← φρένο
Σταμάτα με την πόρτα μέσα στο πράσινο πλαίσιο της στάσης. Αν περάσεις με κόκκινο, χάνεις καρδιά!
"""

K = pygame
ROAD_Y = H - 120
BUS_L = 190


class Bus(App):
    title = "Οδηγός Λεωφορείου"
    key = "bus"
    test_keys = [K.K_RIGHT, K.K_LEFT]

    def setup(self):
        self.route = 1
        self.reset()

    def reset(self):
        rnd = random.Random(self.route * 5)
        self.x = 0.0
        self.speed = 0.0
        self.items = []
        x = 900
        n_stops = 4 + self.route * 2
        stops = 0
        while stops < n_stops:
            if rnd.random() < 0.45 + self.route * 0.05:
                self.items.append(dict(k="light", x=x, t=rnd.randint(0, 400), period=rnd.randint(300, 420), passed=False))
                x += rnd.randint(600, 900)
            self.items.append(dict(k="stop", x=x, zone=70 - self.route * 6, people=rnd.randint(2, 6), done=False))
            stops += 1
            x += rnd.randint(1000, 1600)
        self.end = x + 200
        self.lives = 3
        self.score = 0
        self.time = 0
        self.board = 0
        self.door = 0
        self.msg = ("", 0, (255, 255, 255))

    def light_red(self, it):
        ph = (it["t"] + self.time) % it["period"]
        return ph < it["period"] * 0.5, ph

    def say(self, text, col):
        self.msg = (text, 120, col)

    def update(self):
        if self.state in ("menu", "over", "won"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.end_t > 40):
                if self.state == "won":
                    self.route += 1
                elif self.state == "over":
                    self.route = 1
                self.reset()
                self.state = "play"
            return
        self.time += 1
        self.msg = (self.msg[0], self.msg[1] - 1, self.msg[2])
        if self.door:
            self.door -= 1
            if self.door % 20 == 0 and self.board > 0:
                self.board -= 1
                self.score += 10
                self.sfx.play("coin")
            return
        if self.held(K.K_RIGHT, K.K_d):
            self.speed = min(9, self.speed + 0.09)
        elif self.held(K.K_LEFT, K.K_a):
            self.speed = max(0, self.speed - 0.22)
        else:
            self.speed = max(0, self.speed - 0.02)
        self.x += self.speed
        front = self.x + BUS_L
        door_x = self.x + BUS_L - 40
        for it in self.items:
            if it["k"] == "light" and not it["passed"] and front > it["x"]:
                it["passed"] = True
                red, _ = self.light_red(it)
                if red:
                    self.lives -= 1
                    self.shake = 10
                    self.sfx.play("boom")
                    self.say("ΠΕΡΑΣΕΣ ΜΕ ΚΟΚΚΙΝΟ!", (255, 100, 100))
                    if self.lives <= 0:
                        self.finish(False)
                        return
            if it["k"] == "stop" and not it["done"]:
                if abs(door_x - it["x"]) <= it["zone"] / 2 and self.speed == 0:
                    it["done"] = True
                    acc = abs(door_x - it["x"])
                    bonus = 50 if acc < 6 else 25 if acc < 18 else 10
                    self.score += bonus
                    self.say("ΤΕΛΕΙΑ ΣΤΑΣΗ! +50" if bonus == 50 else f"Καλή στάση +{bonus}", (120, 255, 140))
                    self.board = it["people"]
                    self.door = 40 + 20 * it["people"]
                    self.sfx.play("power")
                elif door_x > it["x"] + it["zone"] / 2 + 10:
                    it["done"] = True
                    self.score -= 20
                    self.say("ΠΡΟΣΠΕΡΑΣΕΣ ΤΗ ΣΤΑΣΗ! -20", (255, 160, 80))
                    self.sfx.play("lose")
        if self.x > self.end:
            self.finish(True)

    def finish(self, ok):
        self.state = "won" if ok else "over"
        self.end_t = self.frame
        if ok:
            self.score += max(0, 300 - self.time // 30)
            self.mine["route"] = max(self.mine.get("route", 1), self.route + 1)
        self.new_best = self.record(self.score, f"r{self.route}")
        self.sfx.play("level" if ok else "lose")

    def draw(self):
        c = self.canvas
        camx = self.x - 200
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((140, 200, 250), (250, 230, 200), i / H), (0, i, W, 10))
        for k in range(14):
            bx = (k * 160 - camx * 0.5) % (14 * 160) - 160
            h = 120 + (k * 53) % 140
            pygame.draw.rect(c, hsv(k * 40, 0.25, 0.8), (bx, ROAD_Y - 30 - h, 130, h))
            for wy in range(int(ROAD_Y - 20 - h), ROAD_Y - 50, 30):
                for wx in range(int(bx) + 15, int(bx) + 115, 30):
                    pygame.draw.rect(c, (200, 230, 255), (wx, wy, 14, 16))
        pygame.draw.rect(c, (190, 190, 190), (0, ROAD_Y - 30, W, 30))
        pygame.draw.rect(c, (60, 60, 65), (0, ROAD_Y, W, H - ROAD_Y))
        for x in range(-int(camx) % 80 - 80, W, 80):
            pygame.draw.rect(c, (240, 240, 240), (x, ROAD_Y + 60, 40, 5))
        for it in self.items:
            sx = it["x"] - camx
            if sx < -100 or sx > W + 100:
                continue
            if it["k"] == "light":
                red, ph = self.light_red(it)
                pygame.draw.rect(c, (40, 40, 40), (sx - 3, ROAD_Y - 170, 6, 140))
                pygame.draw.rect(c, (30, 30, 30), (sx - 14, ROAD_Y - 220, 28, 60), border_radius=6)
                pygame.draw.circle(c, (255, 50, 50) if red else (70, 20, 20), (sx, ROAD_Y - 205), 9)
                pygame.draw.circle(c, (60, 230, 90) if not red else (20, 60, 30), (sx, ROAD_Y - 177), 9)
                left = (it["period"] * (0.5 if red else 1.0) - ph) // 60 + 1
                self.text(str(int(left)), sx + 26, ROAD_Y - 200, 18, (255, 80, 80) if red else (80, 230, 100))
                pygame.draw.rect(c, (240, 240, 240), (sx - 4, ROAD_Y, 8, H - ROAD_Y))
            else:
                col = (90, 230, 120) if not it["done"] else (150, 150, 150)
                pygame.draw.rect(c, col, (sx - it["zone"] / 2, ROAD_Y - 6, it["zone"], 8))
                pygame.draw.line(c, (60, 60, 70), (sx + 50, ROAD_Y - 30), (sx + 50, ROAD_Y - 130), 4)
                pygame.draw.rect(c, (40, 110, 200), (sx + 30, ROAD_Y - 150, 40, 26), border_radius=5)
                self.text("BUS", sx + 50, ROAD_Y - 137, 14, (255, 255, 255), "center")
                if not it["done"]:
                    for p in range(it["people"]):
                        px = sx - 10 - p * 16
                        pygame.draw.circle(c, (255, 210, 170), (px, ROAD_Y - 64), 6)
                        pygame.draw.rect(c, hsv(p * 60 + it["x"], 0.6, 0.9), (px - 5, ROAD_Y - 58, 10, 22), border_radius=3)
        ex = self.end - camx
        if ex < W + 50:
            self.text("ΤΕΡΜΑ", ex, ROAD_Y - 80, 30, (200, 50, 50), "center")
        bx = self.x - camx
        by = ROAD_Y - 80
        pygame.draw.rect(c, (250, 190, 40), (bx, by, BUS_L, 70), border_radius=10)
        pygame.draw.rect(c, (40, 40, 40), (bx, by + 58, BUS_L, 6))
        for k in range(5):
            pygame.draw.rect(c, (150, 210, 250), (bx + 12 + k * 30, by + 10, 24, 22), border_radius=3)
        door_open = self.door > 0
        dx = bx + BUS_L - 52
        pygame.draw.rect(c, (60, 60, 70) if door_open else (150, 210, 250), (dx, by + 10, 24, 46), border_radius=3)
        pygame.draw.rect(c, (255, 255, 200), (bx + BUS_L - 8, by + 40, 8, 10))
        for wx in (bx + 35, bx + BUS_L - 35):
            pygame.draw.circle(c, (30, 30, 30), (wx, by + 70), 16)
            pygame.draw.circle(c, (160, 160, 170), (wx, by + 70), 6)
        pygame.draw.line(c, (255, 255, 255), (dx + 12, by + 74), (dx + 12, by + 86), 2)
        self.draw_fx()
        self.text(f"Διαδρομή {self.route}", 16, 10, 24)
        self.text(f"Πόντοι {self.score}", 16, 40, 22)
        self.text("♥" * self.lives, W - 16, 10, 28, (255, 80, 100), "right")
        self.text(f"{self.speed * 8:.0f} χλμ/ω", W - 16, 44, 22, (255, 255, 255), "right")
        nxt = next((it for it in self.items if it["k"] == "stop" and not it["done"]), None)
        if nxt:
            d = nxt["x"] - (self.x + BUS_L - 40)
            self.text(f"Επόμενη στάση σε {max(0, d) / 10:.0f} μ", W // 2, 14, 22, (30, 50, 90), "center", False)
        if self.board:
            self.text(f"Επιβιβάζονται... {self.board}", W // 2, 50, 22, (30, 80, 40), "center", False)
        if self.msg[1] > 0:
            self.text(self.msg[0], W // 2, 120, 32, self.msg[2], "center")
        if self.state == "menu":
            self.menu_overlay("ΟΔΗΓΟΣ ΛΕΩΦΟΡΕΙΟΥ", ["→ γκάζι · ← φρένο", "Σταμάτα με την ΠΟΡΤΑ (λευκή γραμμή) μέσα στο πράσινο",
                                                   "Μην περάσεις με κόκκινο φανάρι!", "Ο αριθμός δίπλα στο φανάρι = δευτερόλεπτα για αλλαγή",
                                                   f"Διαδρομές: {self.mine.get('route', 1)} · SPACE"], (255, 200, 60))
        elif self.state == "over":
            self.menu_overlay("ΣΟΥ ΠΗΡΑΝ ΤΟ ΔΙΠΛΩΜΑ!", ["Πέρασες 3 φορές με κόκκινο", f"Πόντοι: {self.score}", "SPACE ξανά"], (255, 100, 100))
        elif self.state == "won":
            self.menu_overlay("ΤΕΛΟΣ ΔΙΑΔΡΟΜΗΣ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                                  "SPACE επόμενη διαδρομή"])


if __name__ == "__main__":
    Bus().run()
