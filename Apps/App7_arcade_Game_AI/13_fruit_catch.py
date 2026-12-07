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

"""ΜΑΖΕΨΕ ΦΡΟΥΤΑ — πιάσε τα φρούτα με το καλάθι, απόφυγε τις βόμβες!
←/→ κίνηση · Χρυσό φρούτο = διπλοί πόντοι · Χάνεις ζωή αν πέσει φρούτο ή πιάσεις βόμβα
"""

K = pygame
FRUITS = [("μήλο", (230, 50, 60), 10), ("πορτοκάλι", (255, 150, 40), 10), ("σταφύλι", (150, 70, 200), 15),
          ("καρπούζι", (60, 180, 70), 20), ("μπανάνα", (255, 225, 70), 15)]


class Catch(App):
    title = "Μάζεψε Φρούτα"
    key = "catch"
    test_keys = [K.K_LEFT, K.K_RIGHT]

    def setup(self):
        self.reset()

    def reset(self):
        self.x = W / 2
        self.items = []
        self.score = 0
        self.lives = 5
        self.t = 0
        self.combo = 0
        self.gold = 0

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.reset()
                self.state = "play"
            return
        self.t += 1
        self.x = clamp(self.x + (self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)) * 10, 60, W - 60)
        self.gold = max(0, self.gold - 1)
        rate = max(18, 60 - self.t // 300)
        if self.t % rate == 0:
            r = random.random()
            kind = "bomb" if r < 0.15 + min(0.15, self.t / 30000) else "gold" if r < 0.2 else "fruit"
            f = random.choice(FRUITS)
            self.items.append(dict(k=kind, x=random.uniform(40, W - 40), y=-20, vy=random.uniform(2, 3) + self.t / 3000,
                                   f=f, rot=random.uniform(-3, 3)))
        for it in self.items:
            it["y"] += it["vy"]
            if H - 90 < it["y"] < H - 50 and abs(it["x"] - self.x) < 60:
                it["got"] = True
                if it["k"] == "bomb":
                    self.lives -= 1
                    self.combo = 0
                    self.shake = 12
                    self.sfx.play("boom")
                    self.burst(it["x"], it["y"], (255, 120, 40), 30, 6)
                elif it["k"] == "gold":
                    self.gold = 480
                    self.sfx.play("power")
                    self.float_text(it["x"], it["y"] - 30, "ΧΡΥΣΟΣ ΧΡΟΝΟΣ!", (255, 215, 60))
                else:
                    self.combo += 1
                    pts = it["f"][2] * (2 if self.gold else 1) + self.combo
                    self.score += pts
                    self.float_text(it["x"], it["y"] - 30, f"+{pts}", it["f"][1])
                    self.burst(it["x"], it["y"], it["f"][1], 8, 3)
                    self.sfx.play("coin")
            elif it["y"] > H + 20:
                it["got"] = True
                if it["k"] == "fruit":
                    self.lives -= 1
                    self.combo = 0
                    self.sfx.play("hit")
        self.items = [i for i in self.items if not i.get("got")]
        if self.lives <= 0:
            self.state = "over"
            self.new_best = self.record(self.score)
            self.sfx.play("lose")

    def draw(self):
        c = self.canvas
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((140, 210, 255), (255, 240, 200), i / H), (0, i, W, 10))
        for i in range(6):
            x = i * 180 + 60
            pygame.draw.rect(c, (110, 70, 40), (x - 10, H - 240, 20, 200))
            pygame.draw.circle(c, (70, 160, 70), (x, H - 250), 70)
        pygame.draw.rect(c, (90, 170, 80), (0, H - 40, W, 40))
        for it in self.items:
            x, y = it["x"], it["y"]
            if it["k"] == "bomb":
                pygame.draw.circle(c, (30, 30, 35), (x, y), 16)
                pygame.draw.line(c, (140, 100, 60), (x + 8, y - 12), (x + 14, y - 22), 3)
                if self.frame % 6 < 3:
                    pygame.draw.circle(c, (255, 200, 60), (x + 14, y - 23), 4)
            else:
                col = (255, 215, 60) if it["k"] == "gold" else it["f"][1]
                pygame.draw.circle(c, col, (x, y), 16)
                pygame.draw.circle(c, mix(col, (255, 255, 255), 0.5), (x - 5, y - 5), 5)
                pygame.draw.line(c, (90, 60, 30), (x, y - 15), (x + 3, y - 24), 3)
                pygame.draw.ellipse(c, (70, 170, 70), (x + 2, y - 24, 12, 6))
        bx, by = self.x, H - 70
        col = (255, 215, 60) if self.gold else (170, 110, 50)
        pygame.draw.polygon(c, col, [(bx - 60, by - 10), (bx + 60, by - 10), (bx + 45, by + 30), (bx - 45, by + 30)])
        for k in range(-45, 50, 15):
            pygame.draw.line(c, mix(col, (0, 0, 0), 0.3), (bx + k, by - 10), (bx + k * 0.75, by + 30), 2)
        pygame.draw.arc(c, mix(col, (0, 0, 0), 0.3), (bx - 50, by - 50, 100, 80), 0, math.pi, 4)
        self.draw_fx()
        self.text(f"Πόντοι {self.score}", 16, 12, 28)
        self.text("♥" * self.lives, W - 16, 10, 30, (255, 80, 100), "right")
        if self.combo > 4:
            self.text(f"Σερί x{self.combo}", 16, 48, 22, (255, 230, 90))
        if self.state == "menu":
            self.menu_overlay("ΜΑΖΕΨΕ ΦΡΟΥΤΑ", ["←/→ κουνάς το καλάθι", "Μην αφήσεις φρούτο να πέσει!",
                                                "Οι βόμβες σού τρώνε ζωή", f"Ρεκόρ: {self.best()}", "SPACE για αρχή"], (255, 180, 80))
        elif self.state == "over":
            self.menu_overlay("ΤΕΛΟΣ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"])


if __name__ == "__main__":
    Catch().run()
