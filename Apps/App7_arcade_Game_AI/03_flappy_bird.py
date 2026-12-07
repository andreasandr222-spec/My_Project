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

"""ΦΤΕΡΟΥΓΙΣΜΑΤΑ — πέρνα ανάμεσα από τους σωλήνες. Ένα κουμπί, μεγάλος εθισμός!
Space/↑ φτερούγισμα · Μετάλλια: 10 χάλκινο, 25 ασημένιο, 50 χρυσό, 100 πλατινένιο
"""

K = pygame
SEASONS = [((110, 200, 255), (90, 200, 90), (60, 160, 60)), ((255, 170, 110), (210, 120, 50), (160, 80, 30)),
           ((40, 50, 110), (90, 90, 160), (60, 60, 120)), ((200, 230, 255), (240, 250, 255), (170, 190, 210)),
           ((255, 150, 200), (255, 120, 170), (200, 80, 130))]
MEDALS = [(100, "ΠΛΑΤΙΝΕΝΙΟ", (200, 240, 255)), (50, "ΧΡΥΣΟ", (255, 210, 60)), (25, "ΑΣΗΜΕΝΙΟ", (210, 210, 220)),
          (10, "ΧΑΛΚΙΝΟ", (205, 127, 50))]


class Flappy(App):
    title = "Φτερουγίσματα"
    key = "flappy"
    test_keys = [K.K_SPACE]

    def setup(self):
        rnd = random.Random(1)
        self.clouds = [[rnd.randint(0, W), rnd.randint(30, 250), rnd.uniform(0.3, 0.8)] for _ in range(8)]
        self.hills = [rnd.randint(40, 120) for _ in range(30)]
        self.reset()

    def reset(self):
        self.y, self.vy = H / 2, 0.0
        self.pipes = []
        self.coins = []
        self.score = 0
        self.timer = 0
        self.scroll = 0.0
        self.started = False

    def season(self):
        return SEASONS[(self.score // 10) % len(SEASONS)]

    def add_pipe(self):
        gap = max(130, 190 - self.score * 1.2)
        cy = random.randint(120 + int(gap / 2), H - 90 - int(gap / 2))
        move = self.score >= 20 and random.random() < 0.5
        self.pipes.append(dict(x=W + 40, cy=cy, gap=gap, passed=False, move=move, ph=random.random() * 6))
        if random.random() < 0.5:
            self.coins.append([W + 40 + 160, cy + random.randint(-40, 40)])

    def update(self):
        flap = self.pressed(K.K_SPACE, K.K_UP, K.K_w, K.K_RETURN)
        if self.state == "menu":
            self.y = H / 2 + math.sin(self.frame / 15) * 20
            if flap:
                self.reset()
                self.state = "play"
                self.vy = -8
            return
        if self.state == "over":
            self.vy = min(self.vy + 0.6, 12)
            self.y = min(H - 70, self.y + self.vy)
            if flap and self.frame - self.over_t > 40:
                self.reset()
                self.state = "play"
                self.vy = -8
            return
        if flap:
            self.vy = -8
            self.sfx.play("jump")
            self.burst(240, self.y + 10, (255, 255, 255), 4, 2, 12, 3)
        self.vy = min(self.vy + 0.45, 11)
        self.y += self.vy
        speed = 3.4 + min(2.5, self.score * 0.04)
        self.scroll += speed
        self.timer -= speed
        if self.timer <= 0:
            self.add_pipe()
            self.timer = 270
        br = pygame.Rect(236, self.y - 12, 30, 24)
        for p in self.pipes:
            p["x"] -= speed
            if p["move"]:
                p["cy"] += math.sin(self.frame / 30 + p["ph"]) * 1.4
            top = pygame.Rect(p["x"], -10, 70, p["cy"] - p["gap"] / 2 + 10)
            bot = pygame.Rect(p["x"], p["cy"] + p["gap"] / 2, 70, H)
            if br.colliderect(top) or br.colliderect(bot):
                self.die()
                return
            if not p["passed"] and p["x"] + 70 < 236:
                p["passed"] = True
                self.score += 1
                self.sfx.play("coin")
                if self.score % 10 == 0:
                    self.sfx.play("level")
                    self.float_text(W // 2, 160, "ΝΕΑ ΕΠΟΧΗ!", (255, 255, 255), 34)
        for cn in self.coins:
            cn[0] -= speed
            if br.inflate(10, 10).collidepoint(cn):
                cn[0] = -100
                self.score += 2
                self.float_text(250, self.y - 30, "+2", (255, 220, 60))
                self.sfx.play("power")
        self.pipes = [p for p in self.pipes if p["x"] > -80]
        self.coins = [c for c in self.coins if c[0] > -20]
        if self.y > H - 70 or self.y < -40:
            self.die()

    def die(self):
        self.state = "over"
        self.over_t = self.frame
        self.shake = 12
        self.flash = 8
        self.sfx.play("hit")
        self.sfx.play("lose")
        self.burst(250, self.y, (255, 220, 60), 30, 6)
        self.new_best = self.record(self.score)
        self.mine["games"] = self.mine.get("games", 0) + 1
        self.save()

    def draw(self):
        c = self.canvas
        sky, ground, dark = self.season()
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix(sky, (255, 255, 255), i / H * 0.5), (0, i, W, 10))
        for cl in self.clouds:
            x = (cl[0] - self.scroll * cl[2] * 0.3) % (W + 200) - 100
            for dx, r in ((0, 26), (24, 32), (52, 24)):
                pygame.draw.circle(c, (255, 255, 255), (x + dx, cl[1]), r)
        for i, h in enumerate(self.hills):
            x = (i * 80 - self.scroll * 0.4) % (30 * 80) - 80
            pygame.draw.circle(c, mix(ground, sky, 0.4), (x, H - 70), h + 40)
        for p in self.pipes:
            for rect in ((p["x"], -10, 70, p["cy"] - p["gap"] / 2 + 10), (p["x"], p["cy"] + p["gap"] / 2, 70, H)):
                pygame.draw.rect(c, ground, rect)
                pygame.draw.rect(c, mix(ground, (255, 255, 255), 0.3), (rect[0] + 8, rect[1], 10, rect[3]))
                pygame.draw.rect(c, dark, rect, 3)
            pygame.draw.rect(c, ground, (p["x"] - 6, p["cy"] - p["gap"] / 2 - 26, 82, 26))
            pygame.draw.rect(c, dark, (p["x"] - 6, p["cy"] - p["gap"] / 2 - 26, 82, 26), 3)
            pygame.draw.rect(c, ground, (p["x"] - 6, p["cy"] + p["gap"] / 2, 82, 26))
            pygame.draw.rect(c, dark, (p["x"] - 6, p["cy"] + p["gap"] / 2, 82, 26), 3)
        for x, y in self.coins:
            w = abs(math.sin(self.frame / 8)) * 14 + 3
            pygame.draw.ellipse(c, (255, 210, 50), (x - w / 2, y - 10, w, 20))
        pygame.draw.rect(c, mix(ground, (120, 80, 40), 0.6), (0, H - 70, W, 70))
        for x in range(-int(self.scroll) % 40 - 40, W, 40):
            pygame.draw.polygon(c, ground, [(x, H - 70), (x + 20, H - 70), (x + 10, H - 58)])
        pygame.draw.rect(c, ground, (0, H - 74, W, 8))
        self.draw_bird()
        self.draw_fx()
        if self.state != "menu":
            self.text(str(self.score), W // 2, 60, 70, (255, 255, 255), "center")
        if self.state == "menu":
            self.menu_overlay("ΦΤΕΡΟΥΓΙΣΜΑΤΑ", ["Πάτα SPACE για να πετάξεις", "Πέρνα από τα κενά των σωλήνων",
                                               "Κάθε 10 πόντους αλλάζει η εποχή!", f"Ρεκόρ: {self.best()}"], (255, 230, 90))
        elif self.state == "over":
            medal = next(((n, cc) for s, n, cc in MEDALS if self.score >= s), None)
            lines = [f"Πόντοι: {self.score}" + ("   ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), f"Ρεκόρ: {self.best()}"]
            lines.append(f"Μετάλλιο: {medal[0]}" if medal else "Πάρε 10 για μετάλλιο!")
            lines.append("SPACE ξανά")
            self.menu_overlay("ΤΟ ΠΟΥΛΑΚΙ ΕΠΕΣΕ!", lines, (255, 110, 90))
            if medal:
                pygame.draw.circle(c, medal[1], (W // 2 - 220, 330), 34)
                pygame.draw.circle(c, (255, 255, 255), (W // 2 - 220, 330), 34, 3)

    def draw_bird(self):
        c = self.canvas
        x, y = 250, self.y
        ang = clamp(-self.vy * 5, -70, 30) if self.state != "menu" else 0
        surf = pygame.Surface((60, 50), pygame.SRCALPHA)
        pygame.draw.ellipse(surf, (255, 210, 40), (8, 10, 40, 30))
        pygame.draw.ellipse(surf, (230, 150, 20), (8, 10, 40, 30), 2)
        wing = 6 if (self.frame // 5) % 2 else -4
        pygame.draw.ellipse(surf, (255, 240, 150), (10, 18 + wing, 20, 12))
        pygame.draw.circle(surf, (255, 255, 255), (38, 20), 7)
        pygame.draw.circle(surf, (0, 0, 0), (40, 20), 3)
        pygame.draw.polygon(surf, (255, 110, 40), [(44, 26), (58, 29), (44, 33)])
        rot = pygame.transform.rotate(surf, ang)
        c.blit(rot, rot.get_rect(center=(x, y)))


if __name__ == "__main__":
    Flappy().run()
