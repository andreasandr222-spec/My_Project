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

"""ΚΛΕΙΔΙΑ ΤΡΕΝΩΝ — στείλε κάθε τρένο στον σταθμό με το ΙΔΙΟ χρώμα!
Πλήκτρα 1, 2, 3: αλλάζεις τα κλειδιά (διακλαδώσεις) των γραμμών
Σωστός σταθμός = +1 · Λάθος σταθμός = χάνεις μια καρδιά · Τα τρένα γίνονται όλο και πιο γρήγορα!
"""

K = pygame
COLS = {"Κόκκινος": (235, 70, 70), "Μπλε": (70, 130, 240), "Πράσινος": (70, 200, 100), "Κίτρινος": (245, 205, 60)}
STATIONS = {"A": ((880, 80), "Κόκκινος"), "B": ((880, 220), "Μπλε"), "C": ((880, 320), "Πράσινος"), "D": ((880, 460), "Κίτρινος")}
# κόμβος -> (επάνω διαδρομή, κάτω διαδρομή), κάθε διαδρομή: (σημεία, επόμενος κόμβος)
NET = {
    "S1": (([(250, 270), (330, 150), (500, 150)], "S2"), ([(250, 270), (330, 390), (500, 390)], "S3")),
    "S2": (([(500, 150), (600, 80), (880, 80)], "A"), ([(500, 150), (600, 220), (880, 220)], "B")),
    "S3": (([(500, 390), (600, 320), (880, 320)], "C"), ([(500, 390), (600, 460), (880, 460)], "D")),
}
SWITCH_POS = {"S1": (250, 270), "S2": (500, 150), "S3": (500, 390)}
SWITCH_KEYS = {"S1": K.K_1, "S2": K.K_2, "S3": K.K_3}
ENTRY = [(-40, 270), (250, 270)]


class Trains(App):
    title = "Κλειδιά Τρένων"
    key = "trains"
    test_keys = [K.K_1, K.K_2, K.K_3]

    def setup(self):
        self.reset()

    def reset(self):
        self.sw = {k: 0 for k in NET}
        self.trains = []
        self.score = 0
        self.lives = 5
        self.t = 0
        self.next_t = 60
        self.speed = 1.4

    def spawn(self):
        name = random.choice(list(COLS))
        self.trains.append(dict(col=name, path=ENTRY, seg=0, d=0.0, hist=[ENTRY[0]] * 60, node="S1"))

    def advance(self, tr, dist):
        while dist > 0:
            a, b = tr["path"][tr["seg"]], tr["path"][tr["seg"] + 1]
            ln = math.hypot(b[0] - a[0], b[1] - a[1])
            left = ln - tr["d"]
            if dist < left:
                tr["d"] += dist
                return True
            dist -= left
            tr["seg"] += 1
            tr["d"] = 0.0
            if tr["seg"] >= len(tr["path"]) - 1:
                node = tr["node"]
                if node in NET:
                    pts, nxt = NET[node][self.sw[node]]
                    tr["path"], tr["seg"], tr["node"] = pts, 0, nxt
                else:
                    self.arrive(tr, node)
                    return False
        return True

    def pos(self, tr):
        a, b = tr["path"][tr["seg"]], tr["path"][tr["seg"] + 1]
        ln = math.hypot(b[0] - a[0], b[1] - a[1]) or 1
        t = tr["d"] / ln
        return (lerp(a[0], b[0], t), lerp(a[1], b[1], t)), math.atan2(b[1] - a[1], b[0] - a[0])

    def arrive(self, tr, st):
        (x, y), want = STATIONS[st]
        if want == tr["col"]:
            self.score += 1
            self.sfx.play("coin")
            self.float_text(x - 60, y - 30, "+1", (120, 255, 140))
            self.burst(x, y, COLS[want], 14, 4)
        else:
            self.lives -= 1
            self.sfx.play("boom")
            self.shake = 8
            self.float_text(x - 60, y - 30, "ΛΑΘΟΣ ΣΤΑΘΜΟΣ!", (255, 100, 100))
            if self.lives <= 0:
                self.state = "over"
                self.over_t = self.frame
                self.new_best = self.record(self.score)
                self.sfx.play("lose")

    def update(self):
        if self.state in ("menu", "over"):
            if self.pressed(K.K_SPACE, K.K_RETURN) and (self.state == "menu" or self.frame - self.over_t > 30):
                self.reset()
                self.state = "play"
            return
        for sid, key in SWITCH_KEYS.items():
            if self.pressed(key, getattr(K, f"K_KP{sid[1]}")):
                self.sw[sid] ^= 1
                self.sfx.play("click")
        self.t += 1
        self.speed = 1.4 + self.t / 3600 * 0.5
        self.next_t -= 1
        if self.next_t <= 0:
            self.spawn()
            self.next_t = max(70, int(260 - self.t / 25))
        alive = []
        for tr in self.trains:
            if self.advance(tr, self.speed):
                p, _ = self.pos(tr)
                tr["hist"] = (tr["hist"] + [p])[-60:]
                alive.append(tr)
        self.trains = alive

    def draw(self):
        c = self.canvas
        c.fill((95, 150, 80))
        rnd = random.Random(3)
        for _ in range(40):
            x, y = rnd.randint(0, W), rnd.randint(0, H)
            pygame.draw.circle(c, (80, 135, 70), (x, y), rnd.randint(6, 18))

        def rail(pts, active=True):
            col = (120, 90, 60) if active else (100, 85, 70)
            for a, b in zip(pts, pts[1:]):
                pygame.draw.line(c, col, a, b, 16)
            for a, b in zip(pts, pts[1:]):
                pygame.draw.line(c, (200, 200, 210) if active else (140, 140, 150), a, b, 4)
        rail(ENTRY)
        for sid, opts in NET.items():
            for i, (pts, _) in enumerate(opts):
                rail(pts, self.sw[sid] == i)
        for sid, opts in NET.items():
            pts, _ = opts[self.sw[sid]]
            rail(pts, True)
        for st, ((x, y), name) in STATIONS.items():
            pygame.draw.rect(c, COLS[name], (x - 10, y - 30, 70, 60), border_radius=8)
            pygame.draw.rect(c, (255, 255, 255), (x - 10, y - 30, 70, 60), 3, border_radius=8)
            pygame.draw.polygon(c, mix(COLS[name], (0, 0, 0), 0.3), [(x - 16, y - 30), (x + 25, y - 50), (x + 66, y - 30)])
        for sid, (x, y) in SWITCH_POS.items():
            pygame.draw.circle(c, (30, 30, 40), (x, y), 22)
            pygame.draw.circle(c, (255, 230, 90), (x, y), 22, 3)
            self.text(sid[1], x, y, 22, (255, 230, 90), "center")
            pts, _ = NET[sid][self.sw[sid]]
            ang = math.atan2(pts[1][1] - pts[0][1], pts[1][0] - pts[0][0])
            pygame.draw.line(c, (255, 230, 90), (x + math.cos(ang) * 24, y + math.sin(ang) * 24),
                             (x + math.cos(ang) * 50, y + math.sin(ang) * 50), 6)
        for tr in self.trains:
            col = COLS[tr["col"]]
            hist = tr["hist"]
            for k, idx in enumerate((-1, -18, -34, -50)):
                if len(hist) >= -idx:
                    x, y = hist[idx]
                    x2, y2 = hist[idx - 3] if len(hist) >= -idx + 3 else (x - 1, y)
                    ang = math.atan2(y - y2, x - x2)
                    car = pygame.Surface((30, 18), pygame.SRCALPHA)
                    pygame.draw.rect(car, col if k else mix(col, (0, 0, 0), 0.25), (0, 0, 30, 18), border_radius=5)
                    pygame.draw.rect(car, (255, 255, 255), (6, 4, 18, 10), 2, border_radius=3)
                    if k == 0:
                        pygame.draw.rect(car, (255, 255, 200), (26, 6, 4, 6))
                    rot = pygame.transform.rotate(car, -math.degrees(ang))
                    c.blit(rot, rot.get_rect(center=(x, y)))
        self.draw_fx()
        self.text(f"Παραδόσεις {self.score}", 16, 10, 28)
        self.text("♥" * self.lives, W - 16, 10, 28, (255, 80, 100), "right")
        self.text("1 · 2 · 3 = κλειδιά", 16, H - 34, 20, (255, 255, 255))
        if self.state == "menu":
            self.menu_overlay("ΚΛΕΙΔΙΑ ΤΡΕΝΩΝ", ["Κάθε τρένο πρέπει να φτάσει στον σταθμό του χρώματός του",
                                                "Πάτα 1, 2, 3 για να γυρίσεις τα κλειδιά", "Η κίτρινη γραμμή δείχνει πού θα πάει το τρένο",
                                                f"Ρεκόρ: {self.best()}", "SPACE για αρχή"], (255, 230, 90))
        elif self.state == "over":
            self.menu_overlay("ΧΑΟΣ ΣΤΙΣ ΓΡΑΜΜΕΣ!", [f"Παραδόσεις: {self.score}" + ("  ΝΕΟ ΡΕΚΟΡ!" if self.new_best else ""), "SPACE ξανά"],
                              (255, 120, 100))


if __name__ == "__main__":
    Trains().run()
