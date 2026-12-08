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

"""ΕΛΙΚΟΠΤΕΡΟ ΔΙΑΣΩΣΗΣ — μάζεψε τους ανθρώπους από τις στέγες και φέρ' τους στο νοσοκομείο!
↑ ανύψωση · ←/→ κίνηση · Προσγειώσου απαλά δίπλα σε κάποιον για να ανέβει (χωράνε 4)
Ο σταυρός Η είναι το νοσοκομείο: εκεί αφήνεις τους επιβάτες και γεμίζεις καύσιμα.
"""

K = pygame
WORLD = 3200
GROUND = H - 40


class Heli(App):
    title = "Ελικόπτερο Διάσωσης"
    key = "heli"
    test_keys = [K.K_UP, K.K_LEFT, K.K_RIGHT]

    def setup(self):
        self.level = 1
        self.reset()

    def reset(self):
        rnd = random.Random(self.level * 13)
        self.blocks = []
        x = 400
        while x < WORLD - 150:
            w = rnd.randint(90, 160)
            h = rnd.randint(80, 300)
            self.blocks.append(pygame.Rect(x, GROUND - h, w, h))
            x += w + rnd.randint(60, 200)
        self.pad = pygame.Rect(120, GROUND - 14, 140, 14)
        self.people = []
        tops = rnd.sample(self.blocks, min(len(self.blocks), 4 + self.level * 2))
        for b in tops:
            self.people.append(dict(x=b.x + rnd.randint(35, b.w - 35), y=b.top, wave=rnd.random() * 6))
        self.x, self.y = 190.0, GROUND - 40.0
        self.vx = self.vy = 0.0
        self.tilt = 0.0
        self.fuel = 100.0
        self.load = 0
        self.saved = 0
        self.total = len(self.people)
        self.time = 0
        self.landed = True
        self.birds = [dict(x=rnd.randint(800, WORLD), y=rnd.randint(60, 250), d=rnd.choice((-1, 1))) for _ in range(self.level * 2)]

    def solid(self, rect):
        if rect.bottom >= GROUND:
            return GROUND
        for b in self.blocks:
            if rect.colliderect(b):
                return b
        return None

    def update(self):
        if self.state in ("menu", "over", "won"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.end_t > 40):
                if self.state != "won":
                    self.level = 1
                self.reset()
                self.state = "play"
            return
        self.time += 1
        up = self.held(K.K_UP, K.K_w, K.K_SPACE) and self.fuel > 0
        mv = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        self.tilt += (mv * 0.35 - self.tilt) * 0.1
        self.vy += 0.18
        if up:
            self.vy -= 0.42
            self.fuel -= 0.04
        if mv and not self.landed:
            self.fuel -= 0.015
        self.vx += self.tilt * 0.35 if not self.landed else 0
        self.vx *= 0.97
        self.vy = clamp(self.vy, -5, 7)
        self.vx = clamp(self.vx, -6, 6)
        nx, ny = self.x + self.vx, self.y + self.vy
        body = pygame.Rect(nx - 30, ny - 16, 60, 30)
        hit = self.solid(body)
        if hit is not None:
            top = GROUND if hit == GROUND else hit.top
            from_above = self.y + 14 <= top + 4 and self.vy >= 0
            if from_above:
                if self.vy > 3.2 or abs(self.tilt) > 0.25:
                    self.crash("Πολύ σκληρή προσγείωση!")
                    return
                self.y = top - 14
                self.vy = 0
                self.vx *= 0.5
                if not self.landed:
                    self.sfx.play("click")
                self.landed = True
                self.x = nx
            else:
                self.crash("Έπεσες σε κτίριο!")
                return
        else:
            self.x, self.y = nx, ny
            self.landed = False
        self.x = clamp(self.x, 40, WORLD - 40)
        if self.y < 20:
            self.y, self.vy = 20, 0
        if self.landed:
            for p in self.people:
                if not p.get("in") and abs(p["x"] - self.x) < 70 and abs(p["y"] - (self.y + 14)) < 8 and self.load < 4:
                    p["in"] = True
                    self.load += 1
                    self.sfx.play("coin")
                    self.float_text(self.x, self.y - 40, "ΑΝΕΒΗΚΕ!", (120, 255, 160))
            if self.pad.inflate(20, 10).collidepoint(self.x, self.y + 16):
                if self.load:
                    self.saved += self.load
                    self.float_text(self.x, self.y - 50, f"+{self.load} ΣΩΘΗΚΑΝ!", (255, 230, 90), 30)
                    self.load = 0
                    self.sfx.play("level")
                if self.fuel < 100:
                    self.fuel = min(100, self.fuel + 0.6)
        for b in self.birds:
            b["x"] += b["d"] * 2
            if b["x"] < 300 or b["x"] > WORLD - 50:
                b["d"] *= -1
            if abs(b["x"] - self.x) < 34 and abs(b["y"] - self.y) < 22:
                self.crash("Χτύπησες πουλί!")
                return
        if self.saved >= self.total:
            self.state = "won"
            self.end_t = self.frame
            self.sfx.play("level")
            self.record(self.level, "best_level")
            self.level += 1
        if self.fuel <= 0 and self.landed and not self.pad.inflate(20, 10).collidepoint(self.x, self.y + 16):
            self.crash("Τελείωσαν τα καύσιμα!")

    def crash(self, why):
        self.why = why
        self.state = "over"
        self.end_t = self.frame
        self.shake = 14
        self.sfx.play("boom")
        self.burst(self.x, self.y, (255, 150, 50), 40, 7)

    def draw(self):
        c = self.canvas
        camx = clamp(self.x - W / 2, 0, WORLD - W)
        for i in range(0, H, 10):
            pygame.draw.rect(c, mix((110, 170, 240), (240, 220, 200), i / H), (0, i, W, 10))
        for k in range(10):
            x = (k * 400 - camx * 0.3) % 4000 - 300
            pygame.draw.rect(c, (150, 170, 200), (x, GROUND - 180 - (k % 3) * 60, 120, 400))
        for b in self.blocks:
            r = b.move(-camx, 0)
            if r.right < 0 or r.left > W:
                continue
            pygame.draw.rect(c, (90, 95, 115), r)
            pygame.draw.rect(c, (60, 65, 80), r, 3)
            for wy in range(r.top + 14, r.bottom - 10, 26):
                for wx in range(r.left + 12, r.right - 16, 26):
                    pygame.draw.rect(c, (255, 230, 140) if (wx + wy) % 3 else (60, 80, 110), (wx, wy, 12, 14))
        pygame.draw.rect(c, (70, 70, 75), (0, GROUND, W, H - GROUND))
        pr = self.pad.move(-camx, 0)
        pygame.draw.rect(c, (240, 240, 240), (pr.x - 20, GROUND - 120, pr.w + 40, 120))
        pygame.draw.rect(c, (220, 50, 50), (pr.centerx - 8, GROUND - 100, 16, 50))
        pygame.draw.rect(c, (220, 50, 50), (pr.centerx - 25, GROUND - 83, 50, 16))
        pygame.draw.rect(c, (255, 220, 60), pr)
        self.text("H", pr.centerx, pr.centery, 14, (0, 0, 0), "center", False)
        for p in self.people:
            if p.get("in"):
                continue
            x, y = p["x"] - camx, p["y"]
            pygame.draw.circle(c, (255, 210, 170), (x, y - 26), 6)
            pygame.draw.line(c, (60, 100, 220), (x, y - 20), (x, y - 8), 4)
            pygame.draw.line(c, (40, 40, 60), (x, y - 8), (x - 4, y), 3)
            pygame.draw.line(c, (40, 40, 60), (x, y - 8), (x + 4, y), 3)
            arm = math.sin(self.frame / 5 + p["wave"]) * 8
            pygame.draw.line(c, (255, 210, 170), (x, y - 18), (x + 8, y - 30 + arm), 3)
            if self.frame % 40 < 20:
                self.text("ΒΟΗΘΕΙΑ!", x, y - 44, 13, (255, 80, 80), "center")
        for b in self.birds:
            flap = math.sin(self.frame / 4) * 6
            bx = b["x"] - camx
            pygame.draw.lines(c, (30, 30, 30), False, [(bx - 12, b["y"] + flap), (bx, b["y"]), (bx + 12, b["y"] + flap)], 3)
        if self.state != "over":
            self.draw_heli(self.x - camx, self.y)
        self.draw_fx(camx, 0)
        self.text(f"Σώθηκαν {self.saved}/{self.total}", 16, 10, 26)
        self.text(f"Επιβάτες {self.load}/4", 16, 42, 20, (255, 255, 255))
        self.text(f"Αποστολή {self.level}", W // 2, 14, 22, (255, 255, 255), "center")
        self.text("ΚΑΥΣΙΜΑ", W - 220, 10, 18)
        pygame.draw.rect(c, (40, 20, 20), (W - 220, 34, 200, 14), border_radius=7)
        pygame.draw.rect(c, mix((255, 60, 40), (80, 220, 80), self.fuel / 100), (W - 220, 34, 2 * max(0, self.fuel), 14), border_radius=7)
        # δείκτες κατεύθυνσης για όσους περιμένουν εκτός οθόνης
        for p in self.people:
            if p.get("in"):
                continue
            sx = p["x"] - camx
            if sx < 0:
                pygame.draw.polygon(c, (255, 80, 80), [(8, p["y"] - 20), (22, p["y"] - 28), (22, p["y"] - 12)])
            elif sx > W:
                pygame.draw.polygon(c, (255, 80, 80), [(W - 8, p["y"] - 20), (W - 22, p["y"] - 28), (W - 22, p["y"] - 12)])
        if self.state == "menu":
            self.menu_overlay("ΕΛΙΚΟΠΤΕΡΟ ΔΙΑΣΩΣΗΣ", ["↑ (ή SPACE) ανύψωση · ←/→ κίνηση", "Προσγειώσου ΑΠΑΛΑ δίπλα σε όσους φωνάζουν ΒΟΗΘΕΙΑ",
                                                     "Φέρ' τους στο νοσοκομείο (κίτρινη πλατφόρμα Η)", "Εκεί γεμίζεις και καύσιμα",
                                                     f"Καλύτερη αποστολή: {self.best('best_level')}"], (255, 220, 90))
        elif self.state == "over":
            self.menu_overlay(self.why, [f"Έσωσες {self.saved} ανθρώπους", "SPACE ξανά από την αρχή"], (255, 120, 100))
        elif self.state == "won":
            self.menu_overlay("ΑΠΟΣΤΟΛΗ ΕΠΙΤΥΧΗΣ!", [f"Όλοι σώθηκαν σε {self.time // 60} δευτερόλεπτα", "SPACE επόμενη αποστολή (πιο δύσκολη)"])

    def draw_heli(self, x, y):
        c = self.canvas
        s = pygame.Surface((110, 60), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (230, 60, 50), (30, 18, 56, 30))
        pygame.draw.ellipse(s, (150, 210, 255), (60, 22, 22, 16))
        pygame.draw.rect(s, (230, 60, 50), (2, 26, 40, 8), border_radius=4)
        pygame.draw.rect(s, (40, 40, 40), (0, 18, 6, 18))
        pygame.draw.line(s, (50, 50, 50), (40, 52), (80, 52), 3)
        pygame.draw.line(s, (50, 50, 50), (48, 46), (48, 52), 2)
        pygame.draw.line(s, (50, 50, 50), (72, 46), (72, 52), 2)
        pygame.draw.rect(s, (255, 255, 255), (44, 26, 10, 10))
        pygame.draw.rect(s, (230, 60, 50), (47, 27, 4, 8))
        pygame.draw.rect(s, (230, 60, 50), (45, 29, 8, 4))
        blade = abs(math.sin(self.frame * 0.6)) * 50 + 6
        pygame.draw.line(s, (40, 40, 40), (58, 18), (58, 12), 3)
        pygame.draw.line(s, (60, 60, 60), (58 - blade, 10), (58 + blade, 10), 3)
        rot = pygame.transform.rotate(s, -math.degrees(self.tilt) * 0.8)
        c.blit(rot, rot.get_rect(center=(x, y - 2)))


if __name__ == "__main__":
    Heli().run()
