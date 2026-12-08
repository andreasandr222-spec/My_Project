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

"""ΤΑΧΥΠΛΟΟ ΣΤΟ ΠΟΤΑΜΙ — ανέβα το ποτάμι περνώντας από τις πύλες με τις σημαδούρες!
↑ γκάζι · ↓ φρένο · ←/→ στροφή · Κάθε πύλη που χάνεις = +3 δευτερόλεπτα ποινή
Πρόσεχε τα βράχια, τους κορμούς και το ρεύμα!
"""

K = pygame
LENGTH = 14000


class Boat(App):
    title = "Ταχύπλοο στο Ποτάμι"
    key = "boat"
    test_keys = [K.K_UP, K.K_LEFT, K.K_RIGHT]

    def setup(self):
        self.course = 0
        self.reset()

    def center(self, y):
        k = self.course
        return W / 2 + math.sin(y / (700 - k * 120)) * (140 + k * 40) + math.sin(y / 260 + k) * 40

    def width(self, y):
        return 330 - self.course * 30 + math.sin(y / 900) * 50

    def reset(self):
        rnd = random.Random(self.course * 77 + 1)
        self.x, self.y = self.center(0), 0.0
        self.vx = self.vy = 0.0
        self.ang = -math.pi / 2
        self.time = 0
        self.penalty = 0
        self.gates = []
        for gy in range(600, LENGTH - 300, 520):
            cx = self.center(gy) + rnd.uniform(-1, 1) * (self.width(gy) / 2 - 90)
            self.gates.append(dict(y=gy, x=cx, w=130 - self.course * 15, state=0))
        self.rocks = []
        for ry in range(900, LENGTH - 200, 300):
            if rnd.random() < 0.6 + self.course * 0.15:
                rx = self.center(ry) + rnd.uniform(-1, 1) * (self.width(ry) / 2 - 40)
                if all(abs(ry - gt["y"]) > 120 for gt in self.gates):
                    self.rocks.append(dict(x=rx, y=ry, r=rnd.randint(18, 32), log=rnd.random() < 0.35))
        self.countdown = 150
        self.passed = 0

    def update(self):
        if self.state == "menu":
            for k in range(3):
                if self.pressed(getattr(K, f"K_{k + 1}")):
                    self.course = k
                    self.reset()
                    self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN) and self.frame - self.over_t > 30:
                self.state = "menu"
            return
        if self.countdown:
            self.countdown -= 1
            if self.countdown % 50 == 0:
                self.sfx.play("click" if self.countdown else "power")
            return
        self.time += 1
        st = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        sp = math.hypot(self.vx, self.vy)
        self.ang += st * (0.03 + min(0.03, sp * 0.004))
        thrust = 0.24 * self.held(K.K_UP, K.K_w) - 0.12 * self.held(K.K_DOWN, K.K_s)
        self.vx += math.cos(self.ang) * thrust
        self.vy += math.sin(self.ang) * thrust
        # νερό: γλιστράει πλάγια (λίγη «πρόσφυση») και ρεύμα προς τα κάτω
        fx, fy = math.cos(self.ang), math.sin(self.ang)
        fwd = self.vx * fx + self.vy * fy
        side = -self.vx * fy + self.vy * fx
        side *= 0.9
        fwd *= 0.985
        self.vx, self.vy = fx * fwd - fy * side, fy * fwd + fx * side
        self.vy += 0.03 + self.course * 0.01
        # ο κόσμος: το y μεγαλώνει προς τα πάνω (ανεβαίνουμε το ποτάμι)
        self.x += self.vx
        self.y -= self.vy
        cx, half = self.center(self.y), self.width(self.y) / 2
        if abs(self.x - cx) > half - 16:
            self.x = cx + math.copysign(half - 16, self.x - cx)
            self.vx *= -0.4
            self.vy *= 0.8
            if sp > 3:
                self.sfx.play("hit")
                self.shake = 4
        for r in self.rocks:
            dx, dy = self.x - r["x"], self.y - r["y"]
            d = math.hypot(dx, dy) or 1
            if d < r["r"] + 16:
                self.x = r["x"] + dx / d * (r["r"] + 16)
                self.y = r["y"] + dy / d * (r["r"] + 16)
                self.vx = dx / d * 3
                self.vy = -dy / d * 3
                self.sfx.play("hit")
                self.shake = 6
                self.burst(self.x, self.sy(self.y), (255, 255, 255), 10, 3)
        for gt in self.gates:
            if gt["state"] == 0 and self.y > gt["y"]:
                if abs(self.x - gt["x"]) < gt["w"] / 2:
                    gt["state"] = 1
                    self.passed += 1
                    self.sfx.play("coin")
                    self.float_text(self.x, self.sy(self.y) - 40, "ΠΥΛΗ!", (120, 255, 140))
                else:
                    gt["state"] = 2
                    self.penalty += 180
                    self.sfx.play("lose")
                    self.float_text(self.x, self.sy(self.y) - 40, "+3 δλ ΠΟΙΝΗ", (255, 100, 100))
        if self.frame % 3 == 0 and sp > 2:
            self.burst(self.x - fx * 22, self.sy(self.y) - fy * 22, (230, 245, 255), 1, 1, 30, 6)
        if self.y >= LENGTH:
            self.state = "over"
            self.over_t = self.frame
            total = self.time + self.penalty
            self.total = total
            key = f"c{self.course}"
            self.new_best = not self.mine.get(key) or total < self.mine[key]
            if self.new_best:
                self.mine[key] = total
                self.save()
            self.sfx.play("level")

    def sy(self, wy):
        return H - 140 - (wy - self.y)

    @staticmethod
    def fmt(t):
        return f"{t // 3600}:{t // 60 % 60:02d}.{t % 60 * 100 // 60:02d}"

    def draw(self):
        c = self.canvas
        land = [(70, 140, 70), (200, 170, 110), (120, 120, 110)][self.course]
        c.fill(land)
        pts_l, pts_r = [], []
        for sy in range(-20, H + 40, 20):
            wy = self.y + (H - 140 - sy)
            cx, half = self.center(wy), self.width(wy) / 2
            pts_l.append((cx - half, sy))
            pts_r.append((cx + half, sy))
        pygame.draw.polygon(c, (50, 120, 200), pts_l + pts_r[::-1])
        for k in range(30):
            wy = (k * 173) % 2000
            yy = (self.y * 1.0 + wy) % 2000
            sy = H - 140 - (yy - self.y % 2000) % 2000 + 200
            if -10 < sy < H:
                wyw = self.y + (H - 140 - sy)
                x = self.center(wyw) + math.sin(k * 3.7) * self.width(wyw) * 0.35
                pygame.draw.line(c, (110, 170, 235), (x - 12, sy), (x + 12, sy), 2)
        pygame.draw.lines(c, mix(land, (0, 0, 0), 0.25), False, pts_l, 6)
        pygame.draw.lines(c, mix(land, (0, 0, 0), 0.25), False, pts_r, 6)
        fy_ = self.sy(LENGTH)
        if -20 < fy_ < H:
            cx, half = self.center(LENGTH), self.width(LENGTH) / 2
            for k in range(int((2 * half) // 20)):
                pygame.draw.rect(c, (0, 0, 0) if k % 2 else (255, 255, 255), (cx - half + k * 20, fy_ - 10, 20, 20))
        for gt in self.gates:
            y = self.sy(gt["y"])
            if -30 < y < H + 30:
                col = (240, 240, 240) if gt["state"] == 0 else (90, 230, 120) if gt["state"] == 1 else (230, 80, 80)
                for side, bc in ((-1, (230, 60, 60)), (1, (60, 200, 90))):
                    bx = gt["x"] + side * gt["w"] / 2
                    pygame.draw.circle(c, bc, (bx, y + math.sin(self.frame / 10 + side) * 2), 11)
                    pygame.draw.circle(c, (255, 255, 255), (bx, y - 3), 4)
                for k in range(0, int(gt["w"]) - 20, 14):
                    pygame.draw.circle(c, col, (gt["x"] - gt["w"] / 2 + 10 + k, y), 2)
        for r in self.rocks:
            y = self.sy(r["y"])
            if -40 < y < H + 40:
                if r["log"]:
                    pygame.draw.rect(c, (120, 80, 45), (r["x"] - r["r"] - 10, y - 10, 2 * r["r"] + 20, 20), border_radius=9)
                    pygame.draw.circle(c, (160, 120, 80), (r["x"] + r["r"] + 6, y), 8)
                else:
                    pygame.draw.circle(c, (110, 110, 120), (r["x"], y), r["r"])
                    pygame.draw.circle(c, (150, 150, 160), (r["x"] - r["r"] * 0.3, y - r["r"] * 0.3), r["r"] * 0.4)
        self.draw_fx()
        boat = pygame.Surface((56, 26), pygame.SRCALPHA)
        pygame.draw.polygon(boat, (250, 250, 250), [(0, 3), (40, 0), (56, 13), (40, 26), (0, 23)])
        pygame.draw.polygon(boat, (230, 60, 60), [(0, 3), (40, 0), (56, 13), (40, 26), (0, 23)], 3)
        pygame.draw.rect(boat, (70, 130, 220), (16, 7, 16, 12), border_radius=3)
        rot = pygame.transform.rotate(boat, -math.degrees(self.ang))
        c.blit(rot, rot.get_rect(center=(self.x, self.sy(self.y))))
        self.text(f"Χρόνος {self.fmt(self.time + self.penalty)}", 16, 10, 26)
        self.text(f"Πύλες {self.passed}/{len(self.gates)}", 16, 42, 20, (255, 255, 255))
        pygame.draw.rect(c, (0, 0, 0), (W - 30, 40, 10, H - 80))
        pygame.draw.rect(c, (255, 230, 90), (W - 30, H - 40 - (H - 80) * self.y / LENGTH, 10, 6))
        best = self.mine.get(f"c{self.course}")
        if best:
            self.text(f"Ρεκόρ {self.fmt(best)}", W - 46, 10, 20, (255, 220, 120), "right")
        if self.countdown and self.state == "play":
            self.text(str(self.countdown // 50 + 1), W // 2, H // 2 - 100, 90, (255, 230, 90), "center")
        if self.state == "menu":
            self.menu_overlay("ΤΑΧΥΠΛΟΟ ΣΤΟ ΠΟΤΑΜΙ", ["↑ γκάζι · ←/→ στροφή · ↓ φρένο", "Πέρνα ΑΝΑΜΕΣΑ στις σημαδούρες κάθε πύλης",
                                                    "Χαμένη πύλη = +3 δευτερόλεπτα", "1 = Πράσινο ποτάμι   2 = Φαράγγι   3 = Ορμητικό"],
                              (120, 200, 255))
        elif self.state == "over":
            self.menu_overlay("ΤΕΡΜΑΤΙΣΕΣ!", [f"Χρόνος: {self.fmt(self.total)}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                             f"Πύλες {self.passed}/{len(self.gates)} · ποινές {self.penalty // 60} δλ", "SPACE μενού"])


if __name__ == "__main__":
    Boat().run()
