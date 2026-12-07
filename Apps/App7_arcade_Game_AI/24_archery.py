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

"""ΤΟΞΟΒΟΛΙΑ — ρύθμισε γωνία και δύναμη, πρόσεξε τον άνεμο, χτύπα το κέντρο!
↑/↓ γωνία · Κράτα SPACE για δύναμη, άφησέ το για βολή · 10 βέλη ανά γύρο
"""

K = pygame
GROUND = H - 60


class Archery(App):
    title = "Τοξοβολία"
    key = "archery"
    test_keys = [K.K_UP, K.K_DOWN, K.K_SPACE]

    def setup(self):
        self.reset()

    def reset(self):
        self.angle = 20.0
        self.power = 0.0
        self.charging = False
        self.arrow = None
        self.stuck = []
        self.arrows = 10
        self.score = 0
        self.round = 1
        self.new_target()

    def new_target(self):
        self.tx = random.randint(560, 880)
        self.ty = random.randint(150, GROUND - 90)
        self.tvy = random.choice((0, 0, 1.2, -1.2)) if self.round > 2 else 0
        self.wind = random.uniform(-0.06, 0.06) * min(1, self.round / 3)
        self.stuck = []

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.over_t > 30):
                self.reset()
                self.state = "play"
            return
        self.ty += self.tvy
        if self.ty < 120 or self.ty > GROUND - 80:
            self.tvy *= -1
        for s in self.stuck:
            s[1] += self.tvy
        if self.arrow is None:
            self.angle = clamp(self.angle + (self.held(K.K_UP, K.K_w) - self.held(K.K_DOWN, K.K_s)) * 0.8, -10, 70)
            space = self.held(K.K_SPACE)
            if space:
                self.charging = True
                self.power = min(100, self.power + 1.4)
            elif self.charging:
                a = math.radians(self.angle)
                sp = 6 + self.power * 0.17
                self.arrow = dict(x=110.0, y=GROUND - 80.0, vx=math.cos(a) * sp, vy=-math.sin(a) * sp)
                self.charging = False
                self.power = 0
                self.arrows -= 1
                self.sfx.play("shoot")
            return
        a = self.arrow
        a["vy"] += 0.18
        a["vx"] += self.wind
        a["x"] += a["vx"]
        a["y"] += a["vy"]
        # στόχος: όρθιος δίσκος (έλλειψη), χτυπάμε την κάθετη γραμμή του
        if abs(a["x"] - self.tx) < max(6, abs(a["vx"])) and abs(a["y"] - self.ty) < 70:
            d = abs(a["y"] - self.ty)
            pts = 10 if d < 8 else 8 if d < 22 else 6 if d < 38 else 4 if d < 54 else 2
            self.score += pts
            self.stuck.append([self.tx, a["y"], math.atan2(a["vy"], a["vx"])])
            self.float_text(self.tx, a["y"] - 40, "ΚΕΝΤΡΟ! 10" if pts == 10 else f"+{pts}", (255, 230, 90) if pts == 10 else (255, 255, 255), 30)
            self.sfx.play("level" if pts == 10 else "hit")
            if pts == 10:
                self.burst(self.tx, a["y"], (255, 230, 90), 24, 5)
                self.shake = 5
            self.arrow = None
        elif a["y"] > GROUND or a["x"] > W + 40 or a["x"] < -40:
            self.float_text(clamp(a["x"], 40, W - 40), GROUND - 30, "Άστοχο", (200, 200, 200))
            self.sfx.play("click")
            self.arrow = None
        if self.arrow is None and self.arrows <= 0:
            if self.score >= self.round * 40:
                self.round += 1
                self.arrows = 10
                self.sfx.play("power")
                self.float_text(W // 2, 160, f"ΓΥΡΟΣ {self.round}!", (120, 255, 160), 44)
                self.new_target()
            else:
                self.state = "over"
                self.over_t = self.frame
                self.new_best = self.record(self.score)
                self.sfx.play("lose")
        elif self.arrow is None and len(self.stuck) >= 3:
            self.new_target()

    def draw(self):
        c = self.canvas
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((120, 190, 250), (220, 240, 255), i / H), (0, i, W, 10))
        for i in range(5):
            pygame.draw.circle(c, (110, 170, 110), (i * 260, GROUND + 40), 180)
        pygame.draw.rect(c, (90, 160, 70), (0, GROUND, W, H - GROUND))
        # άνεμος
        self.text("Άνεμος", W // 2, 20, 18, (40, 60, 90), "center", False)
        wx = self.wind * 1500
        pygame.draw.line(c, (40, 60, 90), (W // 2, 48), (W // 2 + wx, 48), 5)
        if abs(wx) > 3:
            d = 1 if wx > 0 else -1
            pygame.draw.polygon(c, (40, 60, 90), [(W // 2 + wx + d * 12, 48), (W // 2 + wx, 40), (W // 2 + wx, 56)])
        # στόχος
        tx, ty = self.tx, self.ty
        pygame.draw.line(c, (110, 80, 50), (tx + 4, ty + 60), (tx + 30, GROUND), 5)
        for r, col in ((70, (255, 255, 255)), (54, (30, 30, 30)), (38, (60, 130, 230)), (22, (230, 60, 60)), (8, (255, 220, 50))):
            pygame.draw.ellipse(c, col, (tx - r * 0.22, ty - r, r * 0.44, r * 2))
        for sx, sy, ang in self.stuck:
            pygame.draw.line(c, (120, 80, 40), (sx, sy), (sx - math.cos(ang) * 40, sy - math.sin(ang) * 40), 3)
            pygame.draw.polygon(c, (230, 60, 60), [(sx - math.cos(ang) * 40, sy - math.sin(ang) * 40),
                                                   (sx - math.cos(ang) * 32 - 5, sy - math.sin(ang) * 32 - 5),
                                                   (sx - math.cos(ang) * 32 + 5, sy - math.sin(ang) * 32 + 5)])
        # τοξότης
        ax, ay = 90, GROUND - 80
        pygame.draw.circle(c, (255, 210, 170), (ax, ay - 30), 14)
        pygame.draw.rect(c, (60, 140, 70), (ax - 10, ay - 16, 20, 40), border_radius=6)
        pygame.draw.line(c, (60, 60, 80), (ax - 6, ay + 24), (ax - 10, GROUND), 6)
        pygame.draw.line(c, (60, 60, 80), (ax + 6, ay + 24), (ax + 12, GROUND), 6)
        a = math.radians(self.angle)
        pull = self.power / 100 * 18
        bx, by = ax + 20 + math.cos(a) * 4, ay
        pygame.draw.arc(c, (130, 80, 40), (bx - 30, by - 46, 60, 92), -math.pi / 2 + a, math.pi / 2 + a, 4)
        sx, sy = bx - math.cos(a) * pull, by + math.sin(a) * pull
        up = (bx - math.sin(a) * 46, by - math.cos(a) * 46)
        dn = (bx + math.sin(a) * 46, by + math.cos(a) * 46)
        pygame.draw.line(c, (230, 230, 230), up, (sx, sy), 1)
        pygame.draw.line(c, (230, 230, 230), dn, (sx, sy), 1)
        if self.arrow is None and self.state == "play":
            pygame.draw.line(c, (120, 80, 40), (sx, sy), (sx + math.cos(a) * 60, sy - math.sin(a) * 60), 3)
            # γραμμή-βοήθεια για τα πρώτα σημεία της τροχιάς
            sp = 6 + max(self.power, 30) * 0.17
            px, py, vx, vy = 110.0, ay * 1.0, math.cos(a) * sp, -math.sin(a) * sp
            for k in range(14):
                for _ in range(3):
                    vy += 0.18
                    px += vx
                    py += vy
                pygame.draw.circle(c, (255, 255, 255), (px, py), 2)
        if self.arrow:
            ar = self.arrow
            ang = math.atan2(ar["vy"], ar["vx"])
            pygame.draw.line(c, (120, 80, 40), (ar["x"], ar["y"]), (ar["x"] - math.cos(ang) * 40, ar["y"] - math.sin(ang) * 40), 3)
        pygame.draw.rect(c, (30, 30, 40), (20, H - 40, 200, 16), border_radius=8)
        pygame.draw.rect(c, mix((80, 220, 80), (255, 60, 60), self.power / 100), (20, H - 40, 2 * self.power, 16), border_radius=8)
        self.text("Δύναμη", 20, H - 64, 18)
        self.draw_fx()
        self.text(f"Πόντοι {self.score}", 16, 12, 28, (20, 30, 50), shadow=False)
        self.text(f"Γύρος {self.round} · στόχος {self.round * 40}", 16, 46, 20, (20, 30, 50), shadow=False)
        self.text(f"Βέλη {self.arrows}", W - 16, 12, 28, (20, 30, 50), "right", False)
        self.text(f"Γωνία {self.angle:.0f}°", W - 16, 46, 20, (20, 30, 50), "right", False)
        if self.state == "menu":
            self.menu_overlay("ΤΟΞΟΒΟΛΙΑ", ["↑/↓ γωνία", "Κράτα SPACE για δύναμη, άφησέ το για να ρίξεις",
                                           "Ο άνεμος σπρώχνει το βέλος!", "Μάζεψε τους πόντους του γύρου για να συνεχίσεις",
                                           f"Ρεκόρ: {self.best()}"], (255, 220, 120))
        elif self.state == "over":
            self.menu_overlay("ΤΕΛΟΣ ΒΕΛΩΝ", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                             f"Έφτασες στον γύρο {self.round}", "SPACE ξανά"])


if __name__ == "__main__":
    Archery().run()
