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

"""ΜΗΧΑΝΗ ΣΤΟΥΣ ΛΟΦΟΥΣ — ανέβα λόφους, κάνε τούμπες στον αέρα, μην ξεμείνεις από βενζίνη!
→ γκάζι · ← φρένο/όπισθεν · ↑/↓ γέρνεις μπρος-πίσω (και τούμπες στον αέρα)
Προσγειώσου με τις ρόδες κάτω, αλλιώς πέφτεις! Κάθε τούμπα = +100
"""

K = pygame
STEP = 10
LENGTH = 40000


def make_terrain(seed):
    rnd = random.Random(seed)
    h = []
    y = 380.0
    phase = [rnd.uniform(0, 6) for _ in range(3)]
    for i in range(LENGTH // STEP):
        x = i * STEP
        amp = min(1.0, x / 15000)
        y = 380 + math.sin(x / 400 + phase[0]) * (30 + 60 * amp) + math.sin(x / 170 + phase[1]) * (8 + 18 * amp) \
            + math.sin(x / 1100 + phase[2]) * 50 * amp
        h.append(y)
    # ράμπες για τούμπες
    for k in range(25):
        x0 = rnd.randint(80 + k * 150, 110 + k * 150) * STEP // 10 * 10
        i0 = x0 // STEP
        for j in range(14):
            if i0 + j < len(h):
                h[i0 + j] -= j * 5
    return h


class Moto(App):
    title = "Μηχανή στους Λόφους"
    key = "moto"
    test_keys = [K.K_RIGHT, K.K_UP, K.K_DOWN]

    def setup(self):
        self.reset()

    def reset(self):
        self.h = make_terrain(random.randint(0, 9999))
        self.x, self.y = 200.0, 300.0
        self.vx = self.vy = 0.0
        self.ang = 0.0
        self.av = 0.0
        self.ground = False
        self.fuel = 100.0
        self.flip = 0.0
        self.flips = 0
        self.score = 0
        self.coins = []
        self.cans = []
        for x in range(800, LENGTH - 400, 260):
            if random.random() < 0.5:
                for k in range(4):
                    self.coins.append([x + k * 30, self.gy(x + k * 30) - 60])
        for x in range(1500, LENGTH - 400, 1500):
            self.cans.append([x, self.gy(x) - 40])
        self.air_t = 0
        self.why = ""

    def gy(self, x):
        i = int(x // STEP)
        if i < 0 or i >= len(self.h) - 1:
            return 380
        t = (x - i * STEP) / STEP
        return lerp(self.h[i], self.h[i + 1], t)

    def slope(self, x):
        return math.atan2(self.gy(x + 15) - self.gy(x - 15), 30)

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.over_t > 40):
                self.reset()
                self.state = "play"
            return
        gas = self.held(K.K_RIGHT, K.K_d) and self.fuel > 0
        brake = self.held(K.K_LEFT, K.K_a)
        lean = self.held(K.K_DOWN, K.K_s) - self.held(K.K_UP, K.K_w)
        g = self.gy(self.x)
        sl = self.slope(self.x)
        if self.ground:
            fx, fy = math.cos(sl), math.sin(sl)
            s = self.vx * fx + self.vy * fy
            s += 0.27 * gas - (0.3 if brake and s > 0 else 0.1 if brake else 0)
            s += 0.35 * fy                       # βαρύτητα στην κατηφόρα/ανηφόρα
            s *= 0.992
            s = clamp(s, -4, 16)
            self.vx, self.vy = fx * s, fy * s
            self.ang += ((sl - self.ang + math.pi) % math.tau - math.pi) * 0.3
            self.av = 0
            if gas:
                self.fuel -= 0.045
        else:
            self.vy += 0.42
            self.av = clamp(self.av + lean * 0.012, -0.16, 0.16) * 0.985
            self.ang += self.av
            self.flip += self.av
            self.air_t += 1
        self.x += self.vx
        self.y += self.vy
        g = self.gy(self.x)
        if self.y >= g - 16:
            if not self.ground:
                diff = abs((self.ang - self.slope(self.x) + math.pi) % math.tau - math.pi)
                if diff > 1.0 and self.air_t > 8:
                    self.crash("Έπεσες με το κεφάλι!")
                    return
                n = int(abs(self.flip) / (math.tau * 0.9))
                if n:
                    self.flips += n
                    self.score += 100 * n
                    self.float_text(self.x, self.y - 70, f"{n} ΤΟΥΜΠΑ! +{100 * n}" if n == 1 else f"{n} ΤΟΥΜΠΕΣ! +{100 * n}", (255, 230, 90), 30)
                    self.sfx.play("level")
                elif self.air_t > 40:
                    self.score += 20
                    self.float_text(self.x, self.y - 60, "ΠΤΗΣΗ +20", (200, 230, 255))
                if self.air_t > 10:
                    self.sfx.play("hit")
                    self.burst(self.x, g, (150, 120, 80), 8, 3)
                self.flip = 0
                self.air_t = 0
            self.y = g - 16
            self.ground = True
        elif self.y < g - 22:
            self.ground = False
        # κεφάλι στο έδαφος;
        hx = self.x + math.sin(self.ang) * 30
        hy = self.y - math.cos(self.ang) * 30
        if hy > self.gy(hx) - 4:
            self.crash("Χτύπησες το κεφάλι!")
            return
        for cn in self.coins:
            if abs(cn[0] - self.x) < 24 and abs(cn[1] - self.y) < 40:
                cn[0] = -999
                self.score += 10
                self.sfx.play("coin")
        for cn in self.cans:
            if abs(cn[0] - self.x) < 30 and abs(cn[1] - self.y) < 160:
                cn[0] = -999
                self.fuel = 100
                self.float_text(self.x, self.y - 60, "ΒΕΝΖΙΝΗ!", (255, 120, 80))
                self.sfx.play("power")
        if self.fuel <= 0 and abs(self.vx) < 0.2 and self.ground:
            self.crash("Τελείωσε η βενζίνη!")
        if self.x > LENGTH - 300:
            self.score += 2000
            self.crash("ΕΦΤΑΣΕΣ ΣΤΟ ΤΕΡΜΑ! +2000")

    def crash(self, why):
        self.why = why
        self.state = "over"
        self.over_t = self.frame
        if "ΤΕΡΜΑ" not in why:
            self.shake = 12
            self.sfx.play("boom")
            self.burst(self.x, self.y, (255, 150, 60), 30, 6)
        self.total = self.score + int(self.x / 10)
        self.new_best = self.record(self.total)

    def draw(self):
        c = self.canvas
        camx = self.x - 300
        camy = clamp(self.y - 300, -400, 100)
        prog = self.x / LENGTH
        sky = mix((120, 190, 255), (255, 150, 100), prog)
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix(sky, (255, 240, 210), i / H), (0, i, W, 10))
        for k in range(6):
            mx = (k * 330 - camx * 0.2) % (6 * 330) - 200
            pygame.draw.polygon(c, mix(sky, (60, 70, 110), 0.4), [(mx, 420 - camy * 0.2), (mx + 180, 180 - camy * 0.2), (mx + 360, 420 - camy * 0.2)])
        pts = [(0, H)]
        for sx in range(0, W + STEP, STEP):
            pts.append((sx, self.gy(camx + sx) - camy))
        pts.append((W, H))
        pygame.draw.polygon(c, (120, 85, 55), pts)
        pygame.draw.lines(c, (80, 170, 70), False, pts[1:-1], 8)
        for cx_, cy_ in self.coins:
            if camx - 20 < cx_ < camx + W + 20:
                w = abs(math.sin(self.frame / 8 + cx_)) * 14 + 3
                pygame.draw.ellipse(c, (255, 210, 50), (cx_ - camx - w / 2, cy_ - camy - 10, w, 20))
        for cx_, cy_ in self.cans:
            if camx - 30 < cx_ < camx + W + 30:
                pygame.draw.rect(c, (220, 50, 40), (cx_ - camx - 12, cy_ - camy - 18, 24, 32), border_radius=4)
                self.text("B", cx_ - camx, cy_ - camy - 2, 16, (255, 255, 255), "center")
        fx_ = LENGTH - 300 - camx
        if fx_ < W + 50:
            for k in range(10):
                pygame.draw.rect(c, (0, 0, 0) if k % 2 else (255, 255, 255), (fx_, self.gy(LENGTH - 300) - camy - 200 + k * 20, 20, 20))
        if self.state != "over" or "ΤΕΡΜΑ" in self.why:
            self.draw_bike(self.x - camx, self.y - camy)
        self.draw_fx(camx, camy)
        self.text(f"{int(self.x / 10)} μ", 16, 10, 32)
        self.text(f"Πόντοι {self.score}   Τούμπες {self.flips}", 16, 48, 20, (255, 255, 255))
        self.text("ΒΕΝΖΙΝΗ", W - 220, 14, 18, (255, 255, 255))
        pygame.draw.rect(c, (40, 20, 20), (W - 220, 38, 200, 14), border_radius=7)
        pygame.draw.rect(c, mix((255, 60, 40), (80, 220, 80), self.fuel / 100), (W - 220, 38, 2 * max(0, self.fuel), 14), border_radius=7)
        pygame.draw.rect(c, (0, 0, 0), (W // 2 - 150, 16, 300, 6))
        pygame.draw.rect(c, (255, 230, 90), (W // 2 - 150, 16, 300 * prog, 6))
        if self.state == "menu":
            self.menu_overlay("ΜΗΧΑΝΗ ΣΤΟΥΣ ΛΟΦΟΥΣ", ["→ γκάζι · ← φρένο", "↑/↓ γέρνεις · στον αέρα κάνεις ΤΟΥΜΠΕΣ",
                                                    "Προσγειώσου με τις ρόδες κάτω!", "Μάζεψε κόκκινα δοχεία βενζίνης",
                                                    f"Ρεκόρ: {self.best()}"], (255, 160, 80))
        elif self.state == "over":
            self.menu_overlay(self.why, [f"Απόσταση {int(self.x / 10)} μ + πόντοι {self.score}",
                                         f"Σύνολο: {self.total}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"], (255, 200, 100))

    def draw_bike(self, x, y):
        c = self.canvas
        ca, sa = math.cos(self.ang), math.sin(self.ang)

        def P(dx, dy):
            return (x + dx * ca - dy * sa, y + dx * sa + dy * ca)
        spin = self.frame * self.vx * 0.05
        for wx in (-20, 20):
            cx, cy = P(wx, 0)
            pygame.draw.circle(c, (25, 25, 25), (cx, cy), 14)
            pygame.draw.circle(c, (180, 180, 190), (cx, cy), 6)
            pygame.draw.line(c, (120, 120, 130), (cx, cy), (cx + math.cos(spin) * 12, cy + math.sin(spin) * 12), 2)
        pygame.draw.polygon(c, (230, 60, 40), [P(-22, -8), P(18, -8), P(24, -18), P(-10, -20)])
        pygame.draw.line(c, (60, 60, 70), P(20, 0), P(16, -22), 4)
        pygame.draw.line(c, (40, 60, 160), P(-4, -18), P(2, -38), 8)
        pygame.draw.line(c, (40, 60, 160), P(2, -32), P(16, -24), 5)
        hx, hy = P(4, -46)
        pygame.draw.circle(c, (250, 250, 250), (hx, hy), 10)
        pygame.draw.circle(c, (230, 60, 40), (hx, hy), 10, 3)


if __name__ == "__main__":
    Moto().run()
