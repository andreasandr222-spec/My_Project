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

"""ΠΥΡΓΟΣ ΣΤΟΝ ΟΥΡΑΝΟ — χτίσε τον πιο ψηλό πύργο! Ένα κουμπί.
Space: άφησε το πάτωμα. Ό,τι περισσεύει κόβεται. Τέλεια τοποθέτηση = μεγαλώνει ξανά!
"""

K = pygame
BLOCK_H = 34
BASE_W = 300


class Tower(App):
    title = "Πύργος στον Ουρανό"
    key = "tower"
    test_keys = [K.K_SPACE]

    def setup(self):
        self.reset()

    def reset(self):
        self.blocks = [dict(x=W / 2 - BASE_W / 2, w=BASE_W, col=hsv(200))]
        self.falling = []
        self.perfect = 0
        self.cam = 0.0
        self.new_block()

    def new_block(self):
        top = self.blocks[-1]
        n = len(self.blocks)
        self.dir = 1 if n % 2 else -1
        self.cur = dict(x=-top["w"] if self.dir > 0 else W, w=top["w"], col=hsv(200 + n * 9))
        self.speed = min(11, 3.5 + n * 0.18)

    def drop(self):
        top = self.blocks[-1]
        cur = self.cur
        left = max(cur["x"], top["x"])
        right = min(cur["x"] + cur["w"], top["x"] + top["w"])
        over = right - left
        y = self.block_y(len(self.blocks))
        if over <= 0:
            self.falling.append(dict(x=cur["x"], y=y, w=cur["w"], col=cur["col"], vy=0, vx=self.dir * 2, rot=0))
            self.game_over()
            return
        if abs(cur["x"] - top["x"]) < 6:
            self.perfect += 1
            cur["x"] = top["x"]
            grow = min(BASE_W, top["w"] + (12 if self.perfect >= 3 else 0))
            cur["x"] -= (grow - top["w"]) / 2
            cur["w"] = grow
            self.sfx.play("coin")
            self.float_text(W / 2, y + self.cam - 30, "ΤΕΛΕΙΟ!" + (f" x{self.perfect}" if self.perfect > 1 else ""), (255, 255, 255), 30)
            self.burst(cur["x"] + cur["w"] / 2, y + self.cam, (255, 255, 255), 20, 5)
        else:
            self.perfect = 0
            if cur["x"] < top["x"]:
                self.falling.append(dict(x=cur["x"], y=y, w=top["x"] - cur["x"], col=cur["col"], vy=0, vx=-2, rot=0))
            if cur["x"] + cur["w"] > top["x"] + top["w"]:
                self.falling.append(dict(x=right, y=y, w=cur["x"] + cur["w"] - right, col=cur["col"], vy=0, vx=2, rot=0))
            cur["x"], cur["w"] = left, over
            self.sfx.play("hit")
        self.blocks.append(cur)
        self.shake = 3
        score = len(self.blocks) - 1
        if score % 10 == 0:
            self.sfx.play("level")
            self.float_text(W / 2, 120, f"{score} ΠΑΤΩΜΑΤΑ!", (255, 230, 90), 40)
        self.new_block()

    def game_over(self):
        self.state = "over"
        self.over_t = self.frame
        self.sfx.play("lose")
        self.shake = 10
        self.new_best = self.record(len(self.blocks) - 1)

    def block_y(self, i):
        return H - 80 - i * BLOCK_H

    def cam_off(self):
        return self.cam

    def update(self):
        go = self.pressed(K.K_SPACE, K.K_RETURN, K.K_DOWN)
        if self.state == "menu":
            if go:
                self.reset()
                self.state = "play"
            return
        for f in self.falling:
            f["vy"] += 0.5
            f["y"] += f["vy"]
            f["x"] += f["vx"]
            f["rot"] += f["vx"] * 1.5
        self.falling = [f for f in self.falling if f["y"] + self.cam < H + 100]
        target = max(0, (len(self.blocks) - 7) * BLOCK_H)
        self.cam += (target - self.cam) * 0.1
        if self.state == "over":
            if go and self.frame - self.over_t > 40:
                self.reset()
                self.state = "play"
            return
        self.cur["x"] += self.dir * self.speed
        if self.cur["x"] > W:
            self.dir = -1
        elif self.cur["x"] + self.cur["w"] < 0:
            self.dir = 1
        if go:
            self.drop()

    def draw_block(self, x, y, w, col, rot=0):
        c = self.canvas
        if rot:
            s = pygame.Surface((max(1, w), BLOCK_H), pygame.SRCALPHA)
            s.fill(col)
            pygame.draw.rect(s, mix(col, (255, 255, 255), 0.35), (0, 0, w, 6))
            r = pygame.transform.rotate(s, rot)
            c.blit(r, r.get_rect(center=(x + w / 2, y + BLOCK_H / 2)))
            return
        pygame.draw.rect(c, col, (x, y, w, BLOCK_H))
        pygame.draw.rect(c, mix(col, (255, 255, 255), 0.35), (x, y, w, 6))
        pygame.draw.rect(c, mix(col, (0, 0, 0), 0.3), (x, y + BLOCK_H - 5, w, 5))
        for wx in range(int(x) + 14, int(x + w) - 14, 34):
            pygame.draw.rect(c, mix(col, (255, 255, 200), 0.6) if (wx // 34 + int(y)) % 3 else mix(col, (0, 0, 0), 0.4),
                             (wx, y + 11, 12, 12), border_radius=2)

    def draw(self):
        c = self.canvas
        h = len(self.blocks)
        t = min(1.0, h / 80)
        top = mix(mix((120, 190, 255), (20, 10, 60), t), (0, 0, 10), max(0, t - 0.6))
        bot = mix((255, 220, 180), (80, 50, 140), t)
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix(top, bot, i / H), (0, i, W, 10))
        if h > 40:
            rnd = random.Random(5)
            for _ in range(80):
                x, y = rnd.randint(0, W), rnd.randint(0, H)
                pygame.draw.circle(c, (255, 255, 240), (x, (y + self.cam * 0.2) % H), 1)
        for i in range(5):
            x = (i * 230 + self.frame * 0.3) % (W + 200) - 100
            y = 120 + i * 70 + self.cam * 0.5 % 600 - 300
            for dx, r in ((0, 22), (26, 30), (56, 20)):
                pygame.draw.circle(c, mix(bot, (255, 255, 255), 0.6), (x + dx, y), r)
        gy = H - 80 + BLOCK_H + self.cam
        if gy < H:
            pygame.draw.rect(c, (70, 150, 70), (0, gy, W, H - gy))
            pygame.draw.rect(c, (90, 180, 90), (0, gy, W, 8))
        for i, b in enumerate(self.blocks):
            y = self.block_y(i) + self.cam
            if -BLOCK_H < y < H:
                self.draw_block(b["x"], y, b["w"], b["col"])
        for f in self.falling:
            self.draw_block(f["x"], f["y"] + self.cam, f["w"], f["col"], f["rot"])
        if self.state in ("play", "pause"):
            y = self.block_y(len(self.blocks)) + self.cam
            self.draw_block(self.cur["x"], y, self.cur["w"], self.cur["col"])
        self.draw_fx()
        if self.state != "menu":
            self.text(str(len(self.blocks) - 1), W // 2, 60, 72, (255, 255, 255), "center")
            self.text(f"Ρεκόρ {self.best()}", W - 16, 14, 22, (255, 255, 255), "right")
        if self.state == "menu":
            self.menu_overlay("ΠΥΡΓΟΣ ΣΤΟΝ ΟΥΡΑΝΟ", ["Πάτα SPACE για να αφήσεις το πάτωμα", "Ό,τι εξέχει κόβεται και πέφτει!",
                                                    "3 τέλεια στη σειρά = ο πύργος φαρδαίνει", f"Ρεκόρ: {self.best()} πατώματα"], (255, 220, 120))
        elif self.state == "over":
            self.menu_overlay("Ο ΠΥΡΓΟΣ ΤΕΛΕΙΩΣΕ", [f"{len(self.blocks) - 1} πατώματα" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                                   "SPACE ξανά"], (255, 150, 100))


if __name__ == "__main__":
    Tower().run()
