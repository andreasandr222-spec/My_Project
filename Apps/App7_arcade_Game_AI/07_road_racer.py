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

"""ΚΟΝΤΡΑ ΣΤΟΝ ΔΡΟΜΟ — οδήγα ανάμεσα στην κίνηση, πέρνα ξυστά για μπόνους!
←/→ τιμόνι · ↑ γκάζι · ↓ φρένο · Space νίτρο
"""

K = pygame
ROAD_L, ROAD_R = 230, 730
LANES = 4
LANE_W = (ROAD_R - ROAD_L) / LANES
ZONES = [
    ("Πόλη", (70, 70, 80), (60, 140, 60), (220, 220, 220)),
    ("Έρημος", (90, 80, 70), (220, 190, 120), (255, 240, 200)),
    ("Χιόνι", (80, 85, 100), (235, 240, 250), (200, 220, 255)),
    ("Νύχτα", (35, 35, 45), (20, 40, 30), (255, 230, 120)),
    ("Παραλία", (75, 75, 85), (240, 220, 160), (255, 255, 255)),
]
CAR_COLS = [(230, 60, 60), (60, 120, 230), (240, 200, 50), (90, 200, 90), (230, 130, 40), (180, 80, 220), (240, 240, 240)]


class Racer(App):
    title = "Κόντρα στον Δρόμο"
    key = "racer"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_SPACE]

    def setup(self):
        self.reset()

    def reset(self):
        self.x = W / 2
        self.vx = 0.0
        self.speed = 6.0
        self.dist = 0.0
        self.score = 0
        self.cars = []
        self.items = []
        self.spawn_t = 0
        self.lives = 3
        self.inv = 0
        self.nitro = 100.0
        self.boost = False
        self.scroll = 0.0
        self.spin = 0
        self.side_objs = [[random.choice((-1, 1)), random.uniform(0, H), random.random()] for _ in range(14)]

    def zone(self):
        return ZONES[int(self.dist // 3000) % len(ZONES)]

    def spawn(self):
        lane = random.randrange(LANES)
        x = ROAD_L + LANE_W * (lane + 0.5)
        if any(abs(c["x"] - x) < 20 and c["y"] < 120 for c in self.cars):
            return
        truck = random.random() < 0.18
        self.cars.append(dict(x=x, y=-120, sp=random.uniform(2.0, 4.5) if not truck else 2.0, truck=truck,
                              col=random.choice(CAR_COLS), lane=lane, passed=False, change=random.random() < 0.25 and self.dist > 2000,
                              t=random.randint(30, 120)))
        r = random.random()
        if r < 0.25:
            self.items.append(dict(k="coin", x=ROAD_L + LANE_W * (random.randrange(LANES) + 0.5), y=-60))
        elif r < 0.31:
            self.items.append(dict(k="nitro", x=ROAD_L + LANE_W * (random.randrange(LANES) + 0.5), y=-60))
        elif r < 0.36 and self.dist > 1500:
            self.items.append(dict(k="oil", x=ROAD_L + LANE_W * (random.randrange(LANES) + 0.5), y=-60))

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.reset()
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN) and self.frame - self.over_t > 40:
                self.reset()
                self.state = "play"
            return
        steer = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        if self.spin:
            self.spin -= 1
            steer = math.sin(self.spin / 3)
        self.vx += steer * 0.9
        self.vx *= 0.82
        self.x = clamp(self.x + self.vx, ROAD_L + 22, ROAD_R - 22)
        base = 9 + min(9, self.dist / 2500)
        target = base * (1.35 if self.held(K.K_UP, K.K_w) else 1.0) * (0.55 if self.held(K.K_DOWN, K.K_s) else 1.0)
        self.boost = self.held(K.K_SPACE) and self.nitro > 0
        if self.boost:
            target *= 1.8
            self.nitro -= 0.8
            if self.frame % 2 == 0:
                self.burst(self.x + random.uniform(-8, 8), H - 40, (120, 200, 255), 1, 2, 15, 5, 0.3)
        else:
            self.nitro = min(100, self.nitro + 0.05)
        self.speed += (target - self.speed) * 0.05
        self.dist += self.speed / 6
        self.scroll += self.speed
        self.score += int(self.speed / 4)
        self.inv = max(0, self.inv - 1)
        self.spawn_t -= self.speed
        if self.spawn_t <= 0:
            self.spawn()
            self.spawn_t = max(90, 300 - self.dist / 40)
        me = pygame.Rect(self.x - 20, H - 120, 40, 74)
        for c in self.cars:
            c["y"] += self.speed - c["sp"]
            if c["change"]:
                c["t"] -= 1
                if c["t"] <= 0:
                    c["lane"] = clamp(c["lane"] + random.choice((-1, 1)), 0, LANES - 1)
                    c["t"] = 200
                tx = ROAD_L + LANE_W * (c["lane"] + 0.5)
                c["x"] += clamp(tx - c["x"], -1.5, 1.5)
            h = 120 if c["truck"] else 74
            r = pygame.Rect(c["x"] - 21, c["y"] - h / 2, 42, h)
            if me.colliderect(r) and not self.inv:
                self.crash(c)
            elif not c["passed"] and c["y"] - h / 2 > me.bottom:
                c["passed"] = True
                gap = abs(c["x"] - self.x)
                if gap < 62:
                    self.score += 100
                    self.float_text(self.x, H - 150, "ΞΥΣΤΑ! +100", (255, 230, 90))
                    self.sfx.play("coin")
                    self.nitro = min(100, self.nitro + 8)
        self.cars = [c for c in self.cars if -200 < c["y"] < H + 200]
        for it in self.items:
            it["y"] += self.speed
            if me.inflate(10, 0).collidepoint(it["x"], it["y"]):
                it["y"] = H + 100
                if it["k"] == "coin":
                    self.score += 50
                    self.mine["coins"] = self.mine.get("coins", 0) + 1
                    self.sfx.play("coin")
                elif it["k"] == "nitro":
                    self.nitro = 100
                    self.float_text(self.x, H - 150, "ΝΙΤΡΟ!", (120, 200, 255))
                    self.sfx.play("power")
                elif it["k"] == "oil" and not self.inv:
                    self.spin = 60
                    self.sfx.play("hit")
        self.items = [i for i in self.items if i["y"] < H + 60]
        for o in self.side_objs:
            o[1] += self.speed
            if o[1] > H + 60:
                o[1] = -60
                o[2] = random.random()
        old = int((self.dist - self.speed / 6) // 3000)
        if int(self.dist // 3000) != old:
            self.float_text(W // 2, 160, self.zone()[0].upper(), (255, 255, 255), 44)
            self.sfx.play("level")

    def crash(self, c):
        self.lives -= 1
        self.inv = 100
        self.shake = 14
        self.flash = 6
        self.speed *= 0.4
        self.sfx.play("boom")
        self.burst(self.x, H - 100, (255, 140, 40), 30, 7)
        c["y"] = H + 300
        if self.lives <= 0:
            self.state = "over"
            self.over_t = self.frame
            self.new_best = self.record(self.score)
            self.sfx.play("lose")

    def draw_car(self, x, y, col, truck=False, me=False):
        c = self.canvas
        h = 120 if truck else 74
        top = y - h / 2
        pygame.draw.rect(c, (0, 0, 0), (x - 19, top + 6, 42, h), border_radius=10)
        pygame.draw.rect(c, col, (x - 21, top, 42, h), border_radius=10)
        if truck:
            pygame.draw.rect(c, mix(col, (255, 255, 255), 0.3), (x - 18, top + 30, 36, h - 36), border_radius=4)
            pygame.draw.rect(c, (40, 60, 80), (x - 16, top + 8, 32, 16), border_radius=4)
        else:
            win_y = top + (14 if me else h - 30)
            pygame.draw.rect(c, (40, 60, 80), (x - 16, top + 18, 32, 14), border_radius=4)
            pygame.draw.rect(c, (40, 60, 80), (x - 15, top + h - 22, 30, 10), border_radius=4)
            pygame.draw.rect(c, mix(col, (255, 255, 255), 0.35), (x - 4, top + 34, 8, 20), border_radius=3)
        for side in (-1, 1):
            pygame.draw.rect(c, (20, 20, 20), (x + side * 22 - 4, top + 10, 8, 16), border_radius=3)
            pygame.draw.rect(c, (20, 20, 20), (x + side * 22 - 4, top + h - 26, 8, 16), border_radius=3)
        if me:
            pygame.draw.circle(c, (255, 255, 200), (x - 13, top + 3), 4)
            pygame.draw.circle(c, (255, 255, 200), (x + 13, top + 3), 4)
        else:
            pygame.draw.circle(c, (255, 50, 50), (x - 13, top + h - 3), 4)
            pygame.draw.circle(c, (255, 50, 50), (x + 13, top + h - 3), 4)

    def draw(self):
        c = self.canvas
        name, road, grass, line = self.zone()
        c.fill(grass)
        for i in range(0, H + 40, 40):
            y = (i + self.scroll * 0.9) % (H + 40) - 40
            pygame.draw.rect(c, mix(grass, (0, 0, 0), 0.08), (0, y, ROAD_L - 30, 20))
            pygame.draw.rect(c, mix(grass, (0, 0, 0), 0.08), (ROAD_R + 30, y, W, 20))
        for side, y, t in self.side_objs:
            x = (ROAD_L - 100 - t * 100) if side < 0 else (ROAD_R + 100 + t * 100)
            if name in ("Πόλη", "Νύχτα"):
                pygame.draw.rect(c, mix((90, 90, 110), grass, 0.2), (x - 30, y - 30, 60, 60))
                pygame.draw.rect(c, (255, 230, 120) if name == "Νύχτα" else (150, 190, 230), (x - 20, y - 20, 12, 12))
            elif name == "Έρημος":
                pygame.draw.rect(c, (60, 150, 60), (x - 6, y - 30, 12, 50), border_radius=6)
                pygame.draw.rect(c, (60, 150, 60), (x - 20, y - 15, 12, 22), border_radius=6)
            elif name == "Χιόνι":
                pygame.draw.polygon(c, (40, 100, 70), [(x, y - 40), (x - 26, y + 20), (x + 26, y + 20)])
                pygame.draw.polygon(c, (255, 255, 255), [(x, y - 40), (x - 10, y - 15), (x + 10, y - 15)])
            else:
                pygame.draw.line(c, (120, 80, 40), (x, y + 30), (x + 6, y - 20), 5)
                for a in range(5):
                    pygame.draw.line(c, (60, 170, 80), (x + 6, y - 20), (x + 6 + math.cos(a * 1.25) * 26, y - 20 + math.sin(a * 1.25) * 14 - 6), 4)
        pygame.draw.rect(c, road, (ROAD_L - 14, 0, ROAD_R - ROAD_L + 28, H))
        for i in range(0, H + 60, 30):
            y = (i + self.scroll) % (H + 60) - 30
            col = (220, 40, 40) if (i // 30) % 2 else (240, 240, 240)
            pygame.draw.rect(c, col, (ROAD_L - 14, y, 10, 30))
            pygame.draw.rect(c, col, (ROAD_R + 4, y, 10, 30))
        for l in range(1, LANES):
            x = ROAD_L + LANE_W * l
            for i in range(0, H + 80, 80):
                y = (i + self.scroll) % (H + 80) - 80
                pygame.draw.rect(c, line, (x - 3, y, 6, 40))
        for it in self.items:
            if it["k"] == "coin":
                w = abs(math.sin(self.frame / 8)) * 16 + 4
                pygame.draw.ellipse(c, (255, 210, 50), (it["x"] - w / 2, it["y"] - 11, w, 22))
            elif it["k"] == "nitro":
                pygame.draw.rect(c, (60, 140, 255), (it["x"] - 10, it["y"] - 16, 20, 32), border_radius=5)
                self.text("N", it["x"], it["y"], 18, (255, 255, 255), "center")
            else:
                pygame.draw.ellipse(c, (15, 15, 20), (it["x"] - 30, it["y"] - 16, 60, 32))
                pygame.draw.ellipse(c, (60, 40, 90), (it["x"] - 18, it["y"] - 8, 22, 10))
        for car in self.cars:
            self.draw_car(car["x"], car["y"], car["col"], car["truck"])
        if self.state != "menu" and not (self.inv and self.frame % 8 < 4):
            if self.boost:
                for i in range(3):
                    pygame.draw.polygon(c, (120, 200, 255), [(self.x - 14 + i * 14, H - 46), (self.x - 8 + i * 14, H - 46),
                                                             (self.x - 11 + i * 14, H - 20 - random.randint(0, 16))])
            self.draw_car(self.x, H - 83, (255, 60, 90), me=True)
        if name == "Νύχτα":
            dark = pygame.Surface((W, H), pygame.SRCALPHA)
            dark.fill((0, 0, 20, 150))
            pygame.draw.polygon(dark, (0, 0, 0, 0), [(self.x - 16, H - 120), (self.x + 16, H - 120), (self.x + 110, H - 380), (self.x - 110, H - 380)])
            c.blit(dark, (0, 0))
        self.draw_fx()
        if self.state != "menu":
            self.text(f"{self.score}", 20, 14, 36)
            self.text(f"{int(self.speed * 12)} χλμ/ω", 20, 58, 24, (200, 230, 255))
            self.text("♥" * self.lives, W - 20, 12, 30, (255, 80, 100), "right")
            self.text("ΝΙΤΡΟ", W - 20, 56, 18, (120, 200, 255), "right")
            pygame.draw.rect(c, (20, 20, 40), (W - 180, 82, 160, 14), border_radius=7)
            pygame.draw.rect(c, (120, 200, 255), (W - 180, 82, 160 * self.nitro / 100, 14), border_radius=7)
            self.text(name, W - 20, 104, 18, (240, 240, 240), "right")
        if self.state == "menu":
            self.menu_overlay("ΚΟΝΤΡΑ ΣΤΟΝ ΔΡΟΜΟ", ["←/→ τιμόνι · ↑ γκάζι · ↓ φρένο", "SPACE = ΝΙΤΡΟ!",
                                                   "Πέρνα ξυστά από τα αυτοκίνητα για +100", f"Ρεκόρ: {self.best()}", "SPACE για εκκίνηση"],
                              (255, 120, 90))
        elif self.state == "over":
            self.menu_overlay("ΤΡΑΚΑΡΕΣ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                           f"Απόσταση: {self.dist / 1000:.1f} χλμ", "SPACE ξανά"], (255, 100, 100))


if __name__ == "__main__":
    Racer().run()
