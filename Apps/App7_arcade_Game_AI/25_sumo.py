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

"""ΣΟΥΜΟ — σπρώξε τον αντίπαλο έξω από το δαχτυλίδι! Το δαχτυλίδι μικραίνει με τον χρόνο.
1 = εναντίον υπολογιστή · 2 = δύο παίκτες · Πρώτος στους 5 γύρους
Π1: WASD + Space ορμή · Π2: βελάκια + Enter ορμή
"""

K = pygame
CX, CY = W // 2, H // 2 + 20


class Wrestler:
    def __init__(self, x, y, col, keys):
        self.x, self.y = x, y
        self.vx = self.vy = 0.0
        self.col = col
        self.keys = keys
        self.dash = 0
        self.cd = 0
        self.r = 34
        self.out = False


class Sumo(App):
    title = "Σούμο"
    key = "sumo"
    test_keys = [K.K_w, K.K_a, K.K_s, K.K_d, K.K_SPACE]

    def setup(self):
        self.mode = 1
        self.wins = [0, 0]
        self.new_round()

    def new_round(self):
        self.a = Wrestler(CX - 120, CY, (230, 80, 80), (K.K_w, K.K_s, K.K_a, K.K_d, K.K_SPACE))
        self.b = Wrestler(CX + 120, CY, (80, 140, 240), (K.K_UP, K.K_DOWN, K.K_LEFT, K.K_RIGHT, K.K_RETURN))
        self.ring = 230.0
        self.t = 0
        self.ready = 90
        self.end_t = 0

    def control(self, w, up, down, left, right, dash):
        acc = 0.45
        w.vx += (right - left) * acc
        w.vy += (down - up) * acc
        w.cd = max(0, w.cd - 1)
        if dash and w.cd == 0:
            d = math.hypot(w.vx, w.vy) or 1
            w.vx += w.vx / d * 9
            w.vy += w.vy / d * 9
            w.dash = 15
            w.cd = 70
            self.sfx.play("jump")

    def cpu(self, w, o):
        dx, dy = o.x - w.x, o.y - w.y
        # προσπάθησε να μπεις ανάμεσα στον αντίπαλο και το κέντρο
        tx, ty = o.x - (CX - o.x) * 0.3, o.y - (CY - o.y) * 0.3
        mdx, mdy = tx - w.x, ty - w.y
        edge = math.hypot(w.x - CX, w.y - CY) > self.ring - 70
        if edge:
            mdx, mdy = CX - w.x, CY - w.y
        dist = math.hypot(dx, dy)
        return (mdy < -8, mdy > 8, mdx < -8, mdx > 8, dist < 140 and not edge and random.random() < 0.08)

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_1, K.K_2):
                self.mode = 1 if self.pressed(K.K_1) else 2
                self.wins = [0, 0]
                self.new_round()
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        if self.ready:
            self.ready -= 1
            return
        if self.end_t:
            self.end_t -= 1
            for w in (self.a, self.b):
                w.x += w.vx
                w.y += w.vy
                w.vx *= 0.95
                w.vy *= 0.95
            if self.end_t == 0:
                if max(self.wins) >= 5:
                    self.state = "over"
                    if self.mode == 1 and self.wins[0] >= 5:
                        self.mine["wins"] = self.mine.get("wins", 0) + 1
                        self.save()
                else:
                    self.new_round()
            return
        self.t += 1
        if self.t > 600:
            self.ring = max(110, self.ring - 0.08)
        self.control(self.a, *(self.held(k) for k in self.a.keys))
        if self.mode == 2:
            self.control(self.b, *(self.held(k) for k in self.b.keys))
        else:
            self.control(self.b, *self.cpu(self.b, self.a))
        for w in (self.a, self.b):
            w.vx *= 0.9
            w.vy *= 0.9
            w.x += w.vx
            w.y += w.vy
            w.dash = max(0, w.dash - 1)
        a, b = self.a, self.b
        dx, dy = b.x - a.x, b.y - a.y
        d = math.hypot(dx, dy) or 1
        if d < a.r + b.r:
            nx, ny = dx / d, dy / d
            overlap = a.r + b.r - d
            a.x -= nx * overlap / 2
            a.y -= ny * overlap / 2
            b.x += nx * overlap / 2
            b.y += ny * overlap / 2
            rel = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
            if rel > 0:
                ma = 2.5 if a.dash else 1.0
                mb = 2.5 if b.dash else 1.0
                imp = 2 * rel / (ma + mb) * 1.1
                a.vx -= imp * mb * nx
                a.vy -= imp * mb * ny
                b.vx += imp * ma * nx
                b.vy += imp * ma * ny
                if rel > 4:
                    self.sfx.play("hit")
                    self.shake = int(min(10, rel))
                    self.burst((a.x + b.x) / 2, (a.y + b.y) / 2, (255, 255, 255), 8, 3)
        outs = [math.hypot(w.x - CX, w.y - CY) > self.ring for w in (a, b)]
        if any(outs):
            if all(outs):
                self.result = "Ισοπαλία!"
            else:
                winner = 1 if outs[0] else 0
                self.wins[winner] += 1
                self.result = ("Κόκκινος" if winner == 0 else ("Υπολογιστής" if self.mode == 1 else "Μπλε")) + " κερδίζει τον γύρο!"
            self.end_t = 100
            self.sfx.play("boom")
            self.flash = 6

    def draw(self):
        c = self.canvas
        c.fill((60, 40, 30))
        for i in range(0, W, 40):
            pygame.draw.rect(c, (70, 48, 36), (i, 0, 20, H))
        pygame.draw.circle(c, (210, 180, 120), (CX, CY), 260)
        pygame.draw.circle(c, (230, 205, 150), (CX, CY), int(self.ring))
        pygame.draw.circle(c, (250, 250, 240), (CX, CY), int(self.ring), 6)
        pygame.draw.line(c, (120, 90, 60), (CX - 40, CY - 30), (CX - 40, CY + 30), 4)
        pygame.draw.line(c, (120, 90, 60), (CX + 40, CY - 30), (CX + 40, CY + 30), 4)
        for w in (self.a, self.b):
            pygame.draw.ellipse(c, (0, 0, 0), (w.x - w.r, w.y + w.r * 0.6, w.r * 2, w.r * 0.6))
            pygame.draw.circle(c, (255, 205, 170), (w.x, w.y), w.r)
            pygame.draw.circle(c, (230, 180, 150), (w.x, w.y), w.r, 3)
            pygame.draw.rect(c, w.col, (w.x - w.r + 4, w.y + 4, w.r * 2 - 8, 14), border_radius=6)
            pygame.draw.circle(c, (30, 30, 30), (w.x, w.y - w.r + 6), 9)
            o = self.b if w is self.a else self.a
            ang = math.atan2(o.y - w.y, o.x - w.x)
            for s in (-0.4, 0.4):
                ex, ey = w.x + math.cos(ang + s) * 14, w.y - 8 + math.sin(ang + s) * 8
                pygame.draw.circle(c, (0, 0, 0), (ex, ey), 3)
            if w.dash:
                pygame.draw.circle(c, (255, 255, 255), (w.x, w.y), w.r + 6, 3)
            if w.cd == 0:
                pygame.draw.circle(c, (255, 230, 90), (w.x, w.y - w.r - 12), 5)
        self.draw_fx()
        self.text(f"Κόκκινος {self.wins[0]}", 20, 12, 30, (230, 80, 80))
        self.text(f"{self.wins[1]} {'Υπολογιστής' if self.mode == 1 else 'Μπλε'}", W - 20, 12, 30, (80, 140, 240), "right")
        if self.ready and self.state == "play":
            self.text("ΕΤΟΙΜΟΙ..." if self.ready > 30 else "ΣΠΡΩΞΕ!", W // 2, 70, 40, (255, 255, 255), "center")
        if self.end_t:
            self.text(self.result, W // 2, 70, 34, (255, 230, 90), "center")
        if self.state == "menu":
            self.menu_overlay("ΣΟΥΜΟ", ["1 = εναντίον υπολογιστή · 2 = δύο παίκτες", "Π1: WASD + SPACE ορμή",
                                       "Π2: βελάκια + ENTER ορμή", "Σπρώξε τον αντίπαλο έξω από τον κύκλο!",
                                       f"Νίκες σου: {self.mine.get('wins', 0)}"], (255, 200, 150))
        elif self.state == "over":
            w = "ΚΟΚΚΙΝΟΣ" if self.wins[0] > self.wins[1] else ("ΥΠΟΛΟΓΙΣΤΗΣ" if self.mode == 1 else "ΜΠΛΕ")
            self.menu_overlay(f"ΠΡΩΤΑΘΛΗΤΗΣ: {w}!", [f"{self.wins[0]} – {self.wins[1]}", "SPACE μενού"])


if __name__ == "__main__":
    Sumo().run()
