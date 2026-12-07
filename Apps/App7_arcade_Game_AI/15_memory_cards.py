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

"""ΜΝΗΜΗ — βρες τα ζευγάρια! 3 μεγέθη, μέτρα τις κινήσεις σου.
Βελάκια μετακίνηση · Space γύρισμα κάρτας · 1/2/3 μέγεθος στο μενού
"""

K = pygame
COLORS = [hsv(i * 23, 0.7, 1) for i in range(16)]
SIZES = {1: (4, 3), 2: (6, 4), 3: (8, 4)}


class Memory(App):
    title = "Μνήμη"
    key = "memory"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_SPACE]

    def setup(self):
        self.size = 2
        self.deal()

    def deal(self):
        self.cw, self.ch = SIZES[self.size]
        n = self.cw * self.ch // 2
        ids = list(range(n)) * 2
        random.shuffle(ids)
        self.cards = [dict(id=i, open=False, done=False, flip=0.0) for i in ids]
        self.cur = 0
        self.picked = []
        self.wait = 0
        self.moves = 0
        self.time = 0

    def update(self):
        if self.state == "menu":
            for k in (1, 2, 3):
                if self.pressed(getattr(K, f"K_{k}")):
                    self.size = k
                    self.deal()
                    self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        self.time += 1
        x, y = self.cur % self.cw, self.cur // self.cw
        x = (x + self.pressed(K.K_RIGHT, K.K_d) - self.pressed(K.K_LEFT, K.K_a)) % self.cw
        y = (y + self.pressed(K.K_DOWN, K.K_s) - self.pressed(K.K_UP, K.K_w)) % self.ch
        self.cur = y * self.cw + x
        for cd in self.cards:
            target = 1.0 if (cd["open"] or cd["done"]) else 0.0
            cd["flip"] += (target - cd["flip"]) * 0.25
        if self.wait:
            self.wait -= 1
            if self.wait == 0:
                for i in self.picked:
                    self.cards[i]["open"] = False
                self.picked = []
            return
        if self.pressed(K.K_SPACE, K.K_RETURN):
            cd = self.cards[self.cur]
            if not cd["open"] and not cd["done"]:
                cd["open"] = True
                self.picked.append(self.cur)
                self.sfx.play("click")
                if len(self.picked) == 2:
                    self.moves += 1
                    a, b = (self.cards[i] for i in self.picked)
                    if a["id"] == b["id"]:
                        a["done"] = b["done"] = True
                        self.picked = []
                        self.sfx.play("coin")
                        for i in (self.cards.index(a), self.cards.index(b)):
                            self.burst(*self.card_rect(i).center, COLORS[a["id"]], 14, 4)
                        if all(c["done"] for c in self.cards):
                            self.state = "over"
                            self.sfx.play("level")
                            best = self.mine.get(f"moves{self.size}", 0)
                            self.new_best = not best or self.moves < best
                            if self.new_best:
                                self.mine[f"moves{self.size}"] = self.moves
                                self.save()
                    else:
                        self.wait = 45
                        self.sfx.play("hit")

    def card_rect(self, i):
        cw = min(110, (W - 80) // self.cw - 12)
        chh = min(140, (H - 140) // self.ch - 12)
        ox = (W - self.cw * (cw + 12)) // 2
        oy = 90 + (H - 110 - self.ch * (chh + 12)) // 2
        return pygame.Rect(ox + (i % self.cw) * (cw + 12), oy + (i // self.cw) * (chh + 12), cw, chh)

    def symbol(self, i, x, y, s):
        c = self.canvas
        col = COLORS[i]
        shape = i % 8
        if shape == 0:
            pygame.draw.circle(c, col, (x, y), s)
        elif shape == 1:
            pygame.draw.rect(c, col, (x - s, y - s, 2 * s, 2 * s), border_radius=4)
        elif shape == 2:
            pygame.draw.polygon(c, col, [(x, y - s), (x + s, y + s * 0.8), (x - s, y + s * 0.8)])
        elif shape == 3:
            pygame.draw.polygon(c, col, [(x, y - s), (x + s * 0.8, y), (x, y + s), (x - s * 0.8, y)])
        elif shape == 4:
            pts = [(x + math.cos(k * math.pi / 5 - math.pi / 2) * (s if k % 2 == 0 else s * 0.45),
                    y + math.sin(k * math.pi / 5 - math.pi / 2) * (s if k % 2 == 0 else s * 0.45)) for k in range(10)]
            pygame.draw.polygon(c, col, pts)
        elif shape == 5:
            pygame.draw.circle(c, col, (x, y), s, max(4, int(s / 3)))
        elif shape == 6:
            pygame.draw.rect(c, col, (x - s, y - s / 3, 2 * s, s * 2 / 3))
            pygame.draw.rect(c, col, (x - s / 3, y - s, s * 2 / 3, 2 * s))
        else:
            pygame.draw.circle(c, col, (x - s / 2, y - s / 4), s / 2)
            pygame.draw.circle(c, col, (x + s / 2, y - s / 4), s / 2)
            pygame.draw.polygon(c, col, [(x - s, y - s / 6), (x + s, y - s / 6), (x, y + s)])

    def draw(self):
        c = self.canvas
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((40, 20, 70), (10, 40, 70), i / H), (0, i, W, 10))
        if self.state != "menu":
            for i, cd in enumerate(self.cards):
                r = self.card_rect(i)
                f = cd["flip"]
                w = max(2, int(r.w * abs(f * 2 - 1)))
                rr = pygame.Rect(r.centerx - w // 2, r.y, w, r.h)
                if f > 0.5:
                    pygame.draw.rect(c, (250, 250, 245) if not cd["done"] else (200, 255, 210), rr, border_radius=10)
                    if w > 30:
                        self.symbol(cd["id"], rr.centerx, rr.centery, min(w, r.h) * 0.3)
                else:
                    pygame.draw.rect(c, (70, 90, 200), rr, border_radius=10)
                    pygame.draw.rect(c, (120, 140, 255), rr.inflate(-12, -12), 3, border_radius=8)
                if i == self.cur:
                    pygame.draw.rect(c, (255, 230, 90), r.inflate(10, 10), 4, border_radius=12)
            self.text(f"Κινήσεις {self.moves}", 16, 14, 28)
            self.text(f"Χρόνος {self.time // 60}", W - 16, 14, 28, (255, 255, 255), "right")
            b = self.mine.get(f"moves{self.size}", 0)
            self.text(f"Ρεκόρ: {b} κινήσεις" if b else "", W // 2, 30, 22, (255, 220, 120), "center")
        self.draw_fx()
        if self.state == "menu":
            self.menu_overlay("ΜΝΗΜΗ", ["Βρες όλα τα ζευγάρια με τις λιγότερες κινήσεις", "Βελάκια + SPACE",
                                       "1 = εύκολο (12)   2 = μέτριο (24)   3 = δύσκολο (32)"], (200, 160, 255))
        elif self.state == "over":
            self.menu_overlay("ΤΑ ΒΡΗΚΕΣ ΟΛΑ!", [f"{self.moves} κινήσεις σε {self.time // 60} δευτερόλεπτα" +
                                                ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE μενού"])


if __name__ == "__main__":
    Memory().run()
