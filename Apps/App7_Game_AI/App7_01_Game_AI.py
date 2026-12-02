"""Βασικές σταθερές και μαθηματικά εργαλεία για το «Θρύλοι του Σκότους»."""
import math
import random

TILE = 32
SCREEN_W, SCREEN_H = 960, 640
FRAME = 1 / 60

# Τύποι πλακιδίων
T_FLOOR, T_WALL, T_HAZARD, T_PIT, T_ICE, T_SLOW, T_STAIRS, T_DECO = range(8)
SOLID_TILES = (T_WALL, T_PIT)

# Χρώματα διεπαφής
GOLD = "#ffd166"
GREEN = "#4ade80"
RED = "#ff5577"
BLUE = "#38bdf8"
PURPLE = "#c084fc"
ORANGE = "#fb923c"
WHITE = "#ffffff"
MUTED = "#8888a0"
PANEL = "#1b1c2e"
PANEL2 = "#26283f"
FONT = "Consolas"

RARITY_NAMES = ["Κοινό", "Ασυνήθιστο", "Σπάνιο", "Επικό", "Θρυλικό"]
RARITY_COLORS = ["#c8c8d0", "#4ade80", "#38bdf8", "#c084fc", "#ffa500"]


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def dist(ax, ay, bx, by):
    return math.hypot(bx - ax, by - ay)


def angle_to(ax, ay, bx, by):
    return math.atan2(by - ay, bx - ax)


def polar(angle, speed):
    return math.cos(angle) * speed, math.sin(angle) * speed


def norm(x, y):
    d = math.hypot(x, y)
    return (0.0, 0.0) if d == 0 else (x / d, y / d)


def angle_diff(a, b):
    """Μικρότερη προσημασμένη διαφορά γωνιών b - a."""
    return (b - a + math.pi) % math.tau - math.pi


def hex_to_rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(r, g, b):
    return "#%02x%02x%02x" % (int(clamp(r, 0, 255)), int(clamp(g, 0, 255)), int(clamp(b, 0, 255)))


def mix(c1, c2, t):
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return rgb_to_hex(*(lerp(a[i], b[i], t) for i in range(3)))


def shade(c, f):
    """f<1 σκουραίνει, f>1 φωτίζει."""
    r, g, b = hex_to_rgb(c)
    if f <= 1:
        return rgb_to_hex(r * f, g * f, b * f)
    t = f - 1
    return rgb_to_hex(r + (255 - r) * t, g + (255 - g) * t, b + (255 - b) * t)


def pick_weighted(pairs):
    """pairs: [(τιμή, βάρος), ...]"""
    total = sum(w for _, w in pairs)
    r = random.uniform(0, total)
    acc = 0
    for v, w in pairs:
        acc += w
        if r <= acc:
            return v
    return pairs[-1][0]


def fmt(n):
    n = int(n)
    if n >= 1e9:
        return f"{n / 1e9:.2f}B"
    if n >= 1e6:
        return f"{n / 1e6:.2f}M"
    if n >= 1e4:
        return f"{n / 1e3:.1f}K"
    return str(n)


def tile_hash(x, y, salt=0):
    """Σταθερό «τυχαίο» νούμερο ανά πλακίδιο (για διακόσμηση)."""
    h = (x * 73856093) ^ (y * 19349663) ^ (salt * 83492791)
    h = (h ^ (h >> 13)) * 1274126177
    return (h ^ (h >> 16)) & 0xFFFF