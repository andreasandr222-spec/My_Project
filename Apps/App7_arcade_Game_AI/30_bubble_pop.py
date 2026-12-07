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

"""ΦΟΥΣΚΕΣ — ρίξε φούσκες και ένωσε 3 ή περισσότερες ίδιου χρώματος για να σκάσουν!
←/→ στόχευση · Space ρίξιμο · Οι φούσκες που μένουν κρεμασμένες στον αέρα πέφτουν κι αυτές
"""

K = pygame
R = 20
COLS = 18
OX = (W - COLS * 2 * R) // 2
COLORS = [(240, 70, 80), (80, 200, 100), (80, 140, 250), (250, 210, 60), (190, 90, 240), (80, 220, 230)]
SHOOT = (W // 2, H - 40)
ROW_H = R * 1.74
DANGER = H - 110


class Bubbles(App):
    title = "Φούσκες"
    key = "bubbles"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_SPACE]

    def setup(self):
        self.reset()

    def reset(self):
        self.grid = {}
        self.ncol = 4
        for r in range(5):
            for c in range(COLS - (r % 2)):
                self.grid[(r, c)] = random.randrange(self.ncol)
        self.angle = -math.pi / 2
        self.shot = None
        self.cur = self.pick()
        self.nxt = self.pick()
        self.score = 0
        self.shots = 0
        self.falling = []
        self.offset = 0          # πόσες γραμμές έχει κατέβει η οροφή

    def pick(self):
        present = sorted(set(self.grid.values())) or [0]
        return random.choice(present)

    def pos(self, r, c):
        return OX + R + c * 2 * R + (R if (r + self.offset) % 2 else 0), 50 + R + r * ROW_H

    def neighbors(self, r, c):
        odd = (r + self.offset) % 2
        d = [(0, -1), (0, 1), (-1, 0), (1, 0), (-1, 1 if odd else -1), (1, 1 if odd else -1)]
        return [(r + dr, c + dc) for dr, dc in d]

    def snap(self, x, y):
        best, bd = None, 1e9
        r0 = int((y - 50 - R) / ROW_H)
        for r in range(max(0, r0 - 1), r0 + 2):
            maxc = COLS - ((r + self.offset) % 2)
            for c in range(maxc):
                if (r, c) in self.grid:
                    continue
                px, py = self.pos(r, c)
                d = (px - x) ** 2 + (py - y) ** 2
                if d < bd:
                    best, bd = (r, c), d
        return best

    def update(self):
        if self.state in ("menu", "over", "won"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.end_t > 30):
                self.reset()
                self.state = "play"
            return
        for f in self.falling:
            f[3] += 0.5
            f[0] += f[2]
            f[1] += f[3]
        self.falling = [f for f in self.falling if f[1] < H + 30]
        if self.shot is None:
            self.angle = clamp(self.angle + (self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)) * 0.035, -math.pi + 0.15, -0.15)
            if self.pressed(K.K_SPACE, K.K_UP, K.K_w):
                self.shot = [float(SHOOT[0]), float(SHOOT[1]), math.cos(self.angle) * 14, math.sin(self.angle) * 14, self.cur]
                self.cur, self.nxt = self.nxt, self.pick()
                self.sfx.play("shoot")
            return
        s = self.shot
        for _ in range(3):
            s[0] += s[2] / 3
            s[1] += s[3] / 3
            if s[0] < OX + R or s[0] > OX + COLS * 2 * R - R:
                s[2] *= -1
                s[0] = clamp(s[0], OX + R, OX + COLS * 2 * R - R)
            hit = s[1] < 50 + R
            if not hit:
                for (r, c) in self.grid:
                    px, py = self.pos(r, c)
                    if (px - s[0]) ** 2 + (py - s[1]) ** 2 < (2 * R - 4) ** 2:
                        hit = True
                        break
            if hit:
                self.land(s)
                return

    def land(self, s):
        cell = self.snap(s[0], s[1])
        self.shot = None
        if cell is None:
            return
        self.grid[cell] = s[4]
        self.shots += 1
        # ίδια χρώματα
        group, stack = set(), [cell]
        while stack:
            p = stack.pop()
            if p in group or self.grid.get(p) != s[4]:
                continue
            group.add(p)
            stack += self.neighbors(*p)
        if len(group) >= 3:
            for p in group:
                x, y = self.pos(*p)
                self.burst(x, y, COLORS[self.grid[p]], 8, 4)
                del self.grid[p]
            self.score += len(group) * 10
            self.sfx.play("coin")
            # ό,τι δεν κρέμεται από την οροφή πέφτει
            attached, stack = set(), [p for p in self.grid if p[0] == 0]
            while stack:
                p = stack.pop()
                if p in attached or p not in self.grid:
                    continue
                attached.add(p)
                stack += self.neighbors(*p)
            loose = [p for p in self.grid if p not in attached]
            for p in loose:
                x, y = self.pos(*p)
                self.falling.append([x, y, random.uniform(-2, 2), random.uniform(-4, -1), self.grid[p]])
                del self.grid[p]
            if loose:
                self.score += len(loose) * 25
                self.float_text(W // 2, H // 2, f"+{len(loose) * 25} ΠΤΩΣΗ!", (255, 230, 90), 34)
                self.sfx.play("power")
        else:
            self.sfx.play("click")
        if not self.grid:
            self.state = "won"
            self.end_t = self.frame
            self.new_best = self.record(self.score)
            self.sfx.play("level")
            return
        if self.shots % 8 == 0:                  # η οροφή κατεβαίνει
            self.grid = {(r + 1, c): v for (r, c), v in self.grid.items()}
            self.offset = (self.offset + 1) % 2
            new_row_cols = COLS - ((0 + self.offset) % 2)
            for c in range(new_row_cols):
                self.grid[(0, c)] = random.randrange(self.ncol)
            self.grid = {(r, c): v for (r, c), v in self.grid.items() if c < COLS - ((r + self.offset) % 2)}
            self.shake = 4
        if any(self.pos(r, c)[1] > DANGER for r, c in self.grid):
            self.state = "over"
            self.end_t = self.frame
            self.new_best = self.record(self.score)
            self.sfx.play("lose")

    def bubble(self, x, y, col):
        c = self.canvas
        pygame.draw.circle(c, COLORS[col], (x, y), R - 1)
        pygame.draw.circle(c, mix(COLORS[col], (0, 0, 0), 0.3), (x, y), R - 1, 2)
        pygame.draw.circle(c, mix(COLORS[col], (255, 255, 255), 0.6), (x - 6, y - 7), 5)

    def draw(self):
        c = self.canvas
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((30, 20, 60), (20, 50, 80), i / H), (0, i, W, 10))
        pygame.draw.rect(c, (15, 15, 30), (OX, 0, COLS * 2 * R, H))
        pygame.draw.line(c, (255, 80, 80), (OX, DANGER + R), (OX + COLS * 2 * R, DANGER + R), 2)
        for (r, cc), col in self.grid.items():
            self.bubble(*self.pos(r, cc), col)
        for x, y, _, _, col in self.falling:
            self.bubble(x, y, col)
        if self.state == "play" and self.shot is None:
            x, y, vx, vy = float(SHOOT[0]), float(SHOOT[1]), math.cos(self.angle), math.sin(self.angle)
            for k in range(60):
                x += vx * 8
                y += vy * 8
                if x < OX + R or x > OX + COLS * 2 * R - R:
                    vx *= -1
                if y < 60:
                    break
                if k % 3 == 0:
                    pygame.draw.circle(c, (220, 220, 240), (x, y), 2)
        if self.shot:
            self.bubble(self.shot[0], self.shot[1], self.shot[4])
        else:
            self.bubble(*SHOOT, self.cur)
        self.bubble(SHOOT[0] + 90, SHOOT[1] + 8, self.nxt)
        self.text("επόμενη", SHOOT[0] + 90, SHOOT[1] - 26, 14, (200, 200, 220), "center")
        self.draw_fx()
        self.text(f"Πόντοι {self.score}", 16, 12, 26)
        self.text(f"Ρεκόρ {self.best()}", W - 16, 12, 22, (255, 220, 120), "right")
        self.text(f"Η οροφή κατεβαίνει σε {8 - self.shots % 8}", W - 16, 44, 18, (200, 200, 220), "right")
        if self.state == "menu":
            self.menu_overlay("ΦΟΥΣΚΕΣ", ["←/→ στόχευση · SPACE ρίξιμο", "3 ή περισσότερες ίδιες = ΣΚΑΝΕ!",
                                         "Χρησιμοποίησε τους τοίχους για γωνίες", "Μην αφήσεις τις φούσκες να φτάσουν την κόκκινη γραμμή",
                                         f"Ρεκόρ: {self.best()}"], (120, 220, 255))
        elif self.state == "over":
            self.menu_overlay("ΕΦΤΑΣΑΝ ΚΑΤΩ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"], (255, 100, 100))
        elif self.state == "won":
            self.menu_overlay("ΚΑΘΑΡΙΣΕΣ ΤΗΝ ΟΘΟΝΗ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"])


if __name__ == "__main__":
    Bubbles().run()
