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

"""ΒΑΣΙΛΙΑΣ ΤΟΥ DRIFT — 3 γύροι στην πίστα. Κάνε drift στις στροφές για πόντους!
↑ γκάζι · ↓ φρένο/όπισθεν · ←/→ τιμόνι · Space χειρόφρενο (για drift)
"""

K = pygame
TRACKS = [
    ("Ηλιόλουστη Πίστα", [(400, 400), (1300, 300), (2000, 450), (2150, 900), (1800, 1300), (1200, 1150), (700, 1350), (300, 1000)],
     (90, 160, 80)),
    ("Ερημικό Φίδι", [(300, 300), (1000, 250), (1150, 700), (1600, 350), (2200, 500), (2100, 1250), (1400, 1350), (1100, 950),
                      (600, 1350), (250, 900)], (215, 180, 120)),
    ("Χιονισμένη Νύχτα", [(500, 300), (1900, 300), (2200, 700), (1500, 800), (2100, 1100), (1900, 1400), (500, 1400), (250, 850)],
     (220, 230, 245)),
]
ROAD = 130
LAPS = 3


def smooth(points, n=10):
    out = []
    m = len(points)
    for i in range(m):
        p0, p1, p2, p3 = points[i - 1], points[i], points[(i + 1) % m], points[(i + 2) % m]
        for k in range(n):
            t = k / n
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 +
                                    (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    return out


def seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    t = clamp(((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1), 0, 1)
    return math.hypot(px - ax - dx * t, py - ay - dy * t)


class Drift(App):
    title = "Βασιλιάς του Drift"
    key = "drift"
    test_keys = [K.K_UP, K.K_LEFT, K.K_RIGHT, K.K_SPACE]

    def setup(self):
        self.track_i = 0
        self.build()

    def build(self):
        name, pts, grass = TRACKS[self.track_i]
        self.name, self.grass = name, grass
        self.path = smooth(pts)
        self.surf = pygame.Surface((2400, 1700))
        self.surf.fill(grass)
        rnd = random.Random(self.track_i)
        for _ in range(250):
            pygame.draw.circle(self.surf, mix(grass, (0, 0, 0), 0.1), (rnd.randint(0, 2400), rnd.randint(0, 1700)), rnd.randint(4, 16))
        n = len(self.path)
        for i in range(n):
            a, b = self.path[i], self.path[(i + 1) % n]
            pygame.draw.line(self.surf, (240, 240, 240), a, b, ROAD + 16)
            pygame.draw.circle(self.surf, (240, 240, 240), a, (ROAD + 16) // 2)
        for i in range(n):
            a, b = self.path[i], self.path[(i + 1) % n]
            pygame.draw.line(self.surf, (230, 50, 50) if (i // 2) % 2 else (240, 240, 240), a, b, ROAD + 16)
        for i in range(n):
            a, b = self.path[i], self.path[(i + 1) % n]
            pygame.draw.line(self.surf, (70, 70, 78), a, b, ROAD)
            pygame.draw.circle(self.surf, (70, 70, 78), a, ROAD // 2)
        a, b = self.path[0], self.path[1]
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        for k in range(-3, 4):
            for j in range(2):
                col = (255, 255, 255) if (k + j) % 2 else (20, 20, 20)
                cx = a[0] + math.cos(ang + math.pi / 2) * k * 18 + math.cos(ang) * j * 18
                cy = a[1] + math.sin(ang + math.pi / 2) * k * 18 + math.sin(ang) * j * 18
                pygame.draw.rect(self.surf, col, (cx - 9, cy - 9, 18, 18))
        self.skid = pygame.Surface((2400, 1700), pygame.SRCALPHA)
        self.reset()

    def reset(self):
        a, b = self.path[0], self.path[1]
        self.x, self.y = a[0] - (b[0] - a[0]) * 2, a[1] - (b[1] - a[1]) * 2
        self.ang = math.atan2(b[1] - a[1], b[0] - a[0])
        self.vx = self.vy = 0.0
        self.next_cp = 1
        self.lap = 0
        self.time = 0
        self.lap_time = 0
        self.laps = []
        self.drift = 0.0
        self.drift_total = 0
        self.countdown = 180
        self.skid.fill((0, 0, 0, 0))

    def nearest(self):
        best, bi = 1e9, 0
        n = len(self.path)
        for i in range(n):
            d = seg_dist(self.x, self.y, self.path[i], self.path[(i + 1) % n])
            if d < best:
                best, bi = d, i
        return best, bi

    def update(self):
        if self.state == "menu":
            for k in range(len(TRACKS)):
                if self.pressed(getattr(K, f"K_{k + 1}")):
                    self.track_i = k
                    self.build()
                    self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN) and self.frame - self.over_t > 30:
                self.state = "menu"
            return
        if self.countdown:
            self.countdown -= 1
            if self.countdown % 60 == 0:
                self.sfx.play("click" if self.countdown else "power")
            return
        self.time += 1
        self.lap_time += 1
        dist, seg = self.nearest()
        off = dist > ROAD / 2
        gas = self.held(K.K_UP, K.K_w)
        brake = self.held(K.K_DOWN, K.K_s)
        hand = self.held(K.K_SPACE)
        fx, fy = math.cos(self.ang), math.sin(self.ang)
        fwd = self.vx * fx + self.vy * fy
        steer = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        turn = steer * 0.055 * clamp(abs(fwd) / 5, 0, 1) * (1 if fwd >= 0 else -1)
        if hand:
            turn *= 1.5
        self.ang += turn
        # η ταχύτητα μένει στον κόσμο· την αναλύουμε στη ΝΕΑ κατεύθυνση
        fx, fy = math.cos(self.ang), math.sin(self.ang)
        speed = self.vx * fx + self.vy * fy
        side = -self.vx * fy + self.vy * fx
        if gas:
            speed += 0.32
        if brake:
            speed -= 0.4 if speed > 0 else 0.15
        speed *= 0.985 if not off else 0.94
        if hand:
            speed *= 0.985
        speed = clamp(speed, -4, 11)
        grip = 0.06 if hand else (0.25 if not off else 0.5)
        side *= 1 - grip
        self.vx = fx * speed - fy * side
        self.vy = fy * speed + fx * side
        self.x = clamp(self.x + self.vx, 20, 2380)
        self.y = clamp(self.y + self.vy, 20, 1680)
        sliding = abs(side) > 1.2 and abs(speed) > 4 and not off
        if sliding:
            self.drift += abs(side) * 0.6
            for s in (-1, 1):
                rx = self.x - fx * 14 + -fy * 9 * s
                ry = self.y - fy * 14 + fx * 9 * s
                pygame.draw.circle(self.skid, (20, 20, 20, 90), (rx, ry), 4)
            if self.frame % 4 == 0:
                self.burst(self.x - fx * 18, self.y - fy * 18, (200, 200, 200), 1, 1, 25, 7)
        elif self.drift > 0:
            pts = int(self.drift)
            if pts > 20:
                self.drift_total += pts
                self.float_text(self.x, self.y - 40, f"DRIFT +{pts}", (255, 230, 90), 26)
                self.sfx.play("coin")
            self.drift = 0
        # σημεία ελέγχου
        n = len(self.path)
        cp = self.next_cp * (n // 8)
        cx, cy = self.path[cp % n]
        if math.hypot(self.x - cx, self.y - cy) < ROAD:
            self.next_cp += 1
            if self.next_cp > 8:
                self.next_cp = 1
                self.lap += 1
                self.laps.append(self.lap_time)
                self.lap_time = 0
                self.sfx.play("level")
                if self.lap >= LAPS:
                    self.finish()

    def finish(self):
        self.state = "over"
        self.over_t = self.frame
        key = f"t{self.track_i}"
        best = self.mine.get(key)
        self.new_best = not best or self.time < best
        if self.new_best:
            self.mine[key] = self.time
        self.record(self.drift_total, f"d{self.track_i}")
        self.save()

    @staticmethod
    def fmt(t):
        return f"{t // 3600}:{t // 60 % 60:02d}.{t % 60 * 100 // 60:02d}"

    def draw(self):
        c = self.canvas
        camx = clamp(self.x - W / 2, 0, 2400 - W)
        camy = clamp(self.y - H / 2, 0, 1700 - H)
        c.blit(self.surf, (-camx, -camy))
        c.blit(self.skid, (-camx, -camy))
        n = len(self.path)
        cx, cy = self.path[(self.next_cp * (n // 8)) % n]
        if self.state == "play":
            pygame.draw.circle(c, (255, 230, 90), (cx - camx, cy - camy), 16 + math.sin(self.frame / 6) * 4, 3)
        car = pygame.Surface((44, 24), pygame.SRCALPHA)
        pygame.draw.rect(car, (230, 40, 60), (0, 2, 44, 20), border_radius=7)
        pygame.draw.rect(car, (40, 50, 70), (20, 5, 12, 14), border_radius=3)
        pygame.draw.rect(car, (255, 255, 255), (6, 10, 30, 4))
        for wx in (6, 30):
            pygame.draw.rect(car, (20, 20, 20), (wx, 0, 9, 4))
            pygame.draw.rect(car, (20, 20, 20), (wx, 20, 9, 4))
        pygame.draw.rect(car, (255, 255, 200), (40, 4, 4, 4))
        pygame.draw.rect(car, (255, 255, 200), (40, 16, 4, 4))
        rot = pygame.transform.rotate(car, -math.degrees(self.ang))
        c.blit(rot, rot.get_rect(center=(self.x - camx, self.y - camy)))
        self.draw_fx(camx, camy)
        if self.track_i == 2:
            dark = pygame.Surface((W, H), pygame.SRCALPHA)
            dark.fill((0, 0, 30, 120))
            c.blit(dark, (0, 0))
        self.text(self.name, 16, 10, 20, (255, 255, 255))
        self.text(f"Γύρος {min(LAPS, self.lap + 1)}/{LAPS}", 16, 36, 28)
        self.text(f"Χρόνος {self.fmt(self.time)}", W - 16, 10, 26, (255, 255, 255), "right")
        best = self.mine.get(f"t{self.track_i}")
        if best:
            self.text(f"Ρεκόρ {self.fmt(best)}", W - 16, 42, 20, (255, 220, 120), "right")
        self.text(f"Drift {self.drift_total}", 16, 72, 22, (255, 230, 90))
        sp = math.hypot(self.vx, self.vy) * 14
        self.text(f"{sp:.0f} χλμ/ω", W - 16, H - 40, 26, (200, 230, 255), "right")
        if self.drift > 20:
            self.text(f"DRIFT {int(self.drift)}", W // 2, 80, 34, (255, 230, 90), "center")
        if self.countdown and self.state == "play":
            self.text(str(self.countdown // 60 + 1), W // 2, H // 2 - 80, 90, (255, 230, 90), "center")
        if self.state == "menu":
            self.menu_overlay("ΒΑΣΙΛΙΑΣ ΤΟΥ DRIFT", ["↑ γκάζι · ↓ φρένο · ←/→ τιμόνι · SPACE χειρόφρενο",
                                                    "Πέρνα από τους κίτρινους κύκλους · 3 γύροι",
                                                    "Γλίστρα πλάγια στις στροφές για πόντους DRIFT",
                                                    "1 = Ηλιόλουστη   2 = Έρημος   3 = Χιόνι νύχτα"], (255, 120, 120))
        elif self.state == "over":
            self.menu_overlay("ΤΕΡΜΑΤΙΣΕΣ!", [f"Χρόνος: {self.fmt(self.time)}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                             "Γύροι: " + " · ".join(self.fmt(t) for t in self.laps), f"Πόντοι drift: {self.drift_total}",
                                             "SPACE μενού"])


if __name__ == "__main__":
    Drift().run()
