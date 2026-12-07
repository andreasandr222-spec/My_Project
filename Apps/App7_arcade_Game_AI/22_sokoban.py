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

"""ΑΠΟΘΗΚΑΡΙΟΣ — σπρώξε τα κιβώτια πάνω στα σημάδια. Παιχνίδι λογικής με 10 πίστες.
Βελάκια κίνηση · U αναίρεση · R ξανά από την αρχή · N επόμενη πίστα (αν τη λύσεις)
Θυμήσου: τα κιβώτια μόνο σπρώχνονται, δεν τραβιούνται!
"""

K = pygame
LEVELS = [
    ["#####", "#@$.#", "#####"],
    ["######", "#@ $.#", "# $ .#", "######"],
    ["  ###  ", "  #.#  ", "###$###", "#.$@$.#", "###$###", "  #.#  ", "  ###  "],
    ["#######", "#.  $ #", "#  @# #", "# $  .#", "#######"],
    ["########", "#   .  #", "# $$$  #", "#. @  .#", "########"],
    [" ####  ", "##  ###", "#  $  #", "# .$. #", "## @ ##", " #####"],
    ["######", "#    #", "# #@ #", "# $* #", "# .* #", "#    #", "######"],
    ["  #####", "###   #", "#.@$  #", "### $.#", "#.##$ #", "# # . ##", "#$ *$$.#", "#   .  #", "########"],
    ["#########", "#   #   #", "# $ . $ #", "# .#@#. #", "# $ . $ #", "#   #   #", "#########"],
    ["  ######", "  #    #", "###$$$ #", "#@ $.. #", "# $... #", "#    ###", "######"],
]


class Sokoban(App):
    title = "Αποθηκάριος"
    key = "sokoban"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_u]

    def setup(self):
        self.lvl = min(self.mine.get("unlocked", 0), len(LEVELS) - 1)
        self.load()

    def load(self):
        rows = LEVELS[self.lvl]
        self.walls, self.goals, self.boxes = set(), set(), set()
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch == "#":
                    self.walls.add((x, y))
                if ch in ".*+":
                    self.goals.add((x, y))
                if ch in "$*":
                    self.boxes.add((x, y))
                if ch in "@+":
                    self.p = (x, y)
        self.gw = max(len(r) for r in rows)
        self.gh = len(rows)
        self.cs = min(64, (W - 80) // self.gw, (H - 140) // self.gh)
        self.ox = (W - self.gw * self.cs) // 2
        self.oy = 90 + (H - 110 - self.gh * self.cs) // 2
        self.hist = []
        self.moves = 0
        self.solved = False
        self.face = (0, 1)

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "play"
            for i in range(min(9, self.mine.get("unlocked", 0) + 1)):
                if self.pressed(getattr(K, f"K_{i + 1}")):
                    self.lvl = i
                    self.load()
                    self.state = "play"
            return
        if self.pressed(K.K_r):
            self.load()
            self.sfx.play("click")
        if self.pressed(K.K_u) and self.hist:
            self.p, self.boxes, self.moves = self.hist.pop()
            self.solved = False
            self.sfx.play("click")
        if self.solved:
            if self.pressed(K.K_n, K.K_SPACE, K.K_RETURN):
                if self.lvl + 1 < len(LEVELS):
                    self.lvl += 1
                    self.load()
                else:
                    self.state = "menu"
            return
        for keys, d in (((K.K_LEFT, K.K_a), (-1, 0)), ((K.K_RIGHT, K.K_d), (1, 0)), ((K.K_UP, K.K_w), (0, -1)), ((K.K_DOWN, K.K_s), (0, 1))):
            if self.pressed(*keys):
                self.face = d
                nx, ny = self.p[0] + d[0], self.p[1] + d[1]
                if (nx, ny) in self.walls:
                    break
                if (nx, ny) in self.boxes:
                    bx, by = nx + d[0], ny + d[1]
                    if (bx, by) in self.walls or (bx, by) in self.boxes:
                        break
                    self.hist.append((self.p, set(self.boxes), self.moves))
                    self.boxes.discard((nx, ny))
                    self.boxes.add((bx, by))
                    self.sfx.play("coin" if (bx, by) in self.goals else "hit")
                else:
                    self.hist.append((self.p, set(self.boxes), self.moves))
                    self.sfx.play("click")
                self.p = (nx, ny)
                self.moves += 1
                if self.boxes == self.goals:
                    self.solved = True
                    self.flash = 8
                    self.sfx.play("level")
                    for g in self.goals:
                        self.burst(self.ox + g[0] * self.cs + self.cs / 2, self.oy + g[1] * self.cs + self.cs / 2, (255, 220, 80), 14, 4)
                    self.mine["unlocked"] = max(self.mine.get("unlocked", 0), self.lvl + 1)
                    best = self.mine.get(f"l{self.lvl}")
                    if not best or self.moves < best:
                        self.mine[f"l{self.lvl}"] = self.moves
                    self.save()
                break

    def draw(self):
        c = self.canvas
        c.fill((40, 32, 28))
        cs = self.cs
        for y in range(self.gh):
            for x in range(self.gw):
                r = (self.ox + x * cs, self.oy + y * cs, cs, cs)
                if (x, y) in self.walls:
                    pygame.draw.rect(c, (120, 70, 50), r)
                    pygame.draw.rect(c, (90, 50, 35), r, 3)
                    pygame.draw.line(c, (90, 50, 35), (r[0], r[1] + cs // 2), (r[0] + cs, r[1] + cs // 2), 2)
        floor = set()
        stack = [self.p]
        while stack:
            q = stack.pop()
            if q in floor or q in self.walls or not (0 <= q[0] < self.gw and 0 <= q[1] < self.gh):
                continue
            floor.add(q)
            stack += [(q[0] + 1, q[1]), (q[0] - 1, q[1]), (q[0], q[1] + 1), (q[0], q[1] - 1)]
        for x, y in floor | self.boxes:
            pygame.draw.rect(c, (200, 185, 160) if (x + y) % 2 else (190, 175, 150), (self.ox + x * cs, self.oy + y * cs, cs, cs))
        for x, y in self.goals:
            pygame.draw.circle(c, (230, 70, 70), (self.ox + x * cs + cs / 2, self.oy + y * cs + cs / 2), cs / 5, 4)
        for x, y in self.boxes:
            on = (x, y) in self.goals
            col = (240, 200, 70) if on else (180, 120, 60)
            r = pygame.Rect(self.ox + x * cs + 4, self.oy + y * cs + 4, cs - 8, cs - 8)
            pygame.draw.rect(c, col, r, border_radius=5)
            pygame.draw.rect(c, mix(col, (0, 0, 0), 0.35), r, 3, border_radius=5)
            pygame.draw.line(c, mix(col, (0, 0, 0), 0.35), r.topleft, r.bottomright, 3)
            pygame.draw.line(c, mix(col, (0, 0, 0), 0.35), r.topright, r.bottomleft, 3)
        px, py = self.ox + self.p[0] * cs + cs / 2, self.oy + self.p[1] * cs + cs / 2
        pygame.draw.circle(c, (60, 120, 230), (px, py + cs * 0.1), cs * 0.3)
        pygame.draw.circle(c, (255, 215, 180), (px, py - cs * 0.15), cs * 0.2)
        pygame.draw.rect(c, (230, 60, 60), (px - cs * 0.2, py - cs * 0.35, cs * 0.4, cs * 0.12))
        pygame.draw.circle(c, (0, 0, 0), (px + self.face[0] * cs * 0.08 - cs * 0.07, py - cs * 0.15 + self.face[1] * 3), 2)
        pygame.draw.circle(c, (0, 0, 0), (px + self.face[0] * cs * 0.08 + cs * 0.07, py - cs * 0.15 + self.face[1] * 3), 2)
        self.draw_fx()
        done = len(self.boxes & self.goals)
        self.text(f"Πίστα {self.lvl + 1}/{len(LEVELS)}", 16, 12, 26)
        self.text(f"Κινήσεις {self.moves}", 16, 46, 20, (220, 210, 190))
        self.text(f"Κιβώτια {done}/{len(self.goals)}", W - 16, 12, 24, (255, 220, 120), "right")
        best = self.mine.get(f"l{self.lvl}")
        if best:
            self.text(f"Ρεκόρ {best} κινήσεις", W - 16, 46, 18, (220, 210, 190), "right")
        self.text("U αναίρεση · R από την αρχή", W // 2, H - 22, 18, (180, 170, 150), "center")
        if self.solved:
            self.panel((W // 2 - 260, H // 2 - 50, 520, 100), (0, 0, 0), 200, (255, 220, 80))
            self.text("ΛΥΘΗΚΕ!", W // 2, H // 2 - 18, 40, (255, 220, 80), "center")
            self.text("SPACE επόμενη πίστα", W // 2, H // 2 + 24, 22, (255, 255, 255), "center")
        if self.state == "menu":
            self.menu_overlay("ΑΠΟΘΗΚΑΡΙΟΣ", ["Σπρώξε όλα τα κιβώτια πάνω στους κόκκινους κύκλους",
                                             "Τα κιβώτια ΔΕΝ τραβιούνται, μόνο σπρώχνονται!", "U αναίρεση · R ξεκίνα την πίστα ξανά",
                                             f"Λυμένες πίστες: {self.mine.get('unlocked', 0)}/{len(LEVELS)}  (1-9 επιλογή)",
                                             "SPACE συνέχεια"], (255, 200, 120))


if __name__ == "__main__":
    Sokoban().run()
