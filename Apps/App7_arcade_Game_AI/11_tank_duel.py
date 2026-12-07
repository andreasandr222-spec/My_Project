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

"""ΜΟΝΟΜΑΧΙΑ ΤΑΝΚΣ — μάχες τανκς σε αρένα με τοίχους που σπάνε.
1 = μόνος εναντίον κυμάτων εχθρικών τανκς · 2 = δύο παίκτες μονομαχία (πρώτος στις 5 νίκες)
Π1: WASD κίνηση · Space πυρ        Π2: βελάκια κίνηση · Enter πυρ
"""

K = pygame
TS = 24
GW, GH = W // TS, (H - 36) // TS
TOPY = 36
DIRS = {"u": (0, -1), "d": (0, 1), "l": (-1, 0), "r": (1, 0)}
POWER = {"star": ("ΔΙΠΛΑ ΠΥΡΑ", (255, 220, 60)), "shield": ("ΑΣΠΙΔΑ", (120, 200, 255)), "speed": ("ΤΑΧΥΤΗΤΑ", (120, 255, 150)),
         "bomb": ("ΒΟΜΒΑ", (255, 100, 80))}


class Tank:
    def __init__(self, x, y, col, keys=None, cpu=False, kind="basic"):
        self.x, self.y = float(x), float(y)
        self.d = "u"
        self.col = col
        self.keys = keys
        self.cpu = cpu
        self.kind = kind
        self.cd = 0
        self.hp = {"basic": 1, "fast": 1, "heavy": 4}.get(kind, 1)
        self.speed = {"basic": 1.4, "fast": 2.4, "heavy": 1.0}.get(kind, 2.0)
        self.star = 0
        self.shield = 120
        self.boost = 0
        self.ai_t = 0
        self.alive = True
        self.track = 0

    def rect(self, x=None, y=None):
        return pygame.Rect((self.x if x is None else x) - 14, (self.y if y is None else y) - 14, 28, 28)


class Tanks(App):
    title = "Μονομαχία Τανκς"
    key = "tanks"
    test_keys = [K.K_w, K.K_a, K.K_s, K.K_d, K.K_SPACE]

    def setup(self):
        self.mode = 1
        self.wins = [0, 0]
        self.score_pts = 0
        self.start_round()

    def make_map(self):
        self.walls = {}
        rnd = random.Random()
        half = GW // 2
        for _ in range(26):
            x, y = rnd.randrange(2, half - 1), rnd.randrange(2, GH - 2)
            kind = "brick" if rnd.random() < 0.8 else "steel"
            ln = rnd.randint(2, 5)
            horiz = rnd.random() < 0.5
            for i in range(ln):
                cx, cy = (x + i, y) if horiz else (x, y + i)
                if 0 < cx < half and 0 < cy < GH - 1:
                    self.walls[(cx, cy)] = kind
                    self.walls[(GW - 1 - cx, cy)] = kind
        for bush in range(10):
            x, y = rnd.randrange(2, half), rnd.randrange(1, GH - 1)
            if (x, y) not in self.walls:
                self.walls[(x, y)] = "bush"
                self.walls[(GW - 1 - x, y)] = "bush"
        # καθαρές γωνίες εκκίνησης
        for cx in range(0, 5):
            for cy in range(GH // 2 - 2, GH // 2 + 3):
                self.walls.pop((cx, cy), None)
                self.walls.pop((GW - 1 - cx, cy), None)
        for cx in range(GW // 2 - 3, GW // 2 + 3):
            for cy in range(0, 3):
                self.walls.pop((cx, cy), None)

    def start_round(self):
        self.make_map()
        cy = TOPY + (GH // 2) * TS + 12
        self.p1 = Tank(60, cy, (80, 200, 90), (K.K_w, K.K_s, K.K_a, K.K_d, K.K_SPACE))
        self.p1.d = "r"
        self.tanks = [self.p1]
        if self.mode == 2:
            self.p2 = Tank(W - 60, cy, (80, 140, 255), (K.K_UP, K.K_DOWN, K.K_LEFT, K.K_RIGHT, K.K_RETURN))
            self.p2.d = "l"
            self.tanks.append(self.p2)
        self.bullets = []
        self.powers = []
        self.wave = 1
        self.to_spawn = 0
        self.spawn_t = 60
        self.kills = 0
        self.lives = 3
        self.round_t = 0
        if self.mode == 1:
            self.begin_wave()

    def begin_wave(self):
        self.to_spawn = 4 + self.wave * 2
        self.float_text(W / 2, H / 2 - 60, f"ΚΥΜΑ {self.wave}", (255, 230, 90), 50)
        self.sfx.play("level")

    def blocked(self, t, x, y):
        r = t.rect(x, y)
        if r.left < 0 or r.right > W or r.top < TOPY or r.bottom > TOPY + GH * TS:
            return True
        for cx in range(r.left // TS, r.right // TS + 1):
            for cy in range((r.top - TOPY) // TS, (r.bottom - TOPY) // TS + 1):
                if self.walls.get((cx, cy)) in ("brick", "steel"):
                    if r.colliderect((cx * TS, TOPY + cy * TS, TS, TS)):
                        return True
        for o in self.tanks:
            if o is not t and o.alive and r.colliderect(o.rect()):
                return True
        return False

    def drive(self, t, d):
        if d is None:
            return
        if d != t.d:
            t.d = d
            # ευθυγράμμιση στο πλέγμα για εύκολες στροφές
            if d in "ud":
                t.x = round((t.x - 12) / 12) * 12 + 12
            else:
                t.y = round((t.y - TOPY - 12) / 12) * 12 + TOPY + 12
        dx, dy = DIRS[d]
        sp = t.speed * (1.5 if t.boost else 1)
        nx, ny = t.x + dx * sp, t.y + dy * sp
        if not self.blocked(t, nx, ny):
            t.x, t.y = nx, ny
            t.track += 1
            return True
        return False

    def fire(self, t):
        mine = sum(1 for b in self.bullets if b["owner"] is t)
        if t.cd > 0 or mine >= (2 if t.star else 1):
            return
        dx, dy = DIRS[t.d]
        sp = 7 if (t.star or t.kind == "fast") else 5
        self.bullets.append(dict(x=t.x + dx * 18, y=t.y + dy * 18, vx=dx * sp, vy=dy * sp, owner=t, power=t.star > 0))
        t.cd = 14
        self.sfx.play("shoot")

    def cpu_think(self, t):
        t.ai_t -= 1
        target = self.p1
        if t.ai_t <= 0 or not self.drive(t, t.d):
            t.ai_t = random.randint(30, 90)
            if random.random() < 0.55 and target.alive:
                dx, dy = target.x - t.x, target.y - t.y
                t.d = ("r" if dx > 0 else "l") if abs(dx) > abs(dy) else ("d" if dy > 0 else "u")
            else:
                t.d = random.choice("udlr")
        if target.alive:
            aligned = (abs(target.x - t.x) < 14 and ((target.y < t.y) == (t.d == "u")) and t.d in "ud") or \
                      (abs(target.y - t.y) < 14 and ((target.x < t.x) == (t.d == "l")) and t.d in "lr")
            if aligned or random.random() < 0.012:
                self.fire(t)

    def spawn_enemy(self):
        spots = [(W // 2, TOPY + 20), (40, TOPY + 20), (W - 40, TOPY + 20)]
        x, y = random.choice(spots)
        r = pygame.Rect(x - 14, y - 14, 28, 28)
        if any(r.colliderect(t.rect()) for t in self.tanks if t.alive):
            return False
        roll = random.random()
        kind = "heavy" if roll < 0.08 * self.wave else "fast" if roll < 0.35 else "basic"
        col = {"basic": (200, 200, 200), "fast": (230, 140, 60), "heavy": (200, 70, 70)}[kind]
        e = Tank(x, y, col, cpu=True, kind=kind)
        e.d = "d"
        e.shield = 0
        e.bonus = random.random() < 0.2
        self.tanks.append(e)
        self.burst(x, y, (255, 255, 255), 14, 3)
        return True

    def explode(self, x, y, big=False):
        self.burst(x, y, (255, 160, 40), 30 if big else 8, 6 if big else 3)
        self.burst(x, y, (90, 90, 90), 12 if big else 3, 3)
        self.sfx.play("boom" if big else "hit")
        if big:
            self.shake = 10

    def hit_tank(self, t, by):
        if t.shield:
            return
        t.hp -= 1
        if t.hp > 0:
            self.sfx.play("click")
            return
        t.alive = False
        self.explode(t.x, t.y, True)
        if t.cpu:
            self.kills += 1
            pts = {"basic": 100, "fast": 200, "heavy": 400}[t.kind]
            self.float_text(t.x, t.y - 20, f"+{pts}", (255, 230, 90))
            self.score_pts += pts
            if getattr(t, "bonus", False):
                self.powers.append([t.x, t.y, random.choice(list(POWER)), 600])
        elif self.mode == 1:
            self.lives -= 1
            if self.lives > 0:
                cy = TOPY + (GH // 2) * TS + 12
                self.p1 = Tank(60, cy, (80, 200, 90), self.p1.keys)
                self.p1.d = "r"
                self.tanks.append(self.p1)
            else:
                self.end_game()

    def end_game(self):
        self.state = "over"
        self.over_t = self.frame
        self.sfx.play("lose")
        if self.mode == 1:
            self.new_best = self.record(self.score_pts)

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_1, K.K_2):
                self.mode = 1 if self.pressed(K.K_1) else 2
                self.wins = [0, 0]
                self.score_pts = 0
                self.start_round()
                self.state = "play"
            return
        if self.state == "roundend":
            self.round_t -= 1
            if self.round_t <= 0:
                if max(self.wins) >= 5:
                    self.state = "over"
                    self.over_t = self.frame
                else:
                    self.start_round()
                    self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN) and self.frame - self.over_t > 40:
                self.state = "menu"
            return
        for t in self.tanks:
            if not t.alive:
                continue
            t.cd = max(0, t.cd - 1)
            t.shield = max(0, t.shield - 1)
            t.star = max(0, t.star - 1)
            t.boost = max(0, t.boost - 1)
            if t.cpu:
                self.cpu_think(t)
            else:
                up, down, left, right, fire = t.keys
                d = "u" if self.held(up) else "d" if self.held(down) else "l" if self.held(left) else "r" if self.held(right) else None
                self.drive(t, d)
                if self.held(fire):
                    self.fire(t)
        # σφαίρες
        for b in self.bullets:
            for _ in range(2):
                b["x"] += b["vx"] / 2
                b["y"] += b["vy"] / 2
                cx, cy = int(b["x"] // TS), int((b["y"] - TOPY) // TS)
                w = self.walls.get((cx, cy))
                if b["x"] < 0 or b["x"] > W or b["y"] < TOPY or b["y"] > TOPY + GH * TS:
                    b["dead"] = True
                elif w == "brick" or (w == "steel" and b["power"]):
                    del self.walls[(cx, cy)]
                    side = (cx + (1 if b["vy"] else 0), cy + (1 if b["vx"] else 0))
                    if self.walls.get(side) == "brick":
                        del self.walls[side]
                    self.burst(b["x"], b["y"], (180, 90, 60), 6, 3)
                    self.sfx.play("hit")
                    b["dead"] = True
                elif w == "steel":
                    self.sfx.play("click")
                    b["dead"] = True
                if b.get("dead"):
                    break
                for t in self.tanks:
                    if t.alive and t is not b["owner"] and t.rect().collidepoint(b["x"], b["y"]):
                        if t.cpu and b["owner"].cpu:
                            continue
                        b["dead"] = True
                        self.hit_tank(t, b["owner"])
                        break
                for o in self.bullets:
                    if o is not b and not o.get("dead") and o["owner"] is not b["owner"] and abs(o["x"] - b["x"]) < 8 and abs(o["y"] - b["y"]) < 8:
                        o["dead"] = b["dead"] = True
                if b.get("dead"):
                    break
        self.bullets = [b for b in self.bullets if not b.get("dead")]
        self.tanks = [t for t in self.tanks if t.alive]
        # δυνάμεις
        for p in self.powers:
            p[3] -= 1
            for t in self.tanks:
                if not t.cpu and t.rect().collidepoint(p[0], p[1]):
                    p[3] = 0
                    name, col = POWER[p[2]]
                    self.float_text(t.x, t.y - 30, name, col, 24)
                    self.sfx.play("power")
                    if p[2] == "star":
                        t.star = 900
                    elif p[2] == "shield":
                        t.shield = 600
                    elif p[2] == "speed":
                        t.boost = 900
                    else:
                        for e in self.tanks:
                            if e.cpu:
                                e.hp = 1
                                self.hit_tank(e, t)
                        self.tanks = [x for x in self.tanks if x.alive]
                        self.flash = 10
        self.powers = [p for p in self.powers if p[3] > 0]
        if self.mode == 1:
            if self.state != "play":
                return
            self.spawn_t -= 1
            enemies = sum(1 for t in self.tanks if t.cpu)
            if self.to_spawn > 0 and self.spawn_t <= 0 and enemies < 3 + self.wave // 2:
                if self.spawn_enemy():
                    self.to_spawn -= 1
                self.spawn_t = max(60, 160 - self.wave * 10)
            if self.to_spawn == 0 and enemies == 0:
                self.wave += 1
                self.score_pts += 500
                if random.random() < 0.7:
                    self.powers.append([W / 2, H / 2, random.choice(list(POWER)), 900])
                self.begin_wave()
        else:
            alive = [t for t in self.tanks if not t.cpu]
            if len(alive) < 2:
                if alive:
                    self.wins[0 if alive[0] is self.p1 else 1] += 1
                    self.winner = "Πράσινος" if alive[0] is self.p1 else "Μπλε"
                else:
                    self.winner = "Κανείς"
                self.state = "roundend"
                self.round_t = 120
            elif random.random() < 0.002 and len(self.powers) < 2:
                self.powers.append([random.randint(200, W - 200), random.randint(TOPY + 60, H - 60), random.choice(["star", "shield", "speed"]), 600])

    def draw_tank(self, t):
        c = self.canvas
        surf = pygame.Surface((32, 32), pygame.SRCALPHA)
        body = t.col if t.hp > 1 or t.kind != "heavy" else mix(t.col, (255, 255, 255), 0.3)
        tr = (t.track // 3) % 2
        for side in (2, 24):
            pygame.draw.rect(surf, (40, 40, 40), (side, 2, 6, 28), border_radius=2)
            for k in range(4):
                pygame.draw.line(surf, (90, 90, 90), (side, 4 + k * 7 + tr * 3), (side + 6, 4 + k * 7 + tr * 3), 2)
        pygame.draw.rect(surf, body, (7, 5, 18, 22), border_radius=4)
        pygame.draw.circle(surf, mix(body, (0, 0, 0), 0.3), (16, 17), 7)
        pygame.draw.rect(surf, mix(body, (0, 0, 0), 0.4), (14, 0, 4, 16))
        if t.kind == "heavy":
            pygame.draw.rect(surf, (60, 20, 20), (7, 5, 18, 22), 3, border_radius=4)
        ang = {"u": 0, "l": 90, "d": 180, "r": -90}[t.d]
        rot = pygame.transform.rotate(surf, ang)
        c.blit(rot, rot.get_rect(center=(t.x, t.y)))
        if t.shield and self.frame % 6 < 4:
            pygame.draw.circle(c, (120, 200, 255), (t.x, t.y), 22, 2)
        if t.star:
            pygame.draw.circle(c, (255, 220, 60), (t.x, t.y - 20), 4)
        if getattr(t, "bonus", False) and self.frame % 20 < 10:
            pygame.draw.rect(c, (255, 80, 200), t.rect().inflate(6, 6), 2, border_radius=4)

    def draw(self):
        c = self.canvas
        c.fill((30, 34, 28))
        for x in range(0, W, 48):
            for y in range(TOPY, H, 48):
                if (x // 48 + y // 48) % 2:
                    pygame.draw.rect(c, (34, 38, 32), (x, y, 48, 48))
        bushes = []
        for (cx, cy), kind in self.walls.items():
            x, y = cx * TS, TOPY + cy * TS
            if kind == "brick":
                pygame.draw.rect(c, (160, 80, 50), (x, y, TS, TS))
                for row in range(3):
                    off = 6 if row % 2 else 0
                    pygame.draw.line(c, (100, 50, 30), (x, y + row * 8), (x + TS, y + row * 8), 1)
                    pygame.draw.line(c, (100, 50, 30), (x + off + 6, y + row * 8), (x + off + 6, y + row * 8 + 8), 1)
            elif kind == "steel":
                pygame.draw.rect(c, (150, 155, 170), (x, y, TS, TS))
                pygame.draw.rect(c, (210, 215, 230), (x + 4, y + 4, TS - 8, TS - 8))
                pygame.draw.rect(c, (100, 105, 120), (x, y, TS, TS), 2)
            else:
                bushes.append((x, y))
        for p in self.powers:
            if p[3] > 120 or self.frame % 10 < 5:
                name, col = POWER[p[2]]
                pygame.draw.rect(c, col, (p[0] - 14, p[1] - 14, 28, 28), border_radius=6)
                self.text(name[0], p[0], p[1], 18, (20, 20, 20), "center", False)
        for t in self.tanks:
            self.draw_tank(t)
        for b in self.bullets:
            pygame.draw.circle(c, (255, 240, 150) if not b["power"] else (255, 120, 60), (b["x"], b["y"]), 4)
        for x, y in bushes:
            for k in range(4):
                pygame.draw.circle(c, (40, 120 + k * 10, 50), (x + 6 + (k % 2) * 12, y + 6 + (k // 2) * 12), 9)
        self.draw_fx()
        pygame.draw.rect(c, (15, 15, 20), (0, 0, W, TOPY))
        if self.mode == 1:
            self.text(f"Πόντοι {getattr(self, 'score_pts', 0)}", 12, 6, 22)
            self.text(f"Κύμα {self.wave}  ·  Εχθροί που απομένουν {self.to_spawn + sum(1 for t in self.tanks if t.cpu)}",
                      W // 2, 18, 20, (220, 220, 230), "center")
            self.text("♥" * max(0, self.lives), W - 12, 4, 24, (255, 90, 110), "right")
        else:
            self.text(f"Πράσινος {self.wins[0]}", 12, 6, 24, (80, 200, 90))
            self.text("Πρώτος στις 5 νίκες", W // 2, 18, 18, (200, 200, 210), "center")
            self.text(f"{self.wins[1]} Μπλε", W - 12, 6, 24, (80, 140, 255), "right")
        if self.state == "roundend":
            self.text(f"Τον γύρο κέρδισε: {self.winner}", W // 2, H // 2, 44, (255, 230, 90), "center")
        if self.state == "menu":
            self.menu_overlay("ΜΟΝΟΜΑΧΙΑ ΤΑΝΚΣ", ["1 = μόνος εναντίον κυμάτων", "2 = δύο παίκτες στο ίδιο πληκτρολόγιο",
                                                 "Π1: WASD + SPACE    Π2: βελάκια + ENTER", "Τα τούβλα σπάνε · το ατσάλι μόνο με ΔΙΠΛΑ ΠΥΡΑ",
                                                 f"Ρεκόρ: {self.best()}"], (120, 255, 140))
        elif self.state == "over":
            if self.mode == 1:
                self.menu_overlay("ΚΑΤΑΣΤΡΑΦΗΚΕΣ!", [f"Πόντοι: {self.score_pts}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                                    f"Έφτασες στο κύμα {self.wave}", "SPACE μενού"], (255, 100, 100))
            else:
                w = "ΠΡΑΣΙΝΟΣ" if self.wins[0] > self.wins[1] else "ΜΠΛΕ"
                self.menu_overlay(f"ΝΙΚΗΤΗΣ: {w}!", [f"{self.wins[0]} – {self.wins[1]}", "SPACE μενού"], (255, 230, 90))


if __name__ == "__main__":
    Tanks().run()
