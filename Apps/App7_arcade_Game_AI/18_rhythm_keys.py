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

"""ΡΥΘΜΟΣ — πάτα τα πλήκτρα την ώρα που οι νότες φτάνουν στη γραμμή!
Πλήκτρα D F J K για τις 4 λωρίδες · 3 τραγούδια με αυξανόμενη δυσκολία
"""

K = pygame
LANE_KEYS = [K.K_d, K.K_f, K.K_j, K.K_k]
LANE_NAMES = "DFJK"
LANE_COLS = [(255, 80, 110), (255, 200, 60), (80, 220, 120), (80, 160, 255)]
HIT_Y = H - 90
NOTES_FREQ = [262, 294, 330, 349, 392, 440, 494, 523]
SONGS = [("Πρώτα Βήματα", 100, 0.45, 70), ("Γρήγορος Ρυθμός", 130, 0.6, 100), ("Θύελλα", 160, 0.75, 130)]


class Rhythm(App):
    title = "Ρυθμός"
    key = "rhythm"
    test_keys = LANE_KEYS

    def setup(self):
        for i, f in enumerate(NOTES_FREQ):
            self.sfx.make(f"n{i}", f, 0.25, "tri", 0.3)
        self.sfx.make("beat", 70, 0.1, "sine", 0.4)
        self.new_best = False
        self.start(0)   # αρχικοποιεί time, flashes, notes κ.λπ. ώστε το draw() να δουλεύει και στο μενού

    def start(self, i):
        self.song = i
        name, bpm, density, count = SONGS[i]
        self.speed = 4 + i * 1.5
        beat = 3600 / bpm
        rnd = random.Random(i * 99)
        self.notes = []
        t = 120
        for _ in range(count):
            if rnd.random() < density:
                lanes = [rnd.randrange(4)]
                if rnd.random() < 0.15 + i * 0.1:
                    lanes.append((lanes[0] + rnd.randint(1, 3)) % 4)
                for ln in lanes:
                    self.notes.append(dict(lane=ln, t=t, hit=False, miss=False, pitch=rnd.randrange(8)))
            t += beat / (2 if rnd.random() < 0.3 + i * 0.15 else 1)
        self.end_t = t + 120
        self.time = 0
        self.beat = beat
        self.score = 0
        self.combo = 0
        self.max_combo = 0
        self.health = 100
        self.flashes = [0] * 4
        self.judge = ("", 0, (255, 255, 255))
        self.stats = {"ΤΕΛΕΙΟ": 0, "ΚΑΛΟ": 0, "ΧΑΘΗΚΕ": 0}

    def update(self):
        if self.state == "menu":
            for k in (1, 2, 3):
                if self.pressed(getattr(K, f"K_{k}")):
                    self.start(k - 1)
                    self.state = "play"
            return
        if self.state in ("over", "won"):
            if self.pressed(K.K_SPACE, K.K_RETURN):
                self.state = "menu"
            return
        self.time += 1
        if int(self.time % self.beat) == 0:
            self.sfx.play("beat")
        for i, key in enumerate(LANE_KEYS):
            self.flashes[i] = max(0, self.flashes[i] - 1)
            if self.pressed(key):
                self.flashes[i] = 8
                best = None
                for n in self.notes:
                    if n["lane"] == i and not n["hit"] and not n["miss"]:
                        dt = abs(n["t"] - self.time)
                        if dt < 14 and (best is None or dt < abs(best["t"] - self.time)):
                            best = n
                if best:
                    best["hit"] = True
                    dt = abs(best["t"] - self.time)
                    perfect = dt < 6
                    self.combo += 1
                    self.max_combo = max(self.max_combo, self.combo)
                    self.score += (100 if perfect else 50) * (1 + self.combo // 10)
                    self.health = min(100, self.health + 2)
                    word = "ΤΕΛΕΙΟ" if perfect else "ΚΑΛΟ"
                    self.stats[word] += 1
                    self.judge = (word, 30, (255, 230, 90) if perfect else (150, 220, 255))
                    self.sfx.play(f"n{best['pitch']}")
                    x = self.lane_x(i)
                    self.burst(x, HIT_Y, LANE_COLS[i], 14 if perfect else 7, 5)
                else:
                    self.combo = 0
                    self.health -= 3
        for n in self.notes:
            if not n["hit"] and not n["miss"] and self.time - n["t"] > 14:
                n["miss"] = True
                self.combo = 0
                self.health -= 8
                self.stats["ΧΑΘΗΚΕ"] += 1
                self.judge = ("ΧΑΘΗΚΕ", 30, (255, 90, 90))
        self.judge = (self.judge[0], self.judge[1] - 1, self.judge[2])
        if self.health <= 0:
            self.state = "over"
            self.sfx.play("lose")
        elif self.time > self.end_t:
            self.state = "won"
            self.sfx.play("level")
            self.new_best = self.record(self.score, f"song{self.song}")

    def lane_x(self, i):
        return W // 2 - 180 + i * 120

    def draw(self):
        c = self.canvas
        pulse = 1 - (self.time % self.beat) / self.beat if self.state == "play" else 0
        bg = mix((20, 10, 40), (60, 20, 80), pulse * 0.5)
        c.fill(bg)
        for i in range(12):
            a = i / 12 * math.tau + self.frame * 0.005
            pygame.draw.line(c, mix(bg, (120, 60, 160), 0.4), (W / 2, H / 2), (W / 2 + math.cos(a) * 800, H / 2 + math.sin(a) * 800), 2)
        for i in range(4):
            x = self.lane_x(i)
            pygame.draw.rect(c, mix((15, 10, 30), LANE_COLS[i], 0.12 + self.flashes[i] * 0.05), (x - 55, 0, 110, H))
            pygame.draw.circle(c, LANE_COLS[i], (x, HIT_Y), 38, 5)
            if self.flashes[i]:
                pygame.draw.circle(c, mix(LANE_COLS[i], (255, 255, 255), 0.5), (x, HIT_Y), 34)
            self.text(LANE_NAMES[i], x, HIT_Y + 60, 24, LANE_COLS[i], "center")
        if self.state in ("play", "pause"):
            for n in self.notes:
                if n["hit"]:
                    continue
                y = HIT_Y - (n["t"] - self.time) * self.speed
                if -40 < y < H + 40:
                    col = (90, 90, 90) if n["miss"] else LANE_COLS[n["lane"]]
                    x = self.lane_x(n["lane"])
                    pygame.draw.circle(c, col, (x, y), 30)
                    pygame.draw.circle(c, (255, 255, 255), (x, y), 30, 3)
                    pygame.draw.circle(c, mix(col, (255, 255, 255), 0.6), (x - 8, y - 8), 8)
            if self.judge[1] > 0:
                self.text(self.judge[0], W // 2, H // 2 - 60, 44, self.judge[2], "center")
            if self.combo > 4:
                self.text(f"Σερί {self.combo}", W // 2, H // 2, 30, (255, 255, 255), "center")
            self.text(f"{self.score}", 20, 14, 34)
            self.text(SONGS[self.song][0], 20, 56, 20, (200, 190, 230))
            pygame.draw.rect(c, (40, 20, 40), (W - 220, 22, 200, 16), border_radius=8)
            pygame.draw.rect(c, mix((255, 60, 60), (80, 255, 120), self.health / 100), (W - 220, 22, 2 * max(0, self.health), 16), border_radius=8)
            prog = clamp(self.time / self.end_t, 0, 1)
            pygame.draw.rect(c, (255, 255, 255), (0, H - 4, W * prog, 4))
        self.draw_fx()
        if self.state == "menu":
            self.menu_overlay("ΡΥΘΜΟΣ", ["Πάτα D F J K όταν οι νότες φτάνουν στους κύκλους",
                                        "Βάλε τα δάχτυλα: αριστερό χέρι D F · δεξί J K",
                                        "1 = Πρώτα Βήματα   2 = Γρήγορος Ρυθμός   3 = Θύελλα",
                                        "Ρεκόρ: " + " · ".join(str(self.best(f"song{i}")) for i in range(3))], (255, 120, 200))
        elif self.state == "over":
            self.menu_overlay("ΣΕ ΠΗΡΕ Η ΜΟΥΣΙΚΗ!", ["Έχασες πολλές νότες", f"Πόντοι: {self.score}", "SPACE μενού"], (255, 100, 100))
        elif self.state == "won":
            s = self.stats
            self.menu_overlay("ΤΟ ΤΡΑΓΟΥΔΙ ΤΕΛΕΙΩΣΕ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                                       f"Τέλεια {s['ΤΕΛΕΙΟ']} · Καλά {s['ΚΑΛΟ']} · Χαμένα {s['ΧΑΘΗΚΕ']}",
                                                       f"Μεγαλύτερο σερί: {self.max_combo}", "SPACE μενού"])


if __name__ == "__main__":
    Rhythm().run()
