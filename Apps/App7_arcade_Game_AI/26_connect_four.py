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

"""ΤΕΣΣΕΡΑ ΣΤΗ ΣΕΙΡΑ — βάλε 4 πούλια στη σειρά (οριζόντια, κάθετα ή διαγώνια)!
←/→ επιλογή στήλης · Space ρίξιμο · 1 = εναντίον υπολογιστή · 2 = δύο παίκτες
"""

K = pygame
COLS, ROWS = 7, 6
CS = 70
OX, OY = (W - COLS * CS) // 2, 100
PCOL = [(240, 70, 70), (250, 210, 50)]


def winner(b):
    for y in range(ROWS):
        for x in range(COLS):
            p = b[y][x]
            if not p:
                continue
            for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
                cells = [(x + dx * k, y + dy * k) for k in range(4)]
                if all(0 <= cx < COLS and 0 <= cy < ROWS and b[cy][cx] == p for cx, cy in cells):
                    return p, cells
    return None, []


def drop_row(b, x):
    for y in range(ROWS - 1, -1, -1):
        if not b[y][x]:
            return y
    return None


def score_board(b, me):
    other = 3 - me
    s = 0
    for y in range(ROWS):
        if b[y][COLS // 2] == me:
            s += 3
    for y in range(ROWS):
        for x in range(COLS):
            for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
                cells = [(x + dx * k, y + dy * k) for k in range(4)]
                if not all(0 <= cx < COLS and 0 <= cy < ROWS for cx, cy in cells):
                    continue
                vals = [b[cy][cx] for cx, cy in cells]
                if vals.count(me) == 3 and vals.count(0) == 1:
                    s += 5
                elif vals.count(me) == 2 and vals.count(0) == 2:
                    s += 2
                if vals.count(other) == 3 and vals.count(0) == 1:
                    s -= 8
    return s


def minimax(b, depth, alpha, beta, maxing, me):
    w, _ = winner(b)
    if w == me:
        return 100000 + depth, None
    if w:
        return -100000 - depth, None
    moves = [x for x in (3, 2, 4, 1, 5, 0, 6) if drop_row(b, x) is not None]
    if not moves:
        return 0, None
    if depth == 0:
        return score_board(b, me), None
    best_move = moves[0]
    if maxing:
        val = -10 ** 9
        for x in moves:
            y = drop_row(b, x)
            b[y][x] = me
            v, _ = minimax(b, depth - 1, alpha, beta, False, me)
            b[y][x] = 0
            if v > val:
                val, best_move = v, x
            alpha = max(alpha, v)
            if alpha >= beta:
                break
    else:
        val = 10 ** 9
        for x in moves:
            y = drop_row(b, x)
            b[y][x] = 3 - me
            v, _ = minimax(b, depth - 1, alpha, beta, True, me)
            b[y][x] = 0
            if v < val:
                val, best_move = v, x
            beta = min(beta, v)
            if alpha >= beta:
                break
    return val, best_move


class ConnectFour(App):
    title = "Τέσσερα στη Σειρά"
    key = "connect4"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_SPACE]

    def setup(self):
        self.mode = 1
        self.new()

    def new(self):
        self.board = [[0] * COLS for _ in range(ROWS)]
        self.turn = 1
        self.col = 3
        self.falling = None
        self.win_cells = []
        self.result = None
        self.think = 0

    def place(self, x):
        y = drop_row(self.board, x)
        if y is None:
            return
        self.falling = dict(x=x, y=y, py=-1.0, v=0.0, p=self.turn)
        self.sfx.play("click")

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_1, K.K_2):
                self.mode = 1 if self.pressed(K.K_1) else 2
                self.new()
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.new()
                self.state = "play"
            return
        if self.falling:
            f = self.falling
            f["v"] += 0.08
            f["py"] += f["v"]
            if f["py"] >= f["y"]:
                self.board[f["y"]][f["x"]] = f["p"]
                self.sfx.play("hit")
                self.falling = None
                w, cells = winner(self.board)
                if w:
                    self.win_cells = cells
                    self.result = w
                    self.state = "over"
                    self.sfx.play("level")
                    for cx, cy in cells:
                        self.burst(OX + cx * CS + CS / 2, OY + cy * CS + CS / 2, PCOL[w - 1], 14, 4)
                    if self.mode == 1:
                        k = "wins" if w == 1 else "losses"
                        self.mine[k] = self.mine.get(k, 0) + 1
                        self.save()
                elif all(self.board[0]):
                    self.result = 0
                    self.state = "over"
                else:
                    self.turn = 3 - self.turn
                    self.think = 30
            return
        if self.mode == 1 and self.turn == 2:
            self.think -= 1
            if self.think <= 0:
                _, mv = minimax(self.board, 4, -10 ** 9, 10 ** 9, True, 2)
                if random.random() < 0.12:                    # λίγη τυχαιότητα για να κερδίζεις κι εσύ
                    mv = random.choice([x for x in range(COLS) if drop_row(self.board, x) is not None])
                self.col = mv
                self.place(mv)
            return
        self.col = (self.col + self.pressed(K.K_RIGHT, K.K_d) - self.pressed(K.K_LEFT, K.K_a)) % COLS
        if self.pressed(K.K_SPACE, K.K_RETURN, K.K_DOWN, K.K_s):
            self.place(self.col)

    def draw(self):
        c = self.canvas
        c.fill((25, 30, 60))
        if self.state != "menu" and not self.falling and self.state == "play":
            pygame.draw.circle(c, PCOL[self.turn - 1], (OX + self.col * CS + CS / 2, OY - 40 + math.sin(self.frame / 8) * 4), CS * 0.4)
        if self.falling:
            f = self.falling
            pygame.draw.circle(c, PCOL[f["p"] - 1], (OX + f["x"] * CS + CS / 2, OY + f["py"] * CS + CS / 2), CS * 0.4)
        board = pygame.Surface((COLS * CS + 20, ROWS * CS + 20), pygame.SRCALPHA)
        board.fill((40, 80, 200))
        for y in range(ROWS):
            for x in range(COLS):
                pygame.draw.circle(board, (0, 0, 0, 0), (10 + x * CS + CS / 2, 10 + y * CS + CS / 2), CS * 0.4)
        for y in range(ROWS):
            for x in range(COLS):
                p = self.board[y][x]
                if p:
                    cx, cy = OX + x * CS + CS / 2, OY + y * CS + CS / 2
                    pygame.draw.circle(c, PCOL[p - 1], (cx, cy), CS * 0.4)
                    pygame.draw.circle(c, mix(PCOL[p - 1], (0, 0, 0), 0.25), (cx, cy), CS * 0.28, 3)
        c.blit(board, (OX - 10, OY - 10))
        for x, y in self.win_cells:
            pygame.draw.circle(c, (255, 255, 255), (OX + x * CS + CS / 2, OY + y * CS + CS / 2), CS * 0.42, 4)
        self.draw_fx()
        names = ["Εσύ (κόκκινο)", "Υπολογιστής"] if self.mode == 1 else ["Κόκκινος", "Κίτρινος"]
        if self.state == "play":
            self.text(f"Σειρά: {names[self.turn - 1]}", W // 2, 26, 26, PCOL[self.turn - 1], "center")
        if self.mode == 1:
            self.text(f"Νίκες {self.mine.get('wins', 0)} · Ήττες {self.mine.get('losses', 0)}", 16, H - 34, 20, (200, 200, 230))
        if self.state == "menu":
            self.menu_overlay("ΤΕΣΣΕΡΑ ΣΤΗ ΣΕΙΡΑ", ["Βάλε 4 πούλια στη σειρά: οριζόντια, κάθετα ή διαγώνια",
                                                   "←/→ στήλη · SPACE ρίξιμο", "1 = εναντίον υπολογιστή · 2 = δύο παίκτες"], (255, 220, 80))
        elif self.state == "over":
            msg = "ΙΣΟΠΑΛΙΑ!" if self.result == 0 else f"ΚΕΡΔΙΣΕ: {names[self.result - 1].upper()}!"
            self.text(msg, W // 2, 40, 36, (255, 255, 255), "center")
            self.text("SPACE νέα παρτίδα · Esc μενού", W // 2, H - 30, 20, (200, 200, 230), "center")


if __name__ == "__main__":
    ConnectFour().run()
