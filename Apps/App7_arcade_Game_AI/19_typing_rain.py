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

"""ΓΡΗΓΟΡΑ ΔΑΧΤΥΛΑ — λέξεις πέφτουν από τον ουρανό· γράψε τες πριν φτάσουν κάτω!
Γράψε τη λέξη με το πληκτρολόγιο (ελληνικά ή αγγλικά) · Backspace σβήσιμο
Στο μενού: 1 = ελληνικές λέξεις, 2 = αγγλικές λέξεις
"""

K = pygame
GREEK = ("σπίτι γάτα σκύλος ήλιος θάλασσα βουνό δέντρο νερό φωτιά αέρας πόλη δρόμος σχολείο φίλος μπάλα παιχνίδι "
         "ψωμί τυρί μήλο ποτάμι αστέρι σύννεφο βροχή χιόνι καράβι τρένο αεροπλάνο ποδήλατο κάστρο δράκος ιππότης "
         "ζόμπι νίντζα ρομπότ πλανήτης φεγγάρι πουλί ψάρι λιοντάρι τίγρης ελέφαντας καμηλοπάρδαλη πιγκουίνος "
         "υπολογιστής πληκτρολόγιο οθόνη ποντίκι κινητό μουσική κιθάρα τύμπανο ποδόσφαιρο μπάσκετ").split()
ENGLISH = ("cat dog sun sea tree fire water house road school friend ball game bread apple river star cloud rain snow "
           "ship train plane bike castle dragon knight zombie ninja robot planet moon bird fish lion tiger elephant "
           "penguin computer keyboard screen mouse phone music guitar drum football python code level boss coin").split()


def strip(s):
    table = str.maketrans("άέήίόύώϊϋΐΰ", "αεηιουωιυιυ")
    return s.lower().translate(table)


class Typing(App):
    title = "Γρήγορα Δάχτυλα"
    key = "typing"
    letters = True
    test_keys = [K.K_a]

    def setup(self):
        self.lang = 1
        self.reset()

    def reset(self):
        self.words = []
        self.buf = ""
        self.score = 0
        self.lives = 5
        self.t = 0
        self.typed_chars = 0
        self.spawn_t = 0

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_1, K.K_2):
                self.lang = 1 if self.pressed(K.K_1) else 2
                self.reset()
                self.state = "play"
            return
        if self.state == "over":
            if self.pressed(K.K_RETURN):
                self.state = "menu"
            return
        self.t += 1
        self.spawn_t -= 1
        if self.spawn_t <= 0:
            pool = GREEK if self.lang == 1 else ENGLISH
            w = random.choice(pool)
            self.words.append(dict(w=w, x=random.randint(60, W - 200), y=-10.0, vy=0.5 + self.t / 9000))
            self.spawn_t = max(40, 140 - self.t // 120)
        if self.pressed(K.K_BACKSPACE):
            self.buf = self.buf[:-1]
        if self.pressed(K.K_RETURN):
            self.buf = ""
        for ch in self.typed:
            if ch.isalpha():
                self.buf += ch
                self.typed_chars += 1
                self.sfx.play("click")
        # αυτόματος έλεγχος
        target = strip(self.buf)
        for wd in self.words:
            if strip(wd["w"]) == target and target:
                wd["done"] = True
                self.score += len(wd["w"]) * 10
                self.burst(wd["x"] + 40, wd["y"], (120, 255, 160), 16, 4)
                self.float_text(wd["x"] + 40, wd["y"] - 20, f"+{len(wd['w']) * 10}", (120, 255, 160))
                self.sfx.play("coin")
                self.buf = ""
                break
        if self.buf and not any(strip(w["w"]).startswith(target) for w in self.words):
            self.shake = 2
        for wd in self.words:
            wd["y"] += wd["vy"]
            if wd["y"] > H - 70:
                wd["done"] = True
                self.lives -= 1
                self.shake = 8
                self.sfx.play("hit")
        self.words = [w for w in self.words if not w.get("done")]
        if self.lives <= 0:
            self.state = "over"
            self.new_best = self.record(self.score, f"best{self.lang}")
            self.sfx.play("lose")

    def draw(self):
        c = self.canvas
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((15, 30, 60), (40, 20, 60), i / H), (0, i, W, 10))
        target = strip(self.buf)
        for wd in self.words:
            match = target and strip(wd["w"]).startswith(target)
            img_col = (255, 255, 255)
            danger = wd["y"] / (H - 70)
            box = mix((40, 70, 140), (180, 40, 50), danger)
            r = self.font(28).size(wd["w"])
            self.panel((wd["x"] - 10, wd["y"] - 4, r[0] + 20, r[1] + 8), box, 220)
            if match:
                n = len(self.buf)
                done_img = wd["w"][:n]
                self.text(done_img, wd["x"], wd["y"], 28, (120, 255, 160))
                off = self.font(28).size(done_img)[0]
                self.text(wd["w"][n:], wd["x"] + off, wd["y"], 28, img_col)
            else:
                self.text(wd["w"], wd["x"], wd["y"], 28, img_col)
        pygame.draw.rect(c, (180, 40, 50), (0, H - 66, W, 4))
        self.panel((W // 2 - 220, H - 56, 440, 46), (0, 0, 0), 200, (120, 200, 255))
        cursor = "|" if self.frame % 40 < 20 else " "
        self.text(self.buf + cursor, W // 2, H - 34, 30, (255, 255, 255), "center")
        self.draw_fx()
        mins = max(1, self.t) / 3600
        self.text(f"Πόντοι {self.score}", 16, 12, 26)
        self.text(f"{int(self.typed_chars / 5 / mins) if self.t > 300 else 0} λέξεις/λεπτό", 16, 44, 18, (180, 200, 230))
        self.text("♥" * self.lives, W - 16, 10, 28, (255, 80, 100), "right")
        if self.state == "menu":
            self.menu_overlay("ΓΡΗΓΟΡΑ ΔΑΧΤΥΛΑ", ["Γράψε τις λέξεις πριν φτάσουν στην κόκκινη γραμμή",
                                                 "Οι τόνοι δεν χρειάζονται · Backspace σβήνει",
                                                 "1 = Ελληνικά   2 = Αγγλικά (άλλαξε γλώσσα πληκτρολογίου!)",
                                                 f"Ρεκόρ: Ελληνικά {self.best('best1')} · Αγγλικά {self.best('best2')}"], (120, 220, 255))
        elif self.state == "over":
            self.menu_overlay("ΤΕΛΟΣ!", [f"Πόντοι: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "ENTER μενού"])


if __name__ == "__main__":
    Typing().run()
