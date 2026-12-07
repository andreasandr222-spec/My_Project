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

"""ΜΙΝΙ ΓΚΟΛΦ — 9 τρύπες με τοίχους, άμμο και νερό. Βάλε τη μπάλα στην τρύπα με όσο λιγότερα χτυπήματα!
←/→ γωνία · Κράτα SPACE για δύναμη, άφησέ το για χτύπημα
"""

K = pygame
# (αρχή, τρύπα, τοίχοι [x,y,w,h], άμμος, νερό, par)
HOLES = [
    ((150, 270), (810, 270), [], [], [], 2),
    ((150, 420), (810, 120), [(430, 150, 40, 390)], [], [], 3),
    ((150, 270), (810, 270), [(400, 60, 30, 170), (400, 310, 30, 170), (600, 200, 30, 140)], [], [], 3),
    ((150, 450), (800, 450), [(300, 300, 360, 30)], [(420, 380, 140, 110)], [], 3),
    ((120, 120), (840, 420), [], [(300, 200, 120, 160), (560, 140, 120, 160)], [(430, 330, 110, 150)], 3),
    ((150, 270), (820, 270), [(320, 120, 30, 300), (520, 60, 30, 260), (520, 380, 30, 100), (700, 150, 30, 250)], [], [], 4),
    ((480, 460), (480, 110), [(300, 280, 140, 30), (520, 280, 140, 30)], [], [(380, 180, 200, 60)], 3),
    ((120, 450), (840, 100), [(250, 60, 30, 340), (450, 200, 30, 340), (650, 60, 30, 340)], [(480, 60, 170, 100)], [], 5),
    ((480, 270), (480, 120), [(400, 170, 160, 25), (380, 170, 25, 200), (555, 170, 25, 200)], [], [(130, 80, 120, 380), (710, 80, 120, 380)], 4),
]
FIELD = pygame.Rect(60, 60, W - 120, H - 100)


class Golf(App):
    title = "Μίνι Γκολφ"
    key = "golf"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_SPACE]

    def setup(self):
        self.reset()

    def reset(self):
        self.hole = 0
        self.cards = []
        self.load()

    def load(self):
        start, cup, walls, sand, water, par = HOLES[self.hole]
        self.bx, self.by = map(float, start)
        self.vx = self.vy = 0.0
        self.last = start
        self.cup = cup
        self.walls = [pygame.Rect(w) for w in walls]
        self.sand = [pygame.Rect(s) for s in sand]
        self.water = [pygame.Rect(s) for s in water]
        self.par = par
        self.strokes = 0
        self.angle = math.atan2(cup[1] - start[1], cup[0] - start[0])
        self.power = 0.0
        self.charging = False
        self.sunk_t = 0

    def moving(self):
        return abs(self.vx) > 0.05 or abs(self.vy) > 0.05

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.over_t > 30):
                self.reset()
                self.state = "play"
            return
        if self.sunk_t:
            self.sunk_t -= 1
            if self.sunk_t == 0:
                self.cards.append(self.strokes)
                if self.hole + 1 >= len(HOLES):
                    self.state = "over"
                    self.over_t = self.frame
                    total = sum(self.cards)
                    best = self.mine.get("best")
                    self.new_best = not best or total < best
                    if self.new_best:
                        self.mine["best"] = total
                        self.save()
                else:
                    self.hole += 1
                    self.load()
            return
        if not self.moving():
            self.angle += (self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)) * 0.04
            if self.held(K.K_SPACE):
                self.charging = True
                self.power = min(100, self.power + 1.3)
            elif self.charging:
                sp = self.power * 0.16
                self.vx, self.vy = math.cos(self.angle) * sp, math.sin(self.angle) * sp
                self.strokes += 1
                self.last = (self.bx, self.by)
                self.charging = False
                self.power = 0
                self.sfx.play("hit")
            return
        for _ in range(4):
            self.bx += self.vx / 4
            self.by += self.vy / 4
            br = pygame.Rect(self.bx - 7, self.by - 7, 14, 14)
            for wl in self.walls + [None]:
                if wl is None:
                    if self.bx < FIELD.left + 7 or self.bx > FIELD.right - 7:
                        self.vx *= -0.8
                        self.bx = clamp(self.bx, FIELD.left + 7, FIELD.right - 7)
                        self.sfx.play("click")
                    if self.by < FIELD.top + 7 or self.by > FIELD.bottom - 7:
                        self.vy *= -0.8
                        self.by = clamp(self.by, FIELD.top + 7, FIELD.bottom - 7)
                        self.sfx.play("click")
                elif br.colliderect(wl):
                    ox = min(br.right - wl.left, wl.right - br.left)
                    oy = min(br.bottom - wl.top, wl.bottom - br.top)
                    if ox < oy:
                        self.vx *= -0.8
                        self.bx += -ox if self.bx < wl.centerx else ox
                    else:
                        self.vy *= -0.8
                        self.by += -oy if self.by < wl.centery else oy
                    self.sfx.play("click")
        friction = 0.9 if any(s.collidepoint(self.bx, self.by) for s in self.sand) else 0.985
        self.vx *= friction
        self.vy *= friction
        if any(wt.collidepoint(self.bx, self.by) for wt in self.water):
            self.burst(self.bx, self.by, (120, 180, 255), 16, 4)
            self.sfx.play("lose")
            self.float_text(self.bx, self.by - 20, "ΝΕΡΟ! +1", (120, 180, 255))
            self.bx, self.by = self.last
            self.vx = self.vy = 0
            self.strokes += 1
        d = math.hypot(self.bx - self.cup[0], self.by - self.cup[1])
        sp = math.hypot(self.vx, self.vy)
        if d < 12 and sp < 9:
            self.vx = self.vy = 0
            self.bx, self.by = self.cup
            self.sunk_t = 90
            self.sfx.play("level")
            self.burst(*self.cup, (255, 255, 255), 24, 5)
            diff = self.strokes - self.par
            word = "ΣΤΗΝ ΠΡΩΤΗ!!!" if self.strokes == 1 else {-2: "ΑΕΤΟΣ!", -1: "ΠΟΥΛΑΚΙ!", 0: "PAR", 1: "+1"}.get(diff, f"+{diff}")
            self.float_text(W // 2, H // 2 - 40, word, (255, 230, 90), 50)
        elif d < 40 and sp < 3:
            self.vx += (self.cup[0] - self.bx) * 0.002
            self.vy += (self.cup[1] - self.by) * 0.002
        if not self.moving():
            self.vx = self.vy = 0

    def draw(self):
        c = self.canvas
        c.fill((50, 110, 60))
        pygame.draw.rect(c, (90, 60, 40), FIELD.inflate(24, 24), border_radius=14)
        pygame.draw.rect(c, (80, 180, 90), FIELD, border_radius=8)
        for i in range(FIELD.left, FIELD.right, 40):
            pygame.draw.rect(c, (86, 188, 96), (i, FIELD.top, 20, FIELD.h))
        for s in self.sand:
            pygame.draw.rect(c, (235, 215, 150), s, border_radius=30)
        for wt in self.water:
            pygame.draw.rect(c, (60, 130, 230), wt, border_radius=20)
            for k in range(3):
                y = wt.y + 15 + k * 20 + math.sin(self.frame / 15 + k) * 3
                if y < wt.bottom - 8:
                    pygame.draw.line(c, (140, 190, 255), (wt.x + 15, y), (wt.right - 15, y), 2)
        for wl in self.walls:
            pygame.draw.rect(c, (150, 100, 70), wl, border_radius=4)
            pygame.draw.rect(c, (190, 140, 100), (wl.x, wl.y, wl.w, 5), border_radius=3)
        pygame.draw.circle(c, (20, 30, 20), self.cup, 12)
        pygame.draw.line(c, (240, 240, 240), (self.cup[0], self.cup[1]), (self.cup[0], self.cup[1] - 60), 3)
        pygame.draw.polygon(c, (230, 50, 50), [(self.cup[0], self.cup[1] - 60), (self.cup[0] + 30, self.cup[1] - 50 + math.sin(self.frame / 8) * 3),
                                                (self.cup[0], self.cup[1] - 40)])
        if self.state == "play" and not self.moving() and not self.sunk_t:
            for k in range(1, 9):
                dd = k * (12 + self.power * 0.6)
                pygame.draw.circle(c, (255, 255, 255), (self.bx + math.cos(self.angle) * dd, self.by + math.sin(self.angle) * dd), 3 - k * 0.25)
        pygame.draw.ellipse(c, (30, 70, 30), (self.bx - 7, self.by + 3, 16, 7))
        if not self.sunk_t:
            pygame.draw.circle(c, (255, 255, 255), (self.bx, self.by), 7)
        self.draw_fx()
        self.text(f"Τρύπα {self.hole + 1}/{len(HOLES)}   Par {self.par}", 70, 18, 22)
        self.text(f"Χτυπήματα {self.strokes}   Σύνολο {sum(self.cards) + self.strokes}", W - 70, 18, 22, (255, 255, 255), "right")
        pygame.draw.rect(c, (20, 20, 30), (W // 2 - 100, H - 30, 200, 14), border_radius=7)
        pygame.draw.rect(c, mix((80, 220, 80), (255, 60, 60), self.power / 100), (W // 2 - 100, H - 30, 2 * self.power, 14), border_radius=7)
        if self.state == "menu":
            self.menu_overlay("ΜΙΝΙ ΓΚΟΛΦ", ["9 τρύπες · ←/→ γωνία", "Κράτα SPACE για δύναμη, άφησέ το για χτύπημα",
                                            "Η άμμος φρενάρει · το νερό κοστίζει +1",
                                            f"Ρεκόρ: {self.mine.get('best', '-')} χτυπήματα", "SPACE για αρχή"], (180, 255, 160))
        elif self.state == "over":
            total = sum(self.cards)
            par = sum(h[5] for h in HOLES)
            self.menu_overlay("ΤΕΛΟΣ ΓΥΡΟΥ!", [f"Σύνολο: {total} χτυπήματα (par {par})" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                              " · ".join(str(s) for s in self.cards), "SPACE ξανά"])


if __name__ == "__main__":
    Golf().run()
