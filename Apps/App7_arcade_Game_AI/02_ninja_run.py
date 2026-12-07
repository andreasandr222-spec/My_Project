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

"""ΝΙΝΤΖΑ ΤΡΕΞΙΜΟ — ατελείωτο τρέξιμο πάνω από στέγες.
Space/↑ άλμα (και διπλό άλμα) · ↓ γλίστρημα · S κατάστημα στολών
"""

K = pygame
GROUND = 440
BIOMES = [
    ("Πόλη τη Μέρα", (120, 190, 255), (200, 230, 255), (90, 110, 150), (60, 70, 100)),
    ("Ηλιοβασίλεμα", (255, 120, 90), (255, 200, 120), (140, 70, 90), (80, 40, 70)),
    ("Νύχτα", (15, 20, 50), (50, 40, 100), (40, 40, 80), (25, 25, 50)),
    ("Δάσος Μπαμπού", (120, 200, 140), (220, 255, 200), (50, 120, 70), (30, 80, 50)),
    ("Χιονισμένο Βουνό", (170, 200, 230), (240, 250, 255), (130, 150, 180), (100, 110, 140)),
    ("Ηφαίστειο", (60, 10, 10), (200, 60, 20), (90, 30, 30), (50, 15, 15)),
]
SKINS = [("Κόκκινη", (230, 40, 60), 0), ("Μπλε", (50, 120, 255), 150), ("Χρυσή", (255, 200, 40), 400),
         ("Πράσινη", (60, 220, 100), 250), ("Μωβ", (170, 80, 255), 600), ("Ουράνιο Τόξο", None, 1500)]


class NinjaRun(App):
    title = "Νίντζα Τρέξιμο"
    key = "ninja"
    test_keys = [K.K_SPACE, K.K_DOWN, K.K_UP]

    def setup(self):
        self.mine.setdefault("coins", 0)
        self.mine.setdefault("skins", [0])
        self.mine.setdefault("skin", 0)
        rnd = random.Random(3)
        self.far = [(i * 140 + rnd.randint(0, 60), rnd.randint(80, 200)) for i in range(12)]
        self.near = [(i * 90, rnd.randint(60, 160), rnd.randint(50, 80)) for i in range(16)]
        self.stars = [(rnd.randint(0, W), rnd.randint(0, 300)) for _ in range(60)]
        self.reset()

    def reset(self):
        self.y, self.vy = GROUND, 0.0
        self.jumps = 0
        self.slide = 0
        self.speed = 7.0
        self.dist = 0.0
        self.coins = 0
        self.obs = []
        self.items = []
        self.next_obs = 600
        self.shield = 0
        self.magnet = 0
        self.dead = False
        self.trail = []
        self.combo = 0

    @property
    def biome(self):
        return int(self.dist // 600) % len(BIOMES)

    def colors(self):
        b = self.dist / 600
        i = int(b) % len(BIOMES)
        j = (i + 1) % len(BIOMES)
        t = clamp((b % 1 - 0.85) / 0.15, 0, 1)
        return [mix(BIOMES[i][k], BIOMES[j][k], t) for k in range(1, 5)]

    # ---------- κόσμος ----------
    def spawn(self):
        x = W + 60
        lvl = min(1.0, self.dist / 4000)
        kinds = ["spike", "spike", "saw", "bird", "gap", "wall"]
        if lvl > 0.3:
            kinds += ["bird", "gap", "double"]
        k = random.choice(kinds)
        if k == "spike":
            self.obs.append(dict(k=k, x=x, y=GROUND - 26, w=34, h=26))
        elif k == "saw":
            self.obs.append(dict(k=k, x=x, y=GROUND - 40, w=40, h=40))
        elif k == "bird":
            self.obs.append(dict(k=k, x=x, y=GROUND - 78, w=46, h=30))
        elif k == "gap":
            gw = random.randint(110, 150 + int(lvl * 60))
            self.obs.append(dict(k=k, x=x, y=GROUND, w=gw, h=200))
        elif k == "wall":
            self.obs.append(dict(k=k, x=x, y=GROUND - 70, w=40, h=70))
        elif k == "double":
            self.obs.append(dict(k="spike", x=x, y=GROUND - 26, w=34, h=26))
            self.obs.append(dict(k="spike", x=x + 160, y=GROUND - 26, w=34, h=26))
        # νομίσματα σε τόξο
        if random.random() < 0.7:
            base = x + random.randint(-40, 40)
            arc = random.random() < 0.6
            for i in range(6):
                cy = GROUND - 30 - (math.sin(i / 5 * math.pi) * 110 if arc else 0)
                self.items.append(dict(k="coin", x=base + i * 34, y=cy))
        if random.random() < 0.06:
            self.items.append(dict(k=random.choice(["shield", "magnet"]), x=x + 80, y=GROUND - 120))
        gap = random.randint(330, 520) - int(lvl * 120)
        self.next_obs = max(230, gap) + self.speed * 8

    def on_ground(self):
        px = 200
        for o in self.obs:
            if o["k"] == "gap" and o["x"] + 8 < px and px + 22 < o["x"] + o["w"] - 4:
                return False
        return True

    def update(self):
        if self.state == "menu":
            if self.pressed(K.K_SPACE, K.K_RETURN, K.K_UP):
                self.reset()
                self.state = "play"
            elif self.pressed(K.K_s):
                self.state = "shop"
            return
        if self.state == "shop":
            for i in range(len(SKINS)):
                if self.pressed(K.K_1 + i):
                    if i in self.mine["skins"]:
                        self.mine["skin"] = i
                        self.sfx.play("click")
                    elif self.mine["coins"] >= SKINS[i][2]:
                        self.mine["coins"] -= SKINS[i][2]
                        self.mine["skins"].append(i)
                        self.mine["skin"] = i
                        self.sfx.play("power")
                    self.save()
            if self.pressed(K.K_SPACE, K.K_RETURN, K.K_BACKSPACE):
                self.state = "menu"
            return
        if self.state == "over":
            if self.pressed(K.K_SPACE, K.K_RETURN) and self.frame - self.over_t > 30:
                self.reset()
                self.state = "play"
            return
        # έλεγχος
        ground = self.on_ground()
        grounded = self.y >= GROUND and ground
        if self.pressed(K.K_SPACE, K.K_UP, K.K_w):
            if grounded or self.jumps < 2:
                self.vy = -14.5 if self.jumps == 0 else -12
                self.jumps += 1
                self.slide = 0
                self.sfx.play("jump")
                self.burst(215, self.y, (255, 255, 255), 6, 2, 15, 3)
        if self.held(K.K_DOWN, K.K_s):
            if grounded:
                self.slide = 12
            else:
                self.vy += 1.4
        self.slide = max(0, self.slide - 1)
        self.vy += 0.75
        self.y += self.vy
        if self.y >= GROUND and ground and self.y - self.vy <= GROUND + 2:
            self.y = GROUND
            self.vy = 0
            self.jumps = 0
        if self.y > H + 60:
            self.die()
            return
        # κίνηση κόσμου
        self.speed = min(16, 7 + self.dist / 900)
        self.dist += self.speed / 10
        for o in self.obs:
            o["x"] -= self.speed
        for it in self.items:
            it["x"] -= self.speed
            if self.magnet and abs(it["x"] - 210) < 260:
                it["x"] += (210 - it["x"]) * 0.15
                it["y"] += (self.y - 30 - it["y"]) * 0.15
        self.obs = [o for o in self.obs if o["x"] + o["w"] > -50]
        self.items = [i for i in self.items if i["x"] > -40 and not i.get("got")]
        self.next_obs -= self.speed
        if self.next_obs <= 0:
            self.spawn()
        self.shield = max(0, self.shield - 1)
        self.magnet = max(0, self.magnet - 1)
        # συγκρούσεις
        ph = 26 if self.slide else 52
        pr = pygame.Rect(192, self.y - ph, 28, ph)
        for o in self.obs:
            if o["k"] == "gap":
                continue
            r = pygame.Rect(o["x"] + 4, o["y"] + 4, o["w"] - 8, o["h"] - 6)
            if pr.colliderect(r):
                if self.shield:
                    o["x"] = -999
                    self.shield = 0
                    self.burst(r.centerx, r.centery, (120, 200, 255), 20)
                    self.sfx.play("boom")
                    self.shake = 6
                elif self.vy > 2 and pr.bottom < r.top + 18 and o["k"] in ("bird", "saw"):
                    o["x"] = -999          # πάτημα από πάνω!
                    self.vy = -11
                    self.jumps = 1
                    self.combo += 1
                    self.coins += 5 * self.combo
                    self.float_text(210, self.y - 70, f"ΠΑΤΗΜΑ! +{5 * self.combo}", (255, 230, 90))
                    self.burst(r.centerx, r.centery, (255, 230, 90), 18)
                    self.sfx.play("power")
                else:
                    self.die()
                    return
        if grounded:
            self.combo = 0
        for it in self.items:
            if pr.inflate(16, 16).collidepoint(it["x"], it["y"]):
                it["got"] = True
                if it["k"] == "coin":
                    self.coins += 1
                    self.sfx.play("coin")
                    self.burst(it["x"], it["y"], (255, 220, 60), 5, 2, 12, 3)
                else:
                    setattr(self, it["k"], 600)
                    self.float_text(210, self.y - 80, "ΑΣΠΙΔΑ!" if it["k"] == "shield" else "ΜΑΓΝΗΤΗΣ!", (150, 220, 255))
                    self.sfx.play("power")
        old_b = int((self.dist - self.speed / 10) // 600)
        if int(self.dist // 600) != old_b:
            self.float_text(W // 2, 140, BIOMES[self.biome][0].upper(), (255, 255, 255), 40)
            self.sfx.play("level")
        self.trail.append((200, self.y))
        self.trail = self.trail[-8:]

    def die(self):
        self.state = "over"
        self.over_t = self.frame
        self.shake = 14
        self.flash = 8
        self.burst(210, self.y - 26, self.skin_color(), 40, 7)
        self.sfx.play("lose")
        self.mine["coins"] += self.coins
        self.new_best = self.record(int(self.dist))
        self.save()

    def skin_color(self):
        c = SKINS[self.mine["skin"]][1]
        return c or hsv(self.frame * 4)

    # ---------- σχεδίαση ----------
    def draw(self):
        c = self.canvas
        sky, glow, far, near = self.colors()
        for i in range(0, H, 8):
            pygame.draw.rect(c, mix(sky, glow, i / H), (0, i, W, 8))
        if self.biome in (2, 5):
            for x, y in self.stars:
                if (x + self.frame) % 97 > 3:
                    pygame.draw.circle(c, (255, 255, 230), (x, y), 1)
        pygame.draw.circle(c, mix(glow, (255, 255, 255), 0.5), (760, 120), 50)
        off = self.dist * 3
        for i, (x, h) in enumerate(self.far):
            xx = (x - off * 0.2) % (12 * 140) - 140
            pygame.draw.polygon(c, far, [(xx, GROUND), (xx + 120, GROUND - h - 100), (xx + 240, GROUND)])
        for i, (x, h, w) in enumerate(self.near):
            xx = (x - off * 0.5) % (16 * 90) - 90
            pygame.draw.rect(c, near, (xx, GROUND - h, w, h))
            for wy in range(int(GROUND - h + 12), GROUND - 10, 22):
                if (i + wy) % 3:
                    pygame.draw.rect(c, mix(near, glow, 0.5), (xx + 10, wy, 8, 10))
        # έδαφος (στέγες) με κενά
        gaps = sorted((o["x"], o["x"] + o["w"]) for o in self.obs if o["k"] == "gap")
        x0 = -10
        segs = []
        for a, b in gaps:
            segs.append((x0, a))
            x0 = b
        segs.append((x0, W + 10))
        roof = mix(near, (0, 0, 0), 0.3)
        for a, b in segs:
            if b > a:
                pygame.draw.rect(c, roof, (a, GROUND, b - a, H - GROUND))
                pygame.draw.rect(c, mix(glow, near, 0.5), (a, GROUND, b - a, 6))
                for tx in range(int(a - (self.dist * 10) % 40), int(b), 40):
                    if tx > a:
                        pygame.draw.line(c, mix(roof, (0, 0, 0), 0.3), (tx, GROUND + 6), (tx, H), 2)
        for it in self.items:
            if it["k"] == "coin":
                w = abs(math.sin(self.frame / 8 + it["x"] / 50)) * 9 + 2
                pygame.draw.ellipse(c, (255, 210, 50), (it["x"] - w / 2, it["y"] - 9, w, 18))
            else:
                col = (120, 200, 255) if it["k"] == "shield" else (220, 100, 255)
                pygame.draw.circle(c, col, (it["x"], it["y"] + math.sin(self.frame / 10) * 5), 14, 4)
                self.text("Α" if it["k"] == "shield" else "Μ", it["x"], it["y"], 18, col, "center")
        for o in self.obs:
            self.draw_obs(o)
        if self.state not in ("menu", "shop") and not (self.state == "over"):
            self.draw_ninja()
        self.draw_fx()
        if self.state in ("play", "pause", "over"):
            self.text(f"{int(self.dist)} μ", 20, 14, 34)
            self.text(f"● {self.coins}", 20, 54, 26, (255, 215, 60))
            self.text(f"Ρεκόρ {self.best()} μ", W - 20, 18, 22, (230, 230, 240), "right")
            if self.shield:
                self.text("ΑΣΠΙΔΑ", W - 20, 48, 20, (140, 210, 255), "right")
            if self.magnet:
                self.text("ΜΑΓΝΗΤΗΣ", W - 20, 72, 20, (220, 140, 255), "right")
        if self.state == "menu":
            self.menu_overlay("ΝΙΝΤΖΑ ΤΡΕΞΙΜΟ", ["SPACE άλμα (πάτα 2 φορές για διπλό!)", "↓ γλίστρημα κάτω από πουλιά",
                                               "Πάτα τα πουλιά και τα πριόνια από πάνω για μπόνους",
                                               f"Ρεκόρ {self.best()} μ   ·   ● {self.mine['coins']}", "SPACE ξεκίνα   ·   S στολές"])
        elif self.state == "shop":
            self.draw_shop()
        elif self.state == "over":
            self.menu_overlay("ΕΠΕΣΕΣ!", [f"{int(self.dist)} μέτρα" + ("   ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""),
                                         f"+{self.coins} νομίσματα (σύνολο {self.mine['coins']})", "SPACE ξανά · Esc μενού"], (255, 100, 100))

    def draw_obs(self, o):
        c = self.canvas
        x, y, w, h = o["x"], o["y"], o["w"], o["h"]
        if o["k"] == "spike":
            for i in range(2):
                pygame.draw.polygon(c, (200, 200, 210), [(x + i * 17, y + h), (x + i * 17 + 8, y), (x + i * 17 + 17, y + h)])
                pygame.draw.polygon(c, (90, 90, 100), [(x + i * 17, y + h), (x + i * 17 + 8, y), (x + i * 17 + 17, y + h)], 2)
        elif o["k"] == "saw":
            cx, cy = x + w / 2, y + h / 2
            pts = []
            for i in range(16):
                a = i / 16 * math.tau + self.frame * 0.3
                r = 20 if i % 2 else 14
                pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
            pygame.draw.polygon(c, (190, 190, 200), pts)
            pygame.draw.circle(c, (80, 80, 90), (cx, cy), 6)
        elif o["k"] == "bird":
            flap = math.sin(self.frame / 4) * 10
            pygame.draw.ellipse(c, (60, 50, 70), (x + 8, y + 8, 30, 16))
            pygame.draw.polygon(c, (80, 70, 90), [(x + 20, y + 14), (x + 6, y + flap), (x + 30, y + 12)])
            pygame.draw.polygon(c, (255, 180, 40), [(x + 6, y + 14), (x - 4, y + 17), (x + 6, y + 19)])
            pygame.draw.circle(c, (255, 255, 255), (x + 14, y + 13), 3)
        elif o["k"] == "wall":
            pygame.draw.rect(c, (120, 80, 50), (x, y, w, h), border_radius=4)
            for i in range(0, h, 14):
                pygame.draw.line(c, (80, 50, 30), (x, y + i), (x + w, y + i), 2)

    def draw_ninja(self):
        c = self.canvas
        x, y = 200, self.y
        col = self.skin_color()
        for i, (tx, ty) in enumerate(self.trail):
            s = pygame.Surface((28, 40), pygame.SRCALPHA)
            s.fill((*col, 20 + i * 8))
            c.blit(s, (tx - 6 - (len(self.trail) - i) * 6, ty - 46))
        if self.shield:
            pygame.draw.circle(c, (120, 200, 255), (x + 14, y - 26), 38, 3)
        if self.slide:
            pygame.draw.rect(c, (25, 25, 35), (x - 6, y - 22, 46, 22), border_radius=8)
            pygame.draw.rect(c, col, (x + 18, y - 20, 20, 5))
            pygame.draw.circle(c, (255, 255, 255), (x + 32, y - 13), 2)
            return
        run = math.sin(self.frame / 3) * 8 if self.y >= GROUND else 4
        pygame.draw.line(c, (25, 25, 35), (x + 8, y - 16), (x + 4 - run, y), 6)
        pygame.draw.line(c, (25, 25, 35), (x + 20, y - 16), (x + 24 + run, y), 6)
        pygame.draw.rect(c, (25, 25, 35), (x, y - 44, 28, 30), border_radius=8)
        pygame.draw.rect(c, col, (x, y - 40, 28, 6))
        tail = math.sin(self.frame / 4) * 5
        pygame.draw.line(c, col, (x, y - 37), (x - 18, y - 34 + tail), 4)
        pygame.draw.rect(c, (255, 220, 190), (x + 12, y - 33, 14, 6))
        pygame.draw.circle(c, (0, 0, 0), (x + 21, y - 30), 2)
        if self.jumps == 2 and self.vy < 0:
            pygame.draw.arc(c, (255, 255, 255), (x - 10, y - 60, 48, 70), 0, math.pi, 2)

    def draw_shop(self):
        self.panel((0, 0, W, H), (0, 0, 0), 190)
        self.text("ΣΤΟΛΕΣ ΝΙΝΤΖΑ", W // 2, 60, 44, (255, 215, 60), "center")
        self.text(f"● {self.mine['coins']}", W // 2, 110, 28, (255, 215, 60), "center")
        for i, (name, col, price) in enumerate(SKINS):
            x = 90 + (i % 3) * 270
            y = 160 + (i // 3) * 160
            owned = i in self.mine["skins"]
            sel = self.mine["skin"] == i
            self.panel((x, y, 240, 140), (25, 25, 45), 230, (255, 215, 60) if sel else (90, 90, 120))
            cc = col or hsv(self.frame * 4 + i * 40)
            pygame.draw.rect(self.canvas, (25, 25, 35), (x + 20, y + 40, 40, 50), border_radius=8)
            pygame.draw.rect(self.canvas, cc, (x + 20, y + 48, 40, 8))
            self.text(f"{i + 1}. {name}", x + 75, y + 40, 22, cc)
            self.text("ΦΟΡΑΣ ΤΗΝ" if sel else "ΔΙΚΗ ΣΟΥ" if owned else f"● {price}", x + 75, y + 76, 20,
                      (120, 255, 120) if owned else (255, 215, 60))
        self.text("Πάτα 1-6 για αγορά/επιλογή · SPACE πίσω", W // 2, H - 40, 22, (200, 200, 220), "center")


if __name__ == "__main__":
    NinjaRun().run()
