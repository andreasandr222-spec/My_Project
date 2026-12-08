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

"""ΠΙΛΟΤΟΣ — προσγείωσε το αεροπλάνο απαλά στον διάδρομο! 8 αεροδρόμια.
↑/↓ ρύθμιση ανόδου/καθόδου · ←/→ γκάζι (πιο αργά / πιο γρήγορα)
Για καλή προσγείωση: πάνω στον διάδρομο, αργή κάθοδος, χαμηλή ταχύτητα, οριζόντια μύτη.
"""

K = pygame
GROUND = H - 70
# (όνομα, αρχή διαδρόμου, μήκος, άνεμος, βουνά [(x, ύψος)], νύχτα)
AIRPORTS = [
    ("Αθήνα", 2600, 900, 0.0, [], False),
    ("Κέρκυρα", 2400, 700, 0.0, [(1400, 160)], False),
    ("Ηράκλειο", 2800, 650, -0.02, [(1200, 200), (1900, 140)], False),
    ("Ρόδος", 2500, 600, 0.02, [(1500, 260)], True),
    ("Σαντορίνη", 2600, 520, -0.03, [(1300, 220), (2100, 280)], False),
    ("Μύκονος", 2700, 480, 0.03, [(1700, 300)], True),
    ("Σκιάθος", 2700, 440, -0.04, [(1200, 250), (1800, 290), (2300, 200)], False),
    ("Νησί των Ανέμων", 3000, 420, 0.05, [(1400, 290), (2000, 240)], True),
]


class Pilot(App):
    title = "Πιλότος"
    key = "pilot"
    test_keys = [K.K_UP, K.K_DOWN, K.K_LEFT]

    def setup(self):
        self.lvl = 0
        self.load()

    def load(self):
        name, rx, rl, wind, mts, night = AIRPORTS[self.lvl]
        self.name, self.rx, self.rl, self.wind, self.mts, self.night = name, rx, rl, wind, mts, night
        self.x, self.y = 0.0, 90.0
        self.speed = 6.0
        self.throttle = 0.6
        self.pitch = 0.0
        self.vy = 0.0
        self.phase = "fly"
        self.msg = ""
        self.gusts = 0.0
        self.trail = []

    def ground_y(self, x):
        y = GROUND
        for mx, mh in self.mts:
            d = abs(x - mx)
            if d < 260:
                y = min(y, GROUND - mh * (1 - d / 260))
        return y

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.lvl = min(self.mine.get("unlocked", 0), len(AIRPORTS) - 1)
                self.load()
                self.state = "play"
            return
        if self.state == "won":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        if self.phase in ("crash", "landed"):
            if self.phase == "landed" and self.speed > 0:
                self.speed = max(0, self.speed - 0.06)
                self.x += self.speed
            if self.pressed(K.K_SPACE, K.K_RETURN):
                if self.phase == "landed":
                    if self.lvl + 1 >= len(AIRPORTS):
                        self.state = "won"
                    else:
                        self.lvl += 1
                        self.load()
                else:
                    self.load()
            return
        self.pitch = clamp(self.pitch + (self.held(K.K_UP, K.K_w) - self.held(K.K_DOWN, K.K_s)) * 0.012, -0.45, 0.35) * 0.995
        self.throttle = clamp(self.throttle + (self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)) * 0.01, 0.0, 1.0)
        target = 3.0 + self.throttle * 6.0
        self.speed += (target - self.speed) * 0.02 - self.pitch * 0.02
        self.gusts = self.gusts * 0.98 + random.uniform(-1, 1) * abs(self.wind) * 0.4
        lift = (self.speed - 4.2) * 0.12
        self.vy = -math.sin(self.pitch) * self.speed - lift + 0.5 + self.gusts
        self.vy = clamp(self.vy, -4, 5)
        self.x += self.speed + self.wind * 20
        self.y += self.vy
        self.y = max(30, self.y)
        self.trail = (self.trail + [(self.x, self.y)])[-40:]
        gy = self.ground_y(self.x)
        if self.y >= gy - 12:
            on_runway = self.rx <= self.x <= self.rx + self.rl and gy == GROUND
            if not on_runway:
                self.crash("Έπεσες έξω από τον διάδρομο!" if gy == GROUND else "Χτύπησες στο βουνό!")
            elif self.vy > 2.2:
                self.crash("Πολύ απότομη κάθοδος!")
            elif self.speed > 7.5:
                self.crash("Πολύ μεγάλη ταχύτητα!")
            elif self.pitch < -0.12:
                self.crash("Η μύτη ήταν πολύ κάτω!")
            else:
                self.y = GROUND - 12
                left = self.rx + self.rl - self.x
                need = self.speed ** 2 / (2 * 0.06)
                if need > left:
                    self.crash("Δεν πρόλαβες να φρενάρεις!")
                    return
                self.phase = "landed"
                soft = 1 - self.vy / 2.2
                stars = 3 if soft > 0.6 and self.x < self.rx + self.rl * 0.35 else 2 if soft > 0.3 else 1
                self.stars = stars
                k = f"s{self.lvl}"
                self.mine[k] = max(self.mine.get(k, 0), stars)
                self.mine["unlocked"] = max(self.mine.get("unlocked", 0), self.lvl + 1)
                self.save()
                self.sfx.play("level")
        elif self.x > self.rx + self.rl + 200:
            self.crash("Πέρασες το αεροδρόμιο!")

    def crash(self, why):
        self.phase = "crash"
        self.msg = why
        self.shake = 14
        self.sfx.play("boom")
        self.crash_pos = (self.x, self.y)

    def star(self, x, y, r, col):
        pts = [(x + math.cos(k * math.pi / 5 - math.pi / 2) * (r if k % 2 == 0 else r * 0.45),
                y + math.sin(k * math.pi / 5 - math.pi / 2) * (r if k % 2 == 0 else r * 0.45)) for k in range(10)]
        pygame.draw.polygon(self.canvas, col, pts)

    def draw(self):
        c = self.canvas
        camx = self.x - 260
        top, bot = ((10, 15, 40), (40, 40, 90)) if self.night else ((110, 180, 250), (230, 240, 255))
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix(top, bot, i / H), (0, i, W, 10))
        if self.night:
            rnd = random.Random(1)
            for _ in range(60):
                pygame.draw.circle(c, (255, 255, 230), ((rnd.randint(0, 3000) - camx * 0.1) % W, rnd.randint(0, 300)), 1)
        for k in range(8):
            x = (k * 420 - camx * 0.3) % 3360 - 200
            for dx, r in ((0, 24), (30, 32), (64, 22)):
                pygame.draw.circle(c, mix(bot, (255, 255, 255), 0.5), (x + dx, 90 + (k % 3) * 50), r)
        pygame.draw.rect(c, (60, 140, 220) if not self.night else (20, 40, 80), (0, GROUND, W, H - GROUND))
        land_l, land_r = self.rx - 500 - camx, self.rx + self.rl + 400 - camx
        pygame.draw.rect(c, (110, 160, 80) if not self.night else (40, 60, 40), (land_l, GROUND, land_r - land_l, H - GROUND))
        for mx, mh in self.mts:
            pygame.draw.polygon(c, (110, 100, 90) if not self.night else (50, 45, 50),
                                [(mx - 260 - camx, GROUND), (mx - camx, GROUND - mh), (mx + 260 - camx, GROUND)])
            pygame.draw.polygon(c, (240, 240, 240), [(mx - 50 - camx, GROUND - mh * 0.8), (mx - camx, GROUND - mh), (mx + 50 - camx, GROUND - mh * 0.8)])
        rx = self.rx - camx
        pygame.draw.rect(c, (60, 60, 65), (rx, GROUND - 6, self.rl, 16))
        for k in range(0, self.rl, 60):
            pygame.draw.rect(c, (240, 240, 240), (rx + k + 10, GROUND + 1, 30, 3))
        for k in range(0, self.rl + 1, 40):
            col = (255, 220, 90) if (self.frame // 10 + k // 40) % 6 == 0 else (200, 160, 60)
            pygame.draw.circle(c, col, (rx + k, GROUND - 7), 3)
        pygame.draw.rect(c, (200, 200, 210), (rx + self.rl + 40, GROUND - 90, 40, 90))
        pygame.draw.rect(c, (120, 200, 255), (rx + self.rl + 34, GROUND - 110, 52, 24))
        if self.wind:
            self.text(("→" if self.wind > 0 else "←") + " Άνεμος", W - 16, 70, 20, (255, 255, 255), "right")
        # τροχιά-βοήθεια: πού θα ακουμπήσεις αν δεν αλλάξεις τίποτα
        if self.phase == "fly" and self.state == "play":
            px, py = self.x, self.y
            for k in range(60):
                px += self.speed + self.wind * 20
                py += self.vy
                if py >= self.ground_y(px) - 12:
                    ok = self.rx <= px <= self.rx + self.rl
                    pygame.draw.circle(c, (90, 230, 120) if ok else (255, 90, 90), (px - camx, GROUND - 4), 8, 3)
                    break
                if k % 4 == 0:
                    pygame.draw.circle(c, (255, 255, 255), (px - camx, py), 2)
        if self.phase != "crash":
            self.draw_plane(self.x - camx, self.y)
        else:
            if self.frame % 4 == 0:
                self.burst(self.crash_pos[0] - camx, self.crash_pos[1], (255, 140, 40), 3, 3, 30, 6, -0.05)
        self.draw_fx()
        self.text(f"{self.lvl + 1}. {self.name}", 16, 10, 24)
        self.text(f"Ταχύτητα {self.speed * 30:.0f}", 16, 42, 20, (255, 120, 120) if self.speed > 7.5 else (255, 255, 255))
        self.text(f"Κάθοδος {max(0, self.vy):.1f}", 16, 66, 20, (255, 120, 120) if self.vy > 2.2 else (255, 255, 255))
        self.text("ΓΚΑΖΙ", W - 220, 10, 18)
        pygame.draw.rect(c, (30, 30, 40), (W - 220, 34, 200, 12), border_radius=6)
        pygame.draw.rect(c, (255, 200, 80), (W - 220, 34, 200 * self.throttle, 12), border_radius=6)
        if self.phase == "crash":
            self.panel((W // 2 - 260, 130, 520, 110), (0, 0, 0), 200, (255, 100, 100))
            self.text(self.msg, W // 2, 165, 28, (255, 120, 120), "center")
            self.text("SPACE ξανά", W // 2, 210, 20, (255, 255, 255), "center")
        elif self.phase == "landed":
            self.panel((W // 2 - 260, 120, 520, 130), (0, 0, 0), 200, (120, 255, 140))
            self.text("ΤΕΛΕΙΑ ΠΡΟΣΓΕΙΩΣΗ!" if self.stars == 3 else "ΠΡΟΣΓΕΙΩΘΗΚΕΣ!", W // 2, 150, 30, (120, 255, 140), "center")
            for i in range(3):
                self.star(W // 2 - 50 + i * 50, 192, 16, (255, 220, 60) if i < self.stars else (90, 90, 90))
            self.text("SPACE επόμενο αεροδρόμιο", W // 2, 228, 18, (255, 255, 255), "center")
        if self.state == "menu":
            self.menu_overlay("ΠΙΛΟΤΟΣ", ["↑/↓ άνοδος-κάθοδος · ←/→ γκάζι", "Στόχος: ο γκρι διάδρομος. Ο κύκλος δείχνει πού θα ακουμπήσεις",
                                         "Πράσινος κύκλος = θα πέσεις στον διάδρομο", "Κατέβα αργά, με λίγη ταχύτητα!",
                                         f"Αεροδρόμια: {self.mine.get('unlocked', 0)}/{len(AIRPORTS)} · SPACE"], (120, 200, 255))
        elif self.state == "won":
            self.menu_overlay("ΚΑΠΕΤΑΝΙΟΣ!", ["Προσγειώθηκες σε όλα τα αεροδρόμια!", "SPACE μενού"])

    def draw_plane(self, x, y):
        s = pygame.Surface((90, 40), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (245, 245, 250), (5, 14, 80, 16))
        pygame.draw.polygon(s, (60, 110, 220), [(8, 22), (0, 4), (16, 4), (24, 18)])
        pygame.draw.polygon(s, (200, 205, 215), [(35, 22), (55, 22), (40, 36)])
        for k in range(5):
            pygame.draw.circle(s, (70, 120, 200), (34 + k * 9, 19), 2)
        pygame.draw.ellipse(s, (60, 110, 220), (72, 16, 12, 8))
        if self.y > GROUND - 120:
            pygame.draw.line(s, (40, 40, 40), (40, 30), (40, 38), 2)
            pygame.draw.circle(s, (30, 30, 30), (40, 38), 3)
        rot = pygame.transform.rotate(s, math.degrees(self.pitch))
        self.canvas.blit(rot, rot.get_rect(center=(x, y)))


if __name__ == "__main__":
    Pilot().run()
