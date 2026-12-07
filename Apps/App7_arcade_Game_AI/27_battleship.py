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

"""ΝΑΥΜΑΧΙΑ — βρες και βύθισε τα πλοία του υπολογιστή πριν βυθίσει τα δικά σου!
Βελάκια στόχευση · Space βολή · R τυχαία ανακατάταξη των πλοίων σου πριν ξεκινήσεις
"""

K = pygame
N = 10
CS = 34
SHIPS = [5, 4, 3, 3, 2]
LX, RX, TY = 60, W - 60 - N * CS, 110


def place_ships():
    cells = {}
    for sid, size in enumerate(SHIPS):
        while True:
            horiz = random.random() < 0.5
            x = random.randrange(N - (size if horiz else 0) + (0 if horiz else 0)) if horiz else random.randrange(N)
            y = random.randrange(N) if horiz else random.randrange(N - size + 1)
            if horiz:
                x = random.randrange(N - size + 1)
            pos = [(x + i, y) if horiz else (x, y + i) for i in range(size)]
            if all(p not in cells for p in pos):
                for p in pos:
                    cells[p] = sid
                break
    return cells


class Battleship(App):
    title = "Ναυμαχία"
    key = "battleship"
    test_keys = [K.K_LEFT, K.K_RIGHT, K.K_UP, K.K_DOWN, K.K_SPACE]

    def setup(self):
        self.new()

    def new(self):
        self.mine_ships = place_ships()
        self.enemy_ships = place_ships()
        self.my_shots = {}
        self.enemy_shots = {}
        self.cx = self.cy = 5
        self.turn = "me"
        self.wait = 0
        self.targets = []
        self.msg = "Διάλεξε στόχο!"

    def sunk(self, ships, shots, sid):
        return all(p in shots for p, s in ships.items() if s == sid)

    def shoot(self, ships, shots, p, who):
        hit = p in ships
        shots[p] = hit
        x0 = RX if who == "me" else LX
        sx, sy = x0 + p[0] * CS + CS / 2, TY + p[1] * CS + CS / 2
        if hit:
            self.burst(sx, sy, (255, 140, 40), 20, 5)
            self.sfx.play("boom")
            self.shake = 6
            if self.sunk(ships, shots, ships[p]):
                self.msg = ("Βύθισες πλοίο!" if who == "me" else "Βύθισαν πλοίο σου!")
                self.sfx.play("level")
                return "sunk"
            self.msg = "ΧΤΥΠΗΣΕΣ!" if who == "me" else "Σε χτύπησαν!"
            return "hit"
        self.burst(sx, sy, (120, 180, 255), 8, 3)
        self.sfx.play("click")
        self.msg = "Νερό." if who == "me" else "Ο υπολογιστής έπεσε στο νερό."
        return "miss"

    def ai_move(self):
        # κυνήγι: αν έχει χτύπημα που δεν βυθίστηκε, ψάχνει γύρω του
        open_hits = [p for p, h in self.enemy_shots.items() if h and not self.sunk(self.mine_ships, self.enemy_shots, self.mine_ships[p])]
        cands = []
        for (x, y) in open_hits:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (x + dx, y + dy)
                if 0 <= q[0] < N and 0 <= q[1] < N and q not in self.enemy_shots:
                    line = (x - dx, y - dy) in open_hits
                    cands.append((2 if line else 1, q))
        if cands:
            best = max(c[0] for c in cands)
            return random.choice([q for s, q in cands if s == best])
        free = [(x, y) for x in range(N) for y in range(N) if (x, y) not in self.enemy_shots and (x + y) % 2 == 0]
        if not free:
            free = [(x, y) for x in range(N) for y in range(N) if (x, y) not in self.enemy_shots]
        return random.choice(free)

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_r):
                self.mine_ships = place_ships()
                self.sfx.play("click")
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.new()
                self.state = "menu"
            return
        if self.wait:
            self.wait -= 1
            return
        if self.turn == "me":
            self.cx = (self.cx + self.pressed(K.K_RIGHT, K.K_d) - self.pressed(K.K_LEFT, K.K_a)) % N
            self.cy = (self.cy + self.pressed(K.K_DOWN, K.K_s) - self.pressed(K.K_UP, K.K_w)) % N
            p = (self.cx, self.cy)
            if self.pressed(K.K_SPACE, K.K_RETURN) and p not in self.my_shots:
                r = self.shoot(self.enemy_ships, self.my_shots, p, "me")
                if all(q in self.my_shots for q in self.enemy_ships):
                    self.end(True)
                    return
                self.wait = 40
                if r == "miss":
                    self.turn = "ai"
        else:
            p = self.ai_move()
            r = self.shoot(self.mine_ships, self.enemy_shots, p, "ai")
            if all(q in self.enemy_shots for q in self.mine_ships):
                self.end(False)
                return
            self.wait = 50
            if r == "miss":
                self.turn = "me"

    def end(self, won):
        self.state = "over"
        self.won = won
        self.sfx.play("level" if won else "lose")
        k = "wins" if won else "losses"
        self.mine[k] = self.mine.get(k, 0) + 1
        self.save()

    def grid(self, x0, ships, shots, show, cursor=None):
        c = self.canvas
        for y in range(N):
            for x in range(N):
                r = (x0 + x * CS, TY + y * CS, CS - 2, CS - 2)
                wave = math.sin(self.frame / 20 + x * 0.7 + y * 0.5) * 10
                pygame.draw.rect(c, (30, 90 + wave, 170 + wave), r, border_radius=4)
                if show and (x, y) in ships:
                    pygame.draw.rect(c, (140, 145, 160), (r[0] + 3, r[1] + 3, r[2] - 6, r[3] - 6), border_radius=6)
                if (x, y) in shots:
                    if shots[(x, y)]:
                        sunk = self.sunk(ships, shots, ships[(x, y)])
                        pygame.draw.rect(c, (60, 40, 40) if sunk else (200, 60, 40), (r[0] + 3, r[1] + 3, r[2] - 6, r[3] - 6), border_radius=6)
                        if not sunk and self.frame % 10 < 5:
                            pygame.draw.circle(c, (255, 200, 60), (r[0] + CS / 2, r[1] + CS / 2 - 4), 5)
                        pygame.draw.line(c, (255, 230, 200), (r[0] + 8, r[1] + 8), (r[0] + CS - 10, r[1] + CS - 10), 3)
                        pygame.draw.line(c, (255, 230, 200), (r[0] + CS - 10, r[1] + 8), (r[0] + 8, r[1] + CS - 10), 3)
                    else:
                        pygame.draw.circle(c, (220, 240, 255), (r[0] + CS / 2 - 1, r[1] + CS / 2 - 1), 5)
        for i in range(N):
            self.text("ΑΒΓΔΕΖΗΘΙΚ"[i], x0 + i * CS + CS / 2, TY - 16, 16, (180, 200, 230), "center")
            self.text(str(i + 1), x0 - 16, TY + i * CS + CS / 2, 16, (180, 200, 230), "center")
        if cursor:
            pygame.draw.rect(c, (255, 230, 80), (x0 + cursor[0] * CS - 2, TY + cursor[1] * CS - 2, CS + 2, CS + 2), 3, border_radius=5)

    def draw(self):
        c = self.canvas
        c.fill((10, 25, 50))
        self.text("ΤΑ ΠΛΟΙΑ ΣΟΥ", LX + N * CS / 2, 60, 24, (120, 220, 255), "center")
        self.text("ΘΑΛΑΣΣΑ ΤΟΥ ΕΧΘΡΟΥ", RX + N * CS / 2, 60, 24, (255, 140, 120), "center")
        self.grid(LX, self.mine_ships, self.enemy_shots, True)
        self.grid(RX, self.enemy_ships, self.my_shots, self.state == "over",
                  (self.cx, self.cy) if self.turn == "me" and self.state == "play" else None)
        left_e = sum(1 for sid in range(len(SHIPS)) if not self.sunk(self.enemy_ships, self.my_shots, sid))
        left_m = sum(1 for sid in range(len(SHIPS)) if not self.sunk(self.mine_ships, self.enemy_shots, sid))
        self.text(f"Πλοία: {left_m}", LX, H - 40, 20, (120, 220, 255))
        self.text(f"Πλοία: {left_e}", RX + N * CS, H - 40, 20, (255, 140, 120), "right")
        self.text(self.msg, W // 2, 20, 26, (255, 255, 255), "center")
        if self.state == "play":
            self.text("Σειρά σου" if self.turn == "me" else "Σημαδεύει ο υπολογιστής…", W // 2, H - 40, 20, (255, 230, 90), "center")
        self.draw_fx()
        if self.state == "menu":
            self.menu_overlay("ΝΑΥΜΑΧΙΑ", ["Βρες τα 5 κρυμμένα πλοία του εχθρού", "Βελάκια στόχευση · SPACE βολή",
                                          "Αν χτυπήσεις, ξαναπαίζεις!", "R = ανακάτεψε τα δικά σου πλοία",
                                          f"Νίκες {self.mine.get('wins', 0)} · Ήττες {self.mine.get('losses', 0)} · SPACE αρχή"], (120, 220, 255))
        elif self.state == "over":
            self.text("ΝΙΚΗΣΕΣ! ΒΥΘΙΣΕΣ ΟΛΟ ΤΟΝ ΣΤΟΛΟ!" if self.won else "Ο ΣΤΟΛΟΣ ΣΟΥ ΒΥΘΙΣΤΗΚΕ!", W // 2, H - 80, 32,
                      (255, 230, 90) if self.won else (255, 100, 100), "center")
            self.text("SPACE για νέα μάχη", W // 2, H - 40, 20, (255, 255, 255), "center")


if __name__ == "__main__":
    Battleship().run()
