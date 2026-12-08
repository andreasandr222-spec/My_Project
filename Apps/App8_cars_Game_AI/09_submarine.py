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

"""ΥΠΟΒΡΥΧΙΟ — εξερεύνησε τον βυθό, μάζεψε θησαυρούς, απόφυγε νάρκες και καρχαρίες!
Βελάκια κίνηση · Space τορπίλη · Ανέβα στην επιφάνεια για οξυγόνο!
"""

K = pygame
SURFACE = 70


class Sub(App):
    title = "Υποβρύχιο"
    key = "sub"
    test_keys = [K.K_UP, K.K_DOWN, K.K_RIGHT, K.K_SPACE]

    def setup(self):
        self.reset()

    def reset(self):
        self.x, self.y = 200.0, 250.0
        self.vx = self.vy = 0.0
        self.scroll = 0.0
        self.oxygen = 100.0
        self.hp = 3
        self.inv = 0
        self.score = 0
        self.objs = []
        self.torps = []
        self.cd = 0
        self.next_obj = 0.0
        self.floor_seed = random.randint(0, 9999)

    def floor(self, wx):
        return H - 50 - (math.sin(wx / 210 + self.floor_seed) * 25 + math.sin(wx / 77) * 12 + 25)

    def spawn(self):
        wx = self.scroll + W + 60
        lvl = min(1.0, self.scroll / 20000)
        r = random.random()
        if r < 0.3:
            y = random.uniform(SURFACE + 60, self.floor(wx) - 60)
            self.objs.append(dict(k="mine", x=wx, y=y, base=self.floor(wx), r=16))
        elif r < 0.5 + lvl * 0.15:
            self.objs.append(dict(k="shark", x=wx, y=random.uniform(SURFACE + 40, self.floor(wx) - 40), r=24,
                                  sp=random.uniform(1.5, 2.5) + lvl * 2, hp=2, t=random.random() * 6))
        elif r < 0.72:
            self.objs.append(dict(k="chest", x=wx, y=self.floor(wx) - 14, r=18))
        elif r < 0.82:
            self.objs.append(dict(k="bubble", x=wx, y=random.uniform(SURFACE + 80, self.floor(wx) - 30), r=14))
        else:
            self.objs.append(dict(k="jelly", x=wx, y=random.uniform(SURFACE + 60, self.floor(wx) - 60), r=16, t=random.random() * 6))
        self.next_obj = random.uniform(110, 220) - lvl * 50

    def hurt(self):
        if self.inv:
            return
        self.hp -= 1
        self.inv = 90
        self.shake = 10
        self.sfx.play("boom")
        self.burst(self.x, self.y, (255, 160, 60), 24, 5)
        if self.hp <= 0:
            self.die("Το υποβρύχιο καταστράφηκε!")

    def die(self, why):
        self.state = "over"
        self.over_t = self.frame
        self.why = why
        self.sfx.play("lose")
        self.total = self.score + int(self.scroll / 20)
        self.new_best = self.record(self.total)

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.over_t > 40):
                self.reset()
                self.state = "play"
            return
        self.vx += (self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)) * 0.25
        self.vy += (self.held(K.K_DOWN, K.K_s) - self.held(K.K_UP, K.K_w)) * 0.25
        self.vx *= 0.92
        self.vy *= 0.92
        self.x = clamp(self.x + self.vx, 60, W * 0.6)
        self.y += self.vy
        speed = 2.2 + min(2.5, self.scroll / 15000) + max(0, (self.x - 200) / 300)
        self.scroll += speed
        if self.y < SURFACE:
            self.y = SURFACE
            self.vy = 0
        if self.y <= SURFACE + 8:
            self.oxygen = min(100, self.oxygen + 0.8)
        else:
            self.oxygen -= 0.06
        fl = self.floor(self.scroll + self.x)
        if self.y > fl - 18:
            self.y = fl - 18
            self.vy = -2
            self.hurt()
        if self.oxygen <= 0:
            self.die("Τελείωσε το οξυγόνο!")
            return
        self.inv = max(0, self.inv - 1)
        self.cd -= 1
        if self.pressed(K.K_SPACE) and self.cd <= 0:
            self.torps.append([self.x + 40, self.y + 6, 10.0])
            self.cd = 25
            self.sfx.play("shoot")
        self.next_obj -= speed
        if self.next_obj <= 0:
            self.spawn()
        for t in self.torps:
            t[0] += t[2]
            for o in self.objs:
                sx = o["x"] - self.scroll
                if o["k"] in ("mine", "shark", "jelly") and abs(sx - t[0]) < o["r"] + 10 and abs(o["y"] - t[1]) < o["r"] + 6:
                    t[0] = W + 100
                    if o["k"] == "shark":
                        o["hp"] -= 1
                        if o["hp"] > 0:
                            self.sfx.play("hit")
                            break
                    o["dead"] = True
                    self.score += {"mine": 20, "shark": 50, "jelly": 15}[o["k"]]
                    self.burst(sx, o["y"], (255, 160, 60) if o["k"] == "mine" else (200, 80, 80), 18, 5)
                    self.sfx.play("boom" if o["k"] == "mine" else "hit")
                    break
        self.torps = [t for t in self.torps if t[0] < W + 50]
        for o in self.objs:
            if o["k"] == "shark":
                o["x"] -= o["sp"]
                o["t"] += 0.05
                o["y"] += (self.y - o["y"]) * 0.006 + math.sin(o["t"]) * 0.8
            elif o["k"] == "jelly":
                o["t"] += 0.04
                o["y"] += math.sin(o["t"]) * 1.2
            sx = o["x"] - self.scroll
            if abs(sx - self.x) < o["r"] + 26 and abs(o["y"] - self.y) < o["r"] + 12 and not o.get("dead"):
                if o["k"] == "chest":
                    o["dead"] = True
                    self.score += 100
                    self.sfx.play("coin")
                    self.float_text(self.x, self.y - 40, "ΘΗΣΑΥΡΟΣ +100", (255, 220, 80))
                elif o["k"] == "bubble":
                    o["dead"] = True
                    self.oxygen = min(100, self.oxygen + 30)
                    self.sfx.play("power")
                    self.float_text(self.x, self.y - 40, "+ΟΞΥΓΟΝΟ", (150, 220, 255))
                else:
                    o["dead"] = True
                    self.hurt()
        self.objs = [o for o in self.objs if not o.get("dead") and o["x"] - self.scroll > -80]

    def draw(self):
        c = self.canvas
        depth_t = 1
        for i in range(0, H, 8):
            t = clamp((i - SURFACE) / (H - SURFACE), 0, 1)
            col = (140, 200, 255) if i < SURFACE else mix((40, 140, 200), (5, 20, 60), t)
            pygame.draw.rect(c, col, (0, i, W, 8))
        for k in range(12):
            x = (k * 97 - self.scroll * 0.4) % (W + 100) - 50
            pygame.draw.polygon(c, (60, 160, 220), [(x, SURFACE), (x + 20, SURFACE - 6 + math.sin(self.frame / 10 + k) * 3), (x + 40, SURFACE)])
        for k in range(20):
            x = (k * 53 - self.scroll * 0.2) % W
            y = (H - (self.frame * 0.8 + k * 41) % (H - SURFACE))
            pygame.draw.circle(c, (150, 210, 255), (x, y), 2, 1)
        pts = [(0, H)] + [(sx, self.floor(self.scroll + sx)) for sx in range(0, W + 20, 20)] + [(W, H)]
        pygame.draw.polygon(c, (190, 170, 110), pts)
        for sx in range(-int(self.scroll) % 140, W, 140):
            fy = self.floor(self.scroll + sx)
            for k in range(3):
                sway = math.sin(self.frame / 20 + sx + k) * 6
                pygame.draw.line(c, (40, 150, 80), (sx + k * 8, fy), (sx + k * 8 + sway, fy - 30 - k * 8), 4)
        for o in self.objs:
            sx, y = o["x"] - self.scroll, o["y"]
            if o["k"] == "mine":
                pygame.draw.line(c, (60, 60, 60), (sx, y), (sx, o["base"]), 2)
                pygame.draw.circle(c, (50, 50, 55), (sx, y), 16)
                for a in range(8):
                    ang = a * math.pi / 4
                    pygame.draw.line(c, (50, 50, 55), (sx, y), (sx + math.cos(ang) * 22, y + math.sin(ang) * 22), 3)
                if self.frame % 30 < 15:
                    pygame.draw.circle(c, (255, 60, 60), (sx, y - 4), 3)
            elif o["k"] == "shark":
                pygame.draw.ellipse(c, (110, 120, 140), (sx - 34, y - 13, 68, 26))
                pygame.draw.polygon(c, (110, 120, 140), [(sx - 4, y - 12), (sx + 8, y - 30), (sx + 14, y - 12)])
                tail = math.sin(self.frame / 5) * 6
                pygame.draw.polygon(c, (110, 120, 140), [(sx + 30, y), (sx + 48, y - 14 + tail), (sx + 48, y + 14 + tail)])
                pygame.draw.circle(c, (255, 255, 255), (sx - 20, y - 3), 4)
                pygame.draw.circle(c, (0, 0, 0), (sx - 21, y - 3), 2)
                pygame.draw.line(c, (255, 255, 255), (sx - 30, y + 5), (sx - 14, y + 5), 2)
            elif o["k"] == "chest":
                pygame.draw.rect(c, (140, 90, 40), (sx - 18, y - 12, 36, 24), border_radius=4)
                pygame.draw.rect(c, (255, 210, 60), (sx - 18, y - 4, 36, 4))
                pygame.draw.rect(c, (255, 210, 60), (sx - 3, y - 6, 6, 8))
            elif o["k"] == "bubble":
                pygame.draw.circle(c, (180, 230, 255), (sx, y), 14, 3)
                self.text("O2", sx, y, 13, (220, 245, 255), "center")
            else:
                pygame.draw.ellipse(c, (230, 120, 220), (sx - 16, y - 14, 32, 22))
                for k in range(4):
                    pygame.draw.line(c, (230, 120, 220), (sx - 10 + k * 7, y + 6), (sx - 10 + k * 7 + math.sin(self.frame / 6 + k) * 4, y + 26), 2)
        for tx, ty, _ in self.torps:
            pygame.draw.rect(c, (60, 60, 70), (tx - 14, ty - 3, 28, 6), border_radius=3)
            pygame.draw.circle(c, (255, 255, 255), (tx - 18, ty), 3)
        if self.state != "over" and not (self.inv and self.frame % 6 < 3):
            x, y = self.x, self.y
            pygame.draw.ellipse(c, (250, 200, 40), (x - 42, y - 16, 84, 34))
            pygame.draw.rect(c, (250, 200, 40), (x - 8, y - 30, 26, 18), border_radius=5)
            pygame.draw.line(c, (80, 80, 80), (x + 10, y - 30), (x + 10, y - 42), 3)
            pygame.draw.line(c, (80, 80, 80), (x + 10, y - 42), (x + 20, y - 42), 3)
            for k in range(3):
                pygame.draw.circle(c, (120, 200, 255), (x - 20 + k * 18, y), 6)
                pygame.draw.circle(c, (60, 60, 70), (x - 20 + k * 18, y), 6, 2)
            prop = math.sin(self.frame) * 10
            pygame.draw.line(c, (90, 90, 90), (x - 46, y - prop), (x - 46, y + prop), 4)
        self.draw_fx()
        self.text(f"Πόντοι {self.score}", 16, 10, 24, (20, 40, 80), shadow=False)
        self.text(f"{int(self.scroll / 20)} μ", 16, 40, 20, (20, 40, 80), shadow=False)
        self.text("♥" * max(0, self.hp), W // 2, 8, 26, (255, 80, 100), "center")
        self.text("ΟΞΥΓΟΝΟ", W - 220, 8, 18, (20, 40, 80), shadow=False)
        pygame.draw.rect(c, (20, 30, 50), (W - 220, 32, 200, 14), border_radius=7)
        pygame.draw.rect(c, (255, 80, 80) if self.oxygen < 25 else (100, 200, 255), (W - 220, 32, 2 * max(0, self.oxygen), 14), border_radius=7)
        if self.oxygen < 25 and self.state == "play" and self.frame % 40 < 25:
            self.text("ΑΝΕΒΑ ΓΙΑ ΟΞΥΓΟΝΟ!", W // 2, 110, 30, (255, 120, 120), "center")
        if self.state == "menu":
            self.menu_overlay("ΥΠΟΒΡΥΧΙΟ", ["Βελάκια κίνηση · SPACE τορπίλη", "Μάζεψε σεντούκια (+100) και φούσκες O2",
                                           "Απόφυγε νάρκες, καρχαρίες και μέδουσες", "Ανέβα στην επιφάνεια για οξυγόνο",
                                           f"Ρεκόρ: {self.best()}"], (255, 220, 80))
        elif self.state == "over":
            self.menu_overlay(self.why, [f"Απόσταση {int(self.scroll / 20)} μ + πόντοι {self.score}",
                                         f"Σύνολο {self.total}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"], (255, 200, 100))


if __name__ == "__main__":
    Sub().run()
