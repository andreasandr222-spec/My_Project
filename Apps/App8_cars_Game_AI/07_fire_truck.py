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

"""ΠΥΡΟΣΒΕΣΤΙΚΟ — τρέξε στην πόλη και σβήσε τις φωτιές πριν καούν τα σπίτια!
↑ μπροστά · ↓ όπισθεν · ←/→ στροφή · Κράτα SPACE για νερό (ρίχνει μπροστά)
Το βέλος δείχνει την πιο κοντινή φωτιά · Γέμισε νερό στο κόκκινο υδροστόμιο
"""

K = pygame
WW, WH = 2240, 1440
BLOCK, ROAD = 220, 100


class FireTruck(App):
    title = "Πυροσβεστικό"
    key = "firetruck"
    test_keys = [K.K_UP, K.K_LEFT, K.K_RIGHT, K.K_SPACE]

    def setup(self):
        self.houses = []
        rnd = random.Random(9)
        for bx in range(ROAD, WW - BLOCK // 2, BLOCK + ROAD):
            for by in range(ROAD, WH - BLOCK // 2, BLOCK + ROAD):
                for k in range(4):
                    hx = bx + (k % 2) * (BLOCK // 2) + 10
                    hy = by + (k // 2) * (BLOCK // 2) + 10
                    self.houses.append(dict(r=pygame.Rect(hx, hy, BLOCK // 2 - 20, BLOCK // 2 - 20),
                                            col=hsv(rnd.randint(0, 360), 0.35, 0.95), roof=hsv(rnd.randint(0, 40), 0.6, 0.6)))
        self.hydrants = [(ROAD // 2, ROAD // 2 + (BLOCK + ROAD) * k) for k in range(4)] + [(1010, 590)]
        self.reset()

    def reset(self):
        self.x, self.y = ROAD / 2, ROAD / 2 + 200
        self.ang = 0.0
        self.speed = 0.0
        self.water = 100.0
        for h in self.houses:
            h["fire"] = 0.0
            h["burnt"] = False
        self.saved = 0
        self.lost = 0
        self.t = 0
        self.next_fire = 60
        self.drops = []

    def blocked(self, x, y):
        if x < 15 or y < 15 or x > WW - 15 or y > WH - 15:
            return True
        r = pygame.Rect(x - 16, y - 16, 32, 32)
        for bx in range(ROAD, WW, BLOCK + ROAD):
            for by in range(ROAD, WH, BLOCK + ROAD):
                if r.colliderect((bx, by, BLOCK, BLOCK)):
                    return True
        return False

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.over_t > 40):
                self.reset()
                self.state = "play"
            return
        self.t += 1
        st = self.held(K.K_RIGHT, K.K_d) - self.held(K.K_LEFT, K.K_a)
        if self.held(K.K_UP, K.K_w):
            self.speed = min(6.5, self.speed + 0.25)
        elif self.held(K.K_DOWN, K.K_s):
            self.speed = max(-3, self.speed - 0.25)
        else:
            self.speed *= 0.92
        self.ang += st * 0.06 * clamp(abs(self.speed) / 3, 0.3, 1) * (1 if self.speed >= 0 else -1)
        nx = self.x + math.cos(self.ang) * self.speed
        ny = self.y + math.sin(self.ang) * self.speed
        if not self.blocked(nx, self.y):
            self.x = nx
        else:
            self.speed *= 0.5
        if not self.blocked(self.x, ny):
            self.y = ny
        else:
            self.speed *= 0.5
        # νερό
        if self.held(K.K_SPACE) and self.water > 0:
            self.water -= 0.35
            a = self.ang + random.uniform(-0.15, 0.15)
            self.drops.append([self.x + math.cos(self.ang) * 30, self.y + math.sin(self.ang) * 30, math.cos(a) * 9, math.sin(a) * 9, 22])
        for d in self.drops:
            d[0] += d[2]
            d[1] += d[3]
            d[4] -= 1
            for h in self.houses:
                if h["fire"] > 0 and h["r"].inflate(20, 20).collidepoint(d[0], d[1]):
                    h["fire"] -= 0.9
                    d[4] = 0
                    if h["fire"] <= 0:
                        h["fire"] = 0
                        self.saved += 1
                        self.sfx.play("coin")
                        self.float_text(h["r"].centerx, h["r"].top, "ΣΒΗΣΤΗΚΕ!", (120, 220, 255))
                    break
        self.drops = [d for d in self.drops if d[4] > 0]
        for hx, hy in self.hydrants:
            if math.hypot(self.x - hx, self.y - hy) < 60 and self.water < 100:
                self.water = min(100, self.water + 1.2)
        # φωτιές
        self.next_fire -= 1
        if self.next_fire <= 0:
            ok = [h for h in self.houses if h["fire"] == 0 and not h["burnt"]]
            if ok:
                random.choice(ok)["fire"] = 10.0
                self.sfx.play("hit")
            self.next_fire = max(150, 500 - self.t // 20)
        for h in self.houses:
            if h["fire"] > 0:
                h["fire"] += 0.018
                if self.frame % 6 == 0:
                    self.burst(h["r"].centerx + random.randint(-20, 20), h["r"].centery, random.choice([(255, 140, 30), (255, 220, 60)]),
                               1, 2, 30, 7, -0.05)
                if h["fire"] >= 60:
                    h["fire"] = 0
                    h["burnt"] = True
                    self.lost += 1
                    self.shake = 8
                    self.sfx.play("boom")
                    if self.lost >= 5:
                        self.state = "over"
                        self.over_t = self.frame
                        self.new_best = self.record(self.saved)
                        self.sfx.play("lose")

    def draw(self):
        c = self.canvas
        camx = clamp(self.x - W / 2, 0, WW - W)
        camy = clamp(self.y - H / 2, 0, WH - H)
        c.fill((70, 72, 80))
        for x in range(-int(camx) % 60 - 60, W, 60):
            for y0 in range(ROAD // 2 - 2, WH, BLOCK + ROAD):
                pygame.draw.rect(c, (220, 220, 220), (x, y0 - camy, 30, 4))
        for bx in range(ROAD, WW, BLOCK + ROAD):
            for by in range(ROAD, WH, BLOCK + ROAD):
                pygame.draw.rect(c, (110, 170, 90), (bx - camx, by - camy, BLOCK, BLOCK), border_radius=6)
        for h in self.houses:
            r = h["r"].move(-camx, -camy)
            if r.right < 0 or r.left > W or r.bottom < 0 or r.top > H:
                continue
            if h["burnt"]:
                pygame.draw.rect(c, (40, 35, 35), r, border_radius=4)
                continue
            pygame.draw.rect(c, h["col"], r, border_radius=4)
            pygame.draw.polygon(c, h["roof"], [(r.left, r.centery), (r.centerx, r.top), (r.right, r.centery), (r.centerx, r.bottom)])
            if h["fire"] > 0:
                k = h["fire"] / 60
                glow = pygame.Surface(r.inflate(30, 30).size, pygame.SRCALPHA)
                glow.fill((255, 100, 20, int(60 + 120 * k)))
                c.blit(glow, r.inflate(30, 30))
                for i in range(3):
                    fx = r.left + 12 + i * (r.w - 24) / 2
                    fh = 16 + k * 40 + math.sin(self.frame / 4 + i) * 6
                    pygame.draw.polygon(c, (255, 150, 30), [(fx - 10, r.centery + 10), (fx, r.centery - fh), (fx + 10, r.centery + 10)])
                    pygame.draw.polygon(c, (255, 230, 90), [(fx - 5, r.centery + 10), (fx, r.centery - fh * 0.5), (fx + 5, r.centery + 10)])
                pygame.draw.rect(c, (40, 20, 20), (r.x, r.y - 12, r.w, 6))
                pygame.draw.rect(c, (255, 80, 40), (r.x, r.y - 12, r.w * k, 6))
        for hx, hy in self.hydrants:
            pygame.draw.circle(c, (220, 40, 40), (hx - camx, hy - camy), 10)
            pygame.draw.circle(c, (255, 255, 255), (hx - camx, hy - camy), 10, 2)
        for d in self.drops:
            pygame.draw.circle(c, (120, 190, 255), (d[0] - camx, d[1] - camy), 4)
        self.draw_fx(camx, camy)
        truck = pygame.Surface((60, 30), pygame.SRCALPHA)
        pygame.draw.rect(truck, (220, 40, 40), (0, 0, 60, 30), border_radius=6)
        pygame.draw.rect(truck, (60, 70, 90), (44, 4, 12, 22), border_radius=3)
        pygame.draw.rect(truck, (200, 200, 210), (6, 12, 34, 6))
        light = (80, 160, 255) if self.frame % 20 < 10 else (255, 60, 60)
        pygame.draw.rect(truck, light, (38, 2, 6, 6))
        pygame.draw.rect(truck, light, (38, 22, 6, 6))
        rot = pygame.transform.rotate(truck, -math.degrees(self.ang))
        c.blit(rot, rot.get_rect(center=(self.x - camx, self.y - camy)))
        fires = [h for h in self.houses if h["fire"] > 0]
        if fires:
            f = min(fires, key=lambda h: math.hypot(h["r"].centerx - self.x, h["r"].centery - self.y))
            a = math.atan2(f["r"].centery - self.y, f["r"].centerx - self.x)
            ax, ay = W // 2 + math.cos(a) * 80, 70 + math.sin(a) * 0
            pygame.draw.circle(c, (0, 0, 0), (W // 2, 60), 30)
            tip = (W // 2 + math.cos(a) * 26, 60 + math.sin(a) * 26)
            pygame.draw.line(c, (255, 120, 40), (W // 2 - math.cos(a) * 18, 60 - math.sin(a) * 18), tip, 6)
            pygame.draw.circle(c, (255, 220, 80), tip, 6)
        self.text(f"Σβησμένες {self.saved}", 16, 10, 26)
        self.text("Καμένα σπίτια " + "X" * self.lost + "·" * (5 - self.lost), 16, 42, 20, (255, 150, 120))
        self.text("ΝΕΡΟ", W - 220, 10, 18)
        pygame.draw.rect(c, (20, 30, 50), (W - 220, 34, 200, 14), border_radius=7)
        pygame.draw.rect(c, (90, 170, 255), (W - 220, 34, 2 * max(0, self.water), 14), border_radius=7)
        if self.water < 15 and self.state == "play":
            self.text("Γέμισε νερό στο κόκκινο υδροστόμιο!", W // 2, H - 40, 22, (255, 200, 200), "center")
        if self.state == "menu":
            self.menu_overlay("ΠΥΡΟΣΒΕΣΤΙΚΟ", ["↑/↓ κίνηση · ←/→ στροφή", "Κράτα SPACE για να ρίξεις νερό μπροστά",
                                              "Το βέλος δείχνει την πιο κοντινή φωτιά", "Αν καούν 5 σπίτια, χάνεις",
                                              f"Ρεκόρ: {self.best()} φωτιές"], (255, 140, 80))
        elif self.state == "over":
            self.menu_overlay("Η ΠΟΛΗ ΚΑΗΚΕ!", [f"Έσβησες {self.saved} φωτιές" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"],
                              (255, 120, 80))


if __name__ == "__main__":
    FireTruck().run()
