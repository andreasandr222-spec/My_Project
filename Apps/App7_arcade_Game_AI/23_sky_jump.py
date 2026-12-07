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

"""ΑΛΜΑ ΣΤΑ ΣΥΝΝΕΦΑ — αναπηδάς μόνος σου· εσύ κατευθύνεις αριστερά-δεξιά. Πόσο ψηλά θα φτάσεις;
←/→ κίνηση (βγαίνεις από τη μία άκρη, μπαίνεις από την άλλη)
Πράσινη = κανονική · Μπλε = κινείται · Καφέ = σπάει · Ελατήριο = σούπερ άλμα
"""

K = pygame


class SkyJump(App):
    title = "Άλμα στα Σύννεφα"
    key = "skyjump"
    test_keys = [K.K_LEFT, K.K_RIGHT]

    def setup(self):
        self.reset()

    def reset(self):
        self.x, self.y = W / 2, H - 100
        self.vx, self.vy = 0.0, -12.0
        self.cam = 0.0
        self.top = H - 60
        self.plats = [dict(x=W / 2 - 50, y=H - 60, w=100, k="normal", vx=0, spring=False, broken=False)]
        self.height = 0
        self.monsters = []
        while self.top > -H:
            self.add_plat()

    def add_plat(self):
        h = -self.top / 100
        gap = random.uniform(55, 70 + min(60, h * 0.6))
        self.top -= gap
        r = random.random()
        k = "move" if r < min(0.35, h / 200) else "break" if r < min(0.5, 0.1 + h / 300) else "normal"
        w = random.randint(70, 100)
        last = self.plats[-1]["x"] + self.plats[-1]["w"] / 2 if self.plats else W / 2
        px = clamp(last + random.uniform(-300, 300) - w / 2, 0, W - w)
        p = dict(x=px, y=self.top, w=w, k=k, vx=random.choice((-2, 2)) * (1 + h / 300) if k == "move" else 0,
                 spring=random.random() < 0.08 and k != "break", broken=False)
        self.plats.append(p)
        if k == "break":          # πάντα να υπάρχει σταθερή διέξοδος
            self.top -= 20
            w = random.randint(70, 100)
            self.plats.append(dict(x=clamp(last + random.uniform(-250, 250) - w / 2, 0, W - w), y=self.top, w=w, k="normal", vx=0, spring=False, broken=False))
        if h > 30 and random.random() < 0.04:
            self.monsters.append(dict(x=random.uniform(60, W - 60), y=self.top - 40, t=random.random() * 6))

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.over_t > 30):
                self.reset()
                self.state = "play"
            return
        mv = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        self.vx += mv * 0.9
        self.vx *= 0.88
        self.x = (self.x + self.vx) % W
        self.vy += 0.38
        old_y = self.y
        self.y += self.vy
        if self.vy > 0:
            for p in self.plats:
                if p["broken"]:
                    continue
                if old_y + 20 <= p["y"] <= self.y + 20 and p["x"] - 14 < self.x < p["x"] + p["w"] + 14:
                    if p["k"] == "break":
                        p["broken"] = True
                        self.sfx.play("hit")
                        self.burst(p["x"] + p["w"] / 2, p["y"] - self.cam, (150, 100, 60), 10, 3)
                        continue
                    if p["spring"] and abs(self.x - (p["x"] + p["w"] / 2)) < 22:
                        self.vy = -21
                        self.sfx.play("power")
                    else:
                        self.vy = -12
                        self.sfx.play("jump")
                    self.y = p["y"] - 20
                    break
        for p in self.plats:
            if p["k"] == "move":
                p["x"] += p["vx"]
                if p["x"] < 0 or p["x"] + p["w"] > W:
                    p["vx"] *= -1
            if p["broken"]:
                p["y"] += 8
        for m in self.monsters:
            m["t"] += 0.04
            mx = m["x"] + math.sin(m["t"]) * 60
            if abs(mx - self.x) < 34 and abs(m["y"] - self.y) < 34:
                if self.vy > 0 and self.y < m["y"]:
                    m["dead"] = True
                    self.vy = -14
                    self.sfx.play("boom")
                    self.burst(mx, m["y"] - self.cam, (160, 60, 200), 24, 5)
                else:
                    self.die()
                    return
        self.monsters = [m for m in self.monsters if not m.get("dead") and m["y"] < self.cam + H + 100]
        if self.y - self.cam < H * 0.4:
            self.cam = self.y - H * 0.4
        self.height = max(self.height, int((H - 100 - self.y) / 10))
        while self.top > self.cam - 100:
            self.add_plat()
        self.plats = [p for p in self.plats if p["y"] < self.cam + H + 50]
        if self.y - self.cam > H + 40:
            self.die()

    def die(self):
        self.state = "over"
        self.over_t = self.frame
        self.sfx.play("lose")
        self.new_best = self.record(self.height)

    def draw(self):
        c = self.canvas
        t = min(1.0, self.height / 3000)
        top = mix((130, 200, 255), (10, 10, 40), t)
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix(top, mix((230, 245, 255), (60, 30, 90), t), i / H), (0, i, W, 10))
        if t > 0.5:
            rnd = random.Random(2)
            for _ in range(70):
                pygame.draw.circle(c, (255, 255, 230), (rnd.randint(0, W), int((rnd.randint(0, H) - self.cam * 0.05) % H)), 1)
        for i in range(8):
            y = (i * 160 - self.cam * 0.3) % (H + 200) - 100
            x = (i * 271) % W
            for dx, r in ((0, 26), (30, 34), (64, 24)):
                pygame.draw.circle(c, mix(top, (255, 255, 255), 0.5), (x + dx, y), r)
        for p in self.plats:
            y = p["y"] - self.cam
            col = {"normal": (90, 200, 90), "move": (80, 150, 255), "break": (160, 110, 70)}[p["k"]]
            pygame.draw.rect(c, col, (p["x"], y, p["w"], 14), border_radius=7)
            pygame.draw.rect(c, mix(col, (255, 255, 255), 0.4), (p["x"] + 6, y + 2, p["w"] - 12, 4), border_radius=2)
            if p["k"] == "break":
                pygame.draw.line(c, (90, 60, 30), (p["x"] + p["w"] / 2, y), (p["x"] + p["w"] / 2 + 6, y + 14), 2)
            if p["spring"]:
                sx = p["x"] + p["w"] / 2
                for k in range(3):
                    pygame.draw.line(c, (200, 200, 210), (sx - 8, y - 3 - k * 5), (sx + 8, y - 6 - k * 5), 3)
        for m in self.monsters:
            mx, my = m["x"] + math.sin(m["t"]) * 60, m["y"] - self.cam
            pygame.draw.circle(c, (160, 60, 200), (mx, my), 26)
            for k in range(6):
                a = k / 6 * math.tau + self.frame * 0.05
                pygame.draw.circle(c, (120, 40, 160), (mx + math.cos(a) * 26, my + math.sin(a) * 26), 8)
            pygame.draw.circle(c, (255, 255, 255), (mx, my - 4), 10)
            pygame.draw.circle(c, (0, 0, 0), (mx + (self.x - mx) / 60, my - 4), 5)
        x, y = self.x, self.y - self.cam
        squash = 1 + clamp(-self.vy / 40, -0.2, 0.3)
        for dx in (0, -W, W):
            pygame.draw.ellipse(c, (255, 200, 60), (x + dx - 18 / squash, y - 22 * squash, 36 / squash, 40 * squash))
            pygame.draw.circle(c, (255, 255, 255), (x + dx + 6, y - 8), 7)
            pygame.draw.circle(c, (0, 0, 0), (x + dx + 8, y - 8), 3)
            pygame.draw.polygon(c, (255, 120, 40), [(x + dx + 16, y - 2), (x + dx + 26, y), (x + dx + 16, y + 4)])
        self.draw_fx()
        self.text(f"{self.height} μ", 16, 12, 36)
        self.text(f"Ρεκόρ {self.best()} μ", W - 16, 14, 22, (255, 255, 255), "right")
        if self.state == "menu":
            self.menu_overlay("ΑΛΜΑ ΣΤΑ ΣΥΝΝΕΦΑ", ["Αναπηδάς μόνος σου! ←/→ για κατεύθυνση",
                                                  "Καφέ πλατφόρμες σπάνε · Ελατήρια = σούπερ άλμα",
                                                  "Πάτα τα τέρατα από πάνω", f"Ρεκόρ: {self.best()} μ", "SPACE για αρχή"], (255, 220, 90))
        elif self.state == "over":
            self.menu_overlay("ΕΠΕΣΕΣ!", [f"Ύψος: {self.height} μ" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"], (255, 120, 100))


if __name__ == "__main__":
    SkyJump().run()
