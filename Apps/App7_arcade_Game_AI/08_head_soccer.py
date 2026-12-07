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

"""ΚΕΦΑΛΟΣΦΑΙΡΙΣΗ — ποδόσφαιρο με τεράστια κεφάλια! Ενάντια στον υπολογιστή ή σε φίλο.
Παίκτης 1: A/D κίνηση · W άλμα · S σουτ
Παίκτης 2: ←/→ κίνηση · ↑ άλμα · ↓ σουτ
Πρώτος στα 5 γκολ ή όποιος προηγείται στα 90 δευτερόλεπτα
"""

K = pygame
FLOOR = 470
GOAL_H = 150
GOAL_W = 70
GRAV = 0.55
TEAMS = [("Γαλανόλευκοι", (40, 110, 230), (255, 255, 255)), ("Κόκκινοι", (220, 40, 50), (255, 230, 90)),
         ("Πράσινοι", (40, 170, 80), (255, 255, 255)), ("Μαύροι", (40, 40, 40), (255, 210, 40))]


class Player:
    def __init__(self, x, side, team, keys):
        self.x, self.y = x, FLOOR - 40
        self.vx = self.vy = 0.0
        self.side = side            # -1 αριστερά (επιτίθεται δεξιά), 1 δεξιά
        self.team = team
        self.keys = keys            # left, right, jump, kick
        self.kick = 0
        self.r = 34


class Soccer(App):
    title = "Κεφαλοσφαίριση"
    key = "soccer"
    test_keys = [K.K_a, K.K_d, K.K_w, K.K_s]

    def setup(self):
        self.mode = 1
        self.t1, self.t2 = 0, 1
        self.crowd = [(random.randint(0, W), random.randint(30, 160), hsv(random.randint(0, 360), 0.6, 0.9)) for _ in range(160)]
        self.new_match()

    def new_match(self):
        self.score = [0, 0]
        self.time = 90 * 60
        self.kickoff()

    def kickoff(self, toward=0):
        self.p1 = Player(220, -1, self.t1, (K.K_a, K.K_d, K.K_w, K.K_s))
        self.p2 = Player(W - 220, 1, self.t2, (K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN))
        self.bx, self.by = W / 2, 200
        self.bvx, self.bvy = toward * 2.0, 0.0
        self.spin = 0.0
        self.goal_t = 0
        self.cpu_think = 0

    def control(self, p, left, right, jump, kick):
        acc = 0.9
        if left:
            p.vx -= acc
        if right:
            p.vx += acc
        p.vx *= 0.82
        on_ground = p.y >= FLOOR - p.r - 6
        if jump and on_ground:
            p.vy = -12.5
            self.sfx.play("jump")
        if kick and p.kick <= 0:
            p.kick = 16
        p.kick -= 1

    def cpu(self, p):
        # απλή αλλά αξιοπρεπής τεχνητή νοημοσύνη
        goal_x = W - 30
        bx, by = self.bx, self.by
        defend = bx > W * 0.55 or self.bvx > 4
        target = bx + 30 if not defend else max(bx + 40, W - 160)
        if bx > p.x:
            target = bx + 50                          # να βρεθεί πίσω από την μπάλα
        left = p.x > target + 10
        right = p.x < target - 10
        jump = abs(bx - p.x) < 90 and by < p.y - 40 and self.bvy > -2 and random.random() < 0.35
        kick = abs(bx - p.x) < 70 and abs(by - p.y) < 70 and bx < p.x
        return left, right, jump, kick

    def physics_player(self, p, other):
        p.vy += GRAV
        p.x += p.vx
        p.y += p.vy
        if p.y > FLOOR - p.r - 6:
            p.y = FLOOR - p.r - 6
            p.vy = 0
        p.x = clamp(p.x, GOAL_W + p.r - 20, W - GOAL_W - p.r + 20)
        d = p.x - other.x
        if abs(d) < p.r * 2 and abs(p.y - other.y) < p.r * 2:
            push = (p.r * 2 - abs(d)) / 2 * (1 if d > 0 else -1)
            p.x += push
            other.x -= push

    def ball_vs_player(self, p):
        # κεφάλι
        dx, dy = self.bx - p.x, self.by - (p.y - 10)
        d = math.hypot(dx, dy)
        rr = p.r + 16
        if d < rr and d > 0:
            nx, ny = dx / d, dy / d
            self.bx = p.x + nx * rr
            self.by = p.y - 10 + ny * rr
            rel = (self.bvx - p.vx) * nx + (self.bvy - p.vy) * ny
            if rel < 0:
                self.bvx -= 1.8 * rel * nx
                self.bvy -= 1.8 * rel * ny
                self.bvx += p.vx * 0.5
                self.bvy += min(0, p.vy) * 0.5
                self.sfx.play("click")
        # πόδι / σουτ
        fx = p.x - p.side * 26
        fy = p.y + p.r
        if p.kick > 8 and math.hypot(self.bx - fx, self.by - fy) < 46:
            power = 15
            self.bvx = -p.side * power + p.vx * 0.3
            self.bvy = -7.5 - random.uniform(0, 2)
            self.spin = -p.side * 0.3
            p.kick = 7
            self.sfx.play("shoot")
            self.burst(self.bx, self.by, (255, 255, 255), 8, 4)
            self.shake = 4

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_3):
                self.t1 = (self.t1 + 1) % len(TEAMS)
                if self.t1 == self.t2:
                    self.t1 = (self.t1 + 1) % len(TEAMS)
            if self.pressed(K.K_4):
                self.t2 = (self.t2 + 1) % len(TEAMS)
                if self.t2 == self.t1:
                    self.t2 = (self.t2 + 1) % len(TEAMS)
            if self.pressed(K.K_1, K.K_2):
                self.mode = 1 if self.pressed(K.K_1) else 2
                self.new_match()
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        if self.goal_t:
            self.goal_t -= 1
            self.bvx *= 0.95
            if self.goal_t == 0:
                if max(self.score) >= 5:
                    self.finish()
                else:
                    self.kickoff(self.last_scorer)
            return
        p1, p2 = self.p1, self.p2
        self.control(p1, *(self.held(k) for k in p1.keys))
        if self.mode == 2:
            self.control(p2, *(self.held(k) for k in p2.keys))
        else:
            self.control(p2, *self.cpu(p2))
        self.physics_player(p1, p2)
        self.physics_player(p2, p1)
        # μπάλα
        self.bvy += GRAV * 0.8
        self.bvx *= 0.995
        self.bx += self.bvx
        self.by += self.bvy
        self.spin += self.bvx * 0.01
        if self.by > FLOOR - 16:
            self.by = FLOOR - 16
            self.bvy *= -0.7
            self.bvx *= 0.97
            if abs(self.bvy) < 1.5:
                self.bvy = 0
        if self.by < 16:
            self.by = 16
            self.bvy = abs(self.bvy)
        # δοκάρια (πάνω από τις εστίες)
        for gx0, gx1 in ((0, GOAL_W), (W - GOAL_W, W)):
            top = FLOOR - GOAL_H
            if gx0 - 10 < self.bx < gx1 + 10 and top - 16 < self.by < top + 6:
                if self.bvy > 0:
                    self.by = top - 16
                    self.bvy *= -0.6
                else:
                    self.by = top + 6
                    self.bvy = abs(self.bvy)
                self.sfx.play("hit")
        # γκολ ή τοίχος
        for i, (inside, wall) in enumerate(((self.bx < GOAL_W - 10, self.bx < 16), (self.bx > W - GOAL_W + 10, self.bx > W - 16))):
            low = self.by > FLOOR - GOAL_H
            if inside and low:
                scorer = 1 if i == 0 else 0
                self.score[scorer] += 1
                self.last_scorer = -1 if scorer == 0 else 1
                self.goal_t = 120
                self.shake = 16
                self.flash = 8
                self.sfx.play("level")
                self.sfx.play("boom")
                col = TEAMS[self.t1 if scorer == 0 else self.t2][1]
                for k in range(4):
                    self.burst(self.bx, self.by, col, 20, 9, 60, 6, 0.15)
                self.goal_text = f"ΓΚΟΟΟΛ! {TEAMS[self.t1 if scorer == 0 else self.t2][0]}"
                return
            if wall and not low:
                self.bvx = -self.bvx * 0.8
                self.bx = clamp(self.bx, 16, W - 16)
        self.ball_vs_player(p1)
        self.ball_vs_player(p2)
        self.time -= 1
        if self.time <= 0:
            if self.score[0] == self.score[1]:
                self.time = 1                         # χρυσό γκολ
                self.golden = True
            else:
                self.finish()

    def finish(self):
        self.state = "over"
        self.sfx.play("power")
        if self.mode == 1:
            key = "wins" if self.score[0] > self.score[1] else "losses"
            self.mine[key] = self.mine.get(key, 0) + 1
            self.save()

    def draw_player(self, p):
        c = self.canvas
        _, col, col2 = TEAMS[p.team]
        x, y = p.x, p.y
        pygame.draw.ellipse(c, (0, 0, 0), (x - 30, FLOOR - 10, 60, 10))
        # πόδι
        ang = -1.2 if p.kick > 8 else 0.2
        fx = x - p.side * 10 + (-p.side) * math.sin(ang + 1.4) * 26
        fy = y + 24 + math.cos(ang + 1.4) * 10
        pygame.draw.line(c, col2, (x - p.side * 6, y + 20), (fx, fy), 9)
        pygame.draw.ellipse(c, (30, 30, 30), (fx - 12, fy - 4, 24, 12))
        pygame.draw.rect(c, col, (x - 20, y + 4, 40, 26), border_radius=8)
        # κεφάλι
        pygame.draw.circle(c, (255, 210, 170), (x, y - 10), p.r)
        pygame.draw.circle(c, (200, 150, 120), (x, y - 10), p.r, 2)
        pygame.draw.arc(c, col, (x - p.r, y - 10 - p.r, p.r * 2, p.r * 2), 0.2, math.pi - 0.2, 10)
        ex = x - p.side * 12
        look = clamp((self.bx - x) / 200, -1, 1) * 3
        pygame.draw.circle(c, (255, 255, 255), (ex, y - 14), 10)
        pygame.draw.circle(c, (0, 0, 0), (ex + look, y - 14 + clamp((self.by - y) / 200, -1, 1) * 3), 5)
        pygame.draw.arc(c, (120, 40, 40), (ex - 12, y - 2, 20, 12), math.pi, math.tau, 3)

    def draw(self):
        c = self.canvas
        for i in range(0, 200, 8):
            pygame.draw.rect(c, mix((20, 30, 70), (60, 80, 140), i / 200), (0, i, W, 8))
        for x, y, col in self.crowd:
            jump = math.sin(self.frame / 5 + x) * 3 if self.goal_t else 0
            pygame.draw.circle(c, col, (x, y + jump), 6)
        pygame.draw.rect(c, (40, 40, 60), (0, 170, W, 20))
        for i in range(0, H - 190, 20):
            pygame.draw.rect(c, (60, 160, 70) if (i // 20) % 2 else (70, 175, 80), (0, 190 + i, W, 20))
        pygame.draw.line(c, (240, 240, 240), (W // 2, 190), (W // 2, FLOOR), 3)
        pygame.draw.circle(c, (240, 240, 240), (W // 2, FLOOR), 70, 3)
        pygame.draw.rect(c, (90, 70, 50), (0, FLOOR, W, H - FLOOR))
        pygame.draw.line(c, (240, 240, 240), (0, FLOOR), (W, FLOOR), 4)
        for side, gx in ((0, 0), (1, W - GOAL_W)):
            top = FLOOR - GOAL_H
            net = pygame.Surface((GOAL_W, GOAL_H), pygame.SRCALPHA)
            for i in range(0, GOAL_W, 10):
                pygame.draw.line(net, (255, 255, 255, 90), (i, 0), (i, GOAL_H))
            for j in range(0, GOAL_H, 10):
                pygame.draw.line(net, (255, 255, 255, 90), (0, j), (GOAL_W, j))
            c.blit(net, (gx, top))
            pygame.draw.rect(c, (250, 250, 250), (gx, top - 6, GOAL_W, 8))
            post = GOAL_W - 6 if side == 0 else 0
            pygame.draw.rect(c, (250, 250, 250), (gx + post, top - 6, 6, GOAL_H + 6))
        self.draw_player(self.p1)
        self.draw_player(self.p2)
        # μπάλα
        bx, by = self.bx, self.by
        pygame.draw.ellipse(c, (0, 0, 0), (bx - 14, FLOOR - 6, 28, 8))
        pygame.draw.circle(c, (255, 255, 255), (bx, by), 16)
        for k in range(5):
            a = self.spin + k * math.tau / 5
            pygame.draw.circle(c, (30, 30, 30), (bx + math.cos(a) * 9, by + math.sin(a) * 9), 4)
        pygame.draw.circle(c, (30, 30, 30), (bx, by), 16, 2)
        self.draw_fx()
        # πίνακας
        self.panel((W // 2 - 190, 8, 380, 56), (10, 10, 20), 220)
        self.text(f"{self.score[0]}", W // 2 - 60, 36, 40, TEAMS[self.t1][1], "center")
        self.text(f"{self.score[1]}", W // 2 + 60, 36, 40, TEAMS[self.t2][1], "center")
        secs = max(0, self.time // 60)
        self.text("ΧΡΥΣΟ ΓΚΟΛ" if getattr(self, "golden", False) and self.time <= 1 else f"{secs // 60}:{secs % 60:02d}",
                  W // 2, 36, 22, (255, 255, 255), "center")
        self.text(TEAMS[self.t1][0], W // 2 - 180, 18, 16, (230, 230, 240))
        self.text(TEAMS[self.t2][0] if self.mode == 2 else "Υπολογιστής", W // 2 + 180, 18, 16, (230, 230, 240), "right")
        if self.goal_t:
            s = 1 + math.sin(self.goal_t / 6) * 0.1
            self.text(self.goal_text, W // 2, 160, int(56 * s), (255, 230, 90), "center")
        if self.state == "menu":
            self.menu_overlay("ΚΕΦΑΛΟΣΦΑΙΡΙΣΗ", ["1 = εναντίον υπολογιστή   ·   2 = δύο παίκτες",
                                                f"3: ομάδα σου → {TEAMS[self.t1][0]}    4: αντίπαλος → {TEAMS[self.t2][0]}",
                                                "Π1: A/D κίνηση · W άλμα · S σουτ", "Π2: βελάκια · ↑ άλμα · ↓ σουτ",
                                                f"Νίκες {self.mine.get('wins', 0)} – Ήττες {self.mine.get('losses', 0)}"], (120, 255, 140))
        elif self.state == "over":
            a, b = self.score
            if a == b:
                title = "ΙΣΟΠΑΛΙΑ!"
            else:
                title = ("ΚΕΡΔΙΣΑΝ ΟΙ " + TEAMS[self.t1 if a > b else self.t2][0].upper() + "!")
            self.menu_overlay(title, [f"{a} – {b}", "SPACE μενού"], (255, 230, 90))


if __name__ == "__main__":
    Soccer().run()
