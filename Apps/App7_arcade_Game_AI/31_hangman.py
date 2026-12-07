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

"""ΚΡΕΜΑΛΑ — μάντεψε τη λέξη γράμμα-γράμμα πριν ολοκληρωθεί η κρεμάλα!
Γράψε γράμματα με το πληκτρολόγιο (ελληνικό) · 6 λάθη επιτρέπονται
Κάθε λέξη έχει και μια κατηγορία για βοήθεια.
"""

K = pygame
WORDS = {
    "Ζώα": "ΣΚΥΛΟΣ ΓΑΤΑ ΛΙΟΝΤΑΡΙ ΕΛΕΦΑΝΤΑΣ ΚΑΜΗΛΟΠΑΡΔΑΛΗ ΠΙΓΚΟΥΙΝΟΣ ΧΕΛΩΝΑ ΔΕΛΦΙΝΙ ΚΑΓΚΟΥΡΟ ΚΡΟΚΟΔΕΙΛΟΣ ΠΕΤΑΛΟΥΔΑ ΑΛΕΠΟΥ",
    "Φαγητά": "ΜΟΥΣΑΚΑΣ ΣΟΥΒΛΑΚΙ ΠΙΤΣΑ ΜΑΚΑΡΟΝΙΑ ΣΠΑΝΑΚΟΠΙΤΑ ΓΙΑΟΥΡΤΙ ΚΟΥΛΟΥΡΙ ΠΑΓΩΤΟ ΣΟΚΟΛΑΤΑ ΓΕΜΙΣΤΑ ΚΕΦΤΕΔΕΣ ΤΖΑΤΖΙΚΙ",
    "Πόλεις": "ΑΘΗΝΑ ΘΕΣΣΑΛΟΝΙΚΗ ΠΑΤΡΑ ΗΡΑΚΛΕΙΟ ΛΑΡΙΣΑ ΒΟΛΟΣ ΙΩΑΝΝΙΝΑ ΚΑΒΑΛΑ ΡΟΔΟΣ ΧΑΝΙΑ ΠΑΡΙΣΙ ΛΟΝΔΙΝΟ",
    "Αθλήματα": "ΠΟΔΟΣΦΑΙΡΟ ΜΠΑΣΚΕΤ ΒΟΛΕΪ ΤΕΝΙΣ ΚΟΛΥΜΒΗΣΗ ΣΤΙΒΟΣ ΠΟΔΗΛΑΣΙΑ ΠΙΝΓΚΠΟΝΓΚ ΠΥΓΜΑΧΙΑ ΣΚΙ ΓΚΟΛΦ ΠΟΛΟ",
    "Υπολογιστές": "ΠΛΗΚΤΡΟΛΟΓΙΟ ΟΘΟΝΗ ΠΟΝΤΙΚΙ ΕΚΤΥΠΩΤΗΣ ΠΑΙΧΝΙΔΙ ΠΡΟΓΡΑΜΜΑ ΚΩΔΙΚΑΣ ΙΝΤΕΡΝΕΤ ΑΡΧΕΙΟ ΦΑΚΕΛΟΣ ΡΟΜΠΟΤ ΠΥΘΩΝ",
    "Σχολείο": "ΤΕΤΡΑΔΙΟ ΜΟΛΥΒΙ ΓΟΜΑ ΒΙΒΛΙΟ ΔΑΣΚΑΛΟΣ ΔΙΑΛΕΙΜΜΑ ΜΑΘΗΜΑΤΙΚΑ ΙΣΤΟΡΙΑ ΓΕΩΓΡΑΦΙΑ ΤΣΑΝΤΑ ΘΡΑΝΙΟ ΠΙΝΑΚΑΣ",
}
ALPHABET = "ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
LATIN = {"A": "Α", "B": "Β", "G": "Γ", "D": "Δ", "E": "Ε", "Z": "Ζ", "H": "Η", "U": "Θ", "I": "Ι", "K": "Κ", "L": "Λ",
         "M": "Μ", "N": "Ν", "J": "Ξ", "O": "Ο", "P": "Π", "R": "Ρ", "S": "Σ", "T": "Τ", "Y": "Υ", "F": "Φ", "X": "Χ",
         "C": "Ψ", "V": "Ω"}


def norm(ch):
    ch = ch.upper()
    ch = LATIN.get(ch, ch)
    return {"Ά": "Α", "Έ": "Ε", "Ή": "Η", "Ί": "Ι", "Ϊ": "Ι", "Ό": "Ο", "Ύ": "Υ", "Ϋ": "Υ", "Ώ": "Ω", "Σ": "Σ", "ς": "Σ", "Σ": "Σ"}.get(ch, ch)


class Hangman(App):
    title = "Κρεμάλα"
    key = "hangman"
    letters = True
    test_keys = [K.K_a]

    def setup(self):
        self.streak = 0
        self.new()

    def new(self):
        self.cat = random.choice(list(WORDS))
        self.word = random.choice(WORDS[self.cat].split())
        self.guessed = set()
        self.wrong = 0
        self.result = None
        self.shake_word = 0

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_RETURN, K.K_SPACE):
                self.state = "play"
            return
        if self.result:
            if self.pressed(K.K_RETURN, K.K_SPACE):
                self.new()
            return
        self.shake_word = max(0, self.shake_word - 1)
        letters = list(self.typed)
        if TEST and self.frame % 15 == 0:
            letters.append(random.choice(ALPHABET))
        for ch in letters:
            ch = norm(ch)
            if ch not in ALPHABET or ch in self.guessed:
                continue
            self.guessed.add(ch)
            if ch in self.word.replace("Ϊ", "Ι"):
                self.sfx.play("coin")
                n = self.word.count(ch)
                self.float_text(W // 2, 300, f"+{n}", (120, 255, 160))
            else:
                self.wrong += 1
                self.sfx.play("hit")
                self.shake_word = 15
            plain = self.word.replace("Ϊ", "Ι")
            if all(c in self.guessed for c in plain):
                self.result = "win"
                self.streak += 1
                self.record(self.streak, "streak")
                self.sfx.play("level")
                self.burst(W // 2, 380, (255, 230, 90), 40, 7)
            elif self.wrong >= 6:
                self.result = "lose"
                self.streak = 0
                self.sfx.play("lose")
            break

    def draw(self):
        c = self.canvas
        c.fill((240, 232, 210))
        for y in range(0, H, 30):
            pygame.draw.line(c, (200, 210, 230), (0, y), (W, y), 1)
        pygame.draw.line(c, (230, 120, 120), (80, 0), (80, H), 2)
        ink = (40, 40, 70)
        bx, by = 180, 330
        pygame.draw.line(c, ink, (bx - 70, by), (bx + 70, by), 6)
        pygame.draw.line(c, ink, (bx - 40, by), (bx - 40, 60), 6)
        pygame.draw.line(c, ink, (bx - 40, 60), (bx + 60, 60), 6)
        pygame.draw.line(c, ink, (bx + 60, 60), (bx + 60, 95), 3)
        hx, hy = bx + 60, 120
        sway = math.sin(self.frame / 30) * 3 if self.result == "lose" else 0
        parts = [lambda: pygame.draw.circle(c, ink, (hx + sway, hy), 24, 4),
                 lambda: pygame.draw.line(c, ink, (hx + sway, hy + 24), (hx + sway, hy + 110), 4),
                 lambda: pygame.draw.line(c, ink, (hx + sway, hy + 45), (hx - 34 + sway, hy + 85), 4),
                 lambda: pygame.draw.line(c, ink, (hx + sway, hy + 45), (hx + 34 + sway, hy + 85), 4),
                 lambda: pygame.draw.line(c, ink, (hx + sway, hy + 110), (hx - 28 + sway, hy + 170), 4),
                 lambda: pygame.draw.line(c, ink, (hx + sway, hy + 110), (hx + 28 + sway, hy + 170), 4)]
        for i in range(min(6, self.wrong)):
            parts[i]()
        if self.result == "win":
            pygame.draw.circle(c, ink, (hx, hy + 100), 24, 4)
            pygame.draw.arc(c, ink, (hx - 12, hy + 96, 24, 16), math.pi, math.tau, 3)
        self.text(f"Κατηγορία: {self.cat}", 620, 70, 28, (120, 60, 160), "center", False)
        show = self.result == "lose"
        n = len(self.word)
        sp = min(54, 520 // n)
        x0 = 620 - n * sp / 2 + (math.sin(self.frame) * 6 if self.shake_word else 0)
        for i, ch in enumerate(self.word):
            base = "Ι" if ch == "Ϊ" else ch
            x = x0 + i * sp + sp / 2
            pygame.draw.line(c, ink, (x - sp * 0.35, 240), (x + sp * 0.35, 240), 3)
            if base in self.guessed:
                self.text(ch, x, 215, 40, ink, "center", False)
            elif show:
                self.text(ch, x, 215, 40, (200, 60, 60), "center", False)
        for i, ch in enumerate(ALPHABET):
            x = 400 + (i % 12) * 44
            y = 320 + (i // 12) * 52
            used = ch in self.guessed
            good = used and ch in self.word.replace("Ϊ", "Ι")
            col = (120, 190, 120) if good else (210, 120, 120) if used else (255, 255, 255)
            pygame.draw.rect(c, col, (x - 18, y - 20, 36, 40), border_radius=6)
            pygame.draw.rect(c, ink, (x - 18, y - 20, 36, 40), 2, border_radius=6)
            self.text(ch, x, y, 22, ink, "center", False)
        self.text(f"Λάθη: {self.wrong}/6", 110, 380, 24, (180, 50, 50), shadow=False)
        self.text(f"Σερί νικών: {self.streak}  (ρεκόρ {self.best('streak')})", 110, 420, 20, ink, shadow=False)
        self.draw_fx()
        if self.result == "win":
            self.text("ΜΠΡΑΒΟ! ΤΗ ΒΡΗΚΕΣ!", 620, 150, 36, (40, 150, 60), "center", False)
            self.text("ENTER για επόμενη λέξη", 620, H - 40, 22, ink, "center", False)
        elif self.result == "lose":
            self.text("ΚΡΕΜΑΣΤΗΚΕΣ!", 620, 150, 36, (200, 50, 50), "center", False)
            self.text("ENTER για νέα λέξη", 620, H - 40, 22, ink, "center", False)
        if self.state == "menu":
            self.menu_overlay("ΚΡΕΜΑΛΑ", ["Μάντεψε τη λέξη γράφοντας γράμματα", "Βάλε το πληκτρολόγιο στα ελληνικά (Alt+Shift)",
                                         "6 λάθη και χάνεις!", f"Ρεκόρ σερί: {self.best('streak')}", "ENTER για αρχή"], (255, 220, 120))


if __name__ == "__main__":
    Hangman().run()
