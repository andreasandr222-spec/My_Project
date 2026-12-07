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

"""ΚΑΟΥΜΠΟΗΔΕΣ — ποιος πυροβολεί πρώτος; Περίμενε το σήμα «ΤΩΡΑ!» και πάτα αμέσως!
Αν πατήσεις νωρίτερα, χάνεις τον γύρο! · 1 = εναντίον υπολογιστή · 2 = δύο παίκτες
Π1: πλήκτρο A · Π2: πλήκτρο L
"""

K = pygame
GROUND = H - 110


class Cowboy(App):
    title = "Καουμπόηδες"
    key = "cowboy"
    test_keys = [K.K_a, K.K_l]

    def setup(self):
        self.mode = 1
        self.score = [0, 0]
        self.new_round()

    def new_round(self):
        self.phase = "wait"
        self.timer = random.randint(120, 360)
        self.fake = random.random() < 0.3 and self.score[0] + self.score[1] > 1
        self.fake_t = random.randint(40, self.timer - 30) if self.fake else -1
        self.go_t = 0
        self.react = None
        self.winner = None
        self.reason = ""
        self.cpu_delay = random.randint(14, 30) - min(8, self.score[0] * 2)
        self.tumble = -60.0

    def finish(self, w, reason):
        self.winner = w
        self.reason = reason
        self.phase = "result"
        self.timer = 130
        if w is not None:
            self.score[w] += 1
            self.sfx.play("boom")
            self.shake = 10
            self.flash = 6
            x = 760 if w == 0 else 200
            self.burst(x, GROUND - 60, (200, 30, 30), 20, 5)
        else:
            self.sfx.play("lose")

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_1, K.K_2):
                self.mode = 1 if self.pressed(K.K_1) else 2
                self.score = [0, 0]
                self.new_round()
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        p1 = self.pressed(K.K_a)
        p2 = self.pressed(K.K_l) if self.mode == 2 else False
        self.tumble += 1.5
        if self.phase == "wait":
            self.timer -= 1
            if p1 or p2:
                who = 0 if p1 else 1
                self.finish(1 - who, ("Ο Αριστερός" if who == 0 else "Ο Δεξιός") + " πυροβόλησε πολύ νωρίς!")
                return
            if self.timer == self.fake_t:
                self.sfx.play("click")
            if self.timer <= 0:
                self.phase = "go"
                self.go_t = 0
                self.sfx.play("power")
        elif self.phase == "go":
            self.go_t += 1
            if self.mode == 1 and self.go_t >= self.cpu_delay:
                p2 = True
            if p1 or p2:
                if p1 and p2:
                    self.finish(None, "Ισοπαλία! Πυροβόλησαν μαζί")
                else:
                    ms = int(self.go_t * 1000 / 60)
                    self.react = ms
                    self.finish(0 if p1 else 1, f"Χρόνος αντίδρασης: {ms} ms")
                    if p1 and (not self.mine.get("best_ms") or ms < self.mine["best_ms"]):
                        self.mine["best_ms"] = ms
                        self.save()
        else:
            self.timer -= 1
            if self.timer <= 0:
                if max(self.score) >= 5:
                    self.state = "over"
                    if self.mode == 1 and self.score[0] >= 5:
                        self.mine["wins"] = self.mine.get("wins", 0) + 1
                        self.save()
                else:
                    self.new_round()

    def draw_cowboy(self, x, facing, col, shot, dead):
        c = self.canvas
        y = GROUND
        if dead:
            pygame.draw.rect(c, col, (x - 40, y - 24, 70, 22), border_radius=8)
            pygame.draw.circle(c, (230, 190, 150), (x + 40 * facing * -1, y - 14), 14)
            pygame.draw.ellipse(c, (90, 60, 30), (x + 30 * -facing - 26, y - 40, 52, 14))
            return
        pygame.draw.line(c, (60, 50, 70), (x - 8, y - 50), (x - 12, y), 8)
        pygame.draw.line(c, (60, 50, 70), (x + 8, y - 50), (x + 12, y), 8)
        pygame.draw.rect(c, col, (x - 18, y - 110, 36, 64), border_radius=8)
        pygame.draw.circle(c, (230, 190, 150), (x, y - 128), 18)
        pygame.draw.ellipse(c, (90, 60, 30), (x - 34, y - 146, 68, 14))
        pygame.draw.rect(c, (90, 60, 30), (x - 18, y - 168, 36, 26), border_radius=6)
        pygame.draw.circle(c, (0, 0, 0), (x + facing * 7, y - 130), 3)
        if shot:
            pygame.draw.line(c, col, (x + facing * 14, y - 96), (x + facing * 54, y - 100), 8)
            pygame.draw.rect(c, (50, 50, 60), (x + facing * 50 - 6, y - 108, 18 * facing if facing > 0 else -18, 10))
        else:
            pygame.draw.line(c, col, (x + facing * 14, y - 96), (x + facing * 20, y - 56), 8)
            pygame.draw.rect(c, (50, 50, 60), (x + facing * 14 - 5, y - 60, 12, 20))

    def draw(self):
        c = self.canvas
        for i in range(0, GROUND, 10):
            pygame.draw.rect(c, mix((255, 150, 80), (255, 220, 150), i / GROUND), (0, i, W, 10))
        pygame.draw.circle(c, (255, 240, 180), (W // 2, GROUND - 40), 90)
        for i, h in enumerate((90, 150, 110, 170, 80)):
            x = i * 220 + 40
            pygame.draw.rect(c, (180, 90, 60), (x, GROUND - h, 90, h), border_radius=8)
        pygame.draw.rect(c, (200, 150, 90), (0, GROUND, W, H - GROUND))
        tx = self.tumble % (W + 120) - 60
        pygame.draw.circle(c, (150, 110, 60), (tx, GROUND - 18), 18, 3)
        pygame.draw.circle(c, (150, 110, 60), (tx, GROUND - 18), 10, 2)
        res = self.phase == "result"
        w = self.winner
        self.draw_cowboy(200, 1, (60, 110, 200), res and w == 0, res and w == 1)
        self.draw_cowboy(760, -1, (200, 70, 60), res and w == 1, res and w == 0)
        self.draw_fx()
        names = ("Εσύ", "Υπολογιστής") if self.mode == 1 else ("Αριστερός", "Δεξιός")
        self.text(f"{names[0]}: {self.score[0]}", 20, 14, 28, (40, 60, 140), shadow=False)
        self.text(f"{names[1]}: {self.score[1]}", W - 20, 14, 28, (150, 40, 30), "right", False)
        if self.state == "play":
            if self.phase == "wait":
                self.text("Περίμενε...", W // 2, 140, 44, (90, 50, 30), "center", False)
                self.text("A" + ("" if self.mode == 1 else " ············ L"), W // 2, 200, 22, (90, 50, 30), "center", False)
            elif self.phase == "go":
                self.text("ΤΩΡΑ!", W // 2, 140, 90, (230, 30, 30), "center")
            else:
                self.text(self.reason, W // 2, 150, 30, (60, 30, 20), "center", False)
        best = self.mine.get("best_ms")
        if best:
            self.text(f"Ταχύτερη αντίδρασή σου: {best} ms", W // 2, H - 30, 20, (60, 40, 20), "center", False)
        if self.state == "menu":
            self.menu_overlay("ΚΑΟΥΜΠΟΗΔΕΣ", ["Περίμενε να εμφανιστεί το «ΤΩΡΑ!» και πάτα αμέσως", "Αν πατήσεις νωρίτερα, χάνεις!",
                                             "Π1: A   ·   Π2: L", "1 = εναντίον υπολογιστή · 2 = δύο παίκτες",
                                             "Πρώτος στις 5 νίκες"], (255, 200, 120))
        elif self.state == "over":
            winner = names[0] if self.score[0] > self.score[1] else names[1]
            self.menu_overlay(f"ΝΙΚΗΤΗΣ: {winner.upper()}!", [f"{self.score[0]} – {self.score[1]}", "SPACE μενού"])


if __name__ == "__main__":
    Cowboy().run()
