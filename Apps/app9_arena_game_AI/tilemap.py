"""Χάρτης σε grid από tiles: σύγκρουση, οπτική επαφή, θάμνοι, εύρεση διαδρομής, σχεδίαση.

Σύμβολα στα αρχεία πιστών (maps/*.json, πεδίο "rows"):
  .  έδαφος
  X  ατσάλινος τοίχος – δεν σπάει ποτέ
  #  τοίχος – σπάει μόνο με super που "σπάει τοίχους"
  C  κουτί – σπάει με οποιοδήποτε super
  *  θάμνος – κρύβει όποιον είναι μέσα
  ~  νερό – δεν περνάς, οι σφαίρες περνάνε
  S  σημείο εκκίνησης (Last Stand)
  1  εκκίνηση μπλε ομάδας      2  εκκίνηση κόκκινης ομάδας
  M  ορυχείο διαμαντιών (Crystal Rush)
  O  αρχική θέση μπάλας (Arena Ball)
  Y  τέρμα μπλε ομάδας (εδώ σκοράρουν οι κόκκινοι)
  Z  τέρμα κόκκινης ομάδας (εδώ σκοράρουν οι μπλε)
"""
import math
from collections import deque

import pygame

import images
from settings import TILE

GROUND, STEEL, WALL, CRATE, BUSH, WATER = ".", "X", "#", "C", "*", "~"
GOAL_BLUE, GOAL_RED = "Y", "Z"

BLOCKS_MOVE = {STEEL, WALL, CRATE, WATER}
BLOCKS_SHOT = {STEEL, WALL, CRATE}
SOLID_DRAW = {STEEL, WALL, CRATE}


class TileMap:
    on_break = None              # συνάρτηση (tx, ty) όταν σπάει κάτι (π.χ. για ήχο)

    def __init__(self, rows):
        w = max(len(r) for r in rows)
        self.grid = [list(r.ljust(w, GROUND)) for r in rows]
        self.h = len(self.grid)
        self.w = w
        self.px_w = self.w * TILE
        self.px_h = self.h * TILE
        self.spawns = []                 # Last Stand
        self.team_spawns = ([], [])      # μπλε, κόκκινοι
        self.gem_mine = None
        self.ball_spawn = None
        self.goals = {GOAL_BLUE: [], GOAL_RED: []}
        for ty, row in enumerate(self.grid):
            for tx, ch in enumerate(row):
                c = ((tx + 0.5) * TILE, (ty + 0.5) * TILE)
                if ch == "S":
                    self.spawns.append(c)
                elif ch == "1":
                    self.team_spawns[0].append(c)
                elif ch == "2":
                    self.team_spawns[1].append(c)
                elif ch == "M":
                    self.gem_mine = c
                elif ch == "O":
                    self.ball_spawn = c
                elif ch in self.goals:
                    self.goals[ch].append((tx, ty))
                    continue
                else:
                    continue
                row[tx] = GROUND
        self.bushes = [((tx + 0.5) * TILE, (ty + 0.5) * TILE)
                       for ty in range(self.h) for tx in range(self.w) if self.grid[ty][tx] == BUSH]

    # ---------- βασικά ----------
    def tile(self, tx, ty):
        if 0 <= tx < self.w and 0 <= ty < self.h:
            return self.grid[ty][tx]
        return STEEL

    def tile_at(self, x, y):
        return self.tile(int(x // TILE), int(y // TILE))

    def blocks_move(self, tx, ty):
        return self.tile(tx, ty) in BLOCKS_MOVE

    def blocks_shot(self, tx, ty):
        return self.tile(tx, ty) in BLOCKS_SHOT

    def point_blocks_shot(self, x, y):
        return self.blocks_shot(int(x // TILE), int(y // TILE))

    def in_bush(self, x, y):
        return self.tile_at(x, y) == BUSH

    def can_break(self, tx, ty, wall_breaker):
        t = self.tile(tx, ty)
        if not (0 < tx < self.w - 1 and 0 < ty < self.h - 1):
            return False
        return t == CRATE or (t == WALL and wall_breaker)

    def break_tile(self, tx, ty):
        self.grid[ty][tx] = GROUND
        if self.on_break:
            self.on_break(tx, ty)

    # ---------- σύγκρουση κύκλου με tiles ----------
    def circle_blocked(self, x, y, r, for_shot=False):
        """Ακουμπάει ο κύκλος σε εμπόδιο; for_shot=True: μόνο ό,τι σταματάει σφαίρες (όχι νερό)."""
        blocks = self.blocks_shot if for_shot else self.blocks_move
        x0, x1 = int((x - r) // TILE), int((x + r) // TILE)
        y0, y1 = int((y - r) // TILE), int((y + r) // TILE)
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                if blocks(tx, ty):
                    rx, ry = tx * TILE, ty * TILE
                    cx = min(max(x, rx), rx + TILE)
                    cy = min(max(y, ry), ry + TILE)
                    if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                        return True
        return False

    # ---------- οπτική επαφή ----------
    def line_clear(self, x0, y0, x1, y1, for_move=False):
        check = self.blocks_move if for_move else self.blocks_shot
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist / (TILE / 4)))
        for i in range(1, steps):
            t = i / steps
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            if check(int(x // TILE), int(y // TILE)):
                return False
        return True

    def walk_clear(self, x0, y0, x1, y1, r):
        """Μπορεί ένας κύκλος ακτίνας r να πάει ευθεία από το (x0,y0) στο (x1,y1);"""
        dx, dy = x1 - x0, y1 - y0
        d = math.hypot(dx, dy)
        if d < 1:
            return True
        nx, ny = -dy / d * r, dx / d * r
        return (self.line_clear(x0 + nx, y0 + ny, x1 + nx, y1 + ny, True)
                and self.line_clear(x0 - nx, y0 - ny, x1 - nx, y1 - ny, True))

    # ---------- διαδρομή (BFS) ----------
    def find_path(self, sx, sy, gx, gy):
        start = (int(sx // TILE), int(sy // TILE))
        goal = (int(gx // TILE), int(gy // TILE))
        if self.blocks_move(*goal):
            return []
        prev = {start: None}
        q = deque([start])
        while q:
            cur = q.popleft()
            if cur == goal:
                break
            cx, cy = cur
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if (nx, ny) not in prev and not self.blocks_move(nx, ny):
                    prev[(nx, ny)] = cur
                    q.append((nx, ny))
        if goal not in prev:
            return []
        path = []
        node = goal
        while node != start and node is not None:
            path.append(((node[0] + 0.5) * TILE, (node[1] + 0.5) * TILE))
            node = prev[node]
        path.reverse()
        return path

    def nearest_free(self, x, y, r):
        """Το πλησιέστερο σημείο όπου χωράει ένας κύκλος ακτίνας r (π.χ. μετά από άλμα)."""
        cx, cy = int(x // TILE), int(y // TILE)
        for ring in range(0, 10):
            best, bd = None, 1e18
            for ty in range(cy - ring, cy + ring + 1):
                for tx in range(cx - ring, cx + ring + 1):
                    if max(abs(tx - cx), abs(ty - cy)) != ring:
                        continue
                    px, py = (tx + 0.5) * TILE, (ty + 0.5) * TILE
                    if not self.circle_blocked(px, py, r):
                        d = (px - x) ** 2 + (py - y) ** 2
                        if d < bd:
                            best, bd = (px, py), d
            if best:
                return best
        return x, y

    def random_open_point(self, rng):
        for _ in range(200):
            tx, ty = rng.randrange(self.w), rng.randrange(self.h)
            if not self.blocks_move(tx, ty):
                return (tx + 0.5) * TILE, (ty + 0.5) * TILE
        return self.px_w / 2, self.px_h / 2

    # ---------- σχεδίαση ----------
    def visible_range(self, surf, cam_x, cam_y):
        sw, sh = surf.get_size()
        tx0, ty0 = max(0, int(cam_x // TILE)), max(0, int(cam_y // TILE) - 1)
        tx1 = min(self.w - 1, int((cam_x + sw) // TILE) + 1)
        ty1 = min(self.h - 1, int((cam_y + sh) // TILE) + 1)
        return tx0, ty0, tx1, ty1

    def draw_ground(self, surf, cam_x, cam_y, theme, t):
        tx0, ty0, tx1, ty1 = self.visible_range(surf, cam_x, cam_y)
        ga, gb = theme["ground_a"], theme["ground_b"]
        img_ground = images.scaled("tiles/ground.png", TILE, TILE)
        img_water = images.scaled("tiles/water.png", TILE, TILE)
        for ty in range(ty0, ty1 + 1):
            row = self.grid[ty]
            for tx in range(tx0, tx1 + 1):
                ch = row[tx]
                x, y = tx * TILE - cam_x, ty * TILE - cam_y
                if ch == WATER and img_water is not None:
                    surf.blit(img_water, (x, y))
                    continue
                if ch == WATER:
                    surf.fill(theme["water"], (x, y, TILE, TILE))
                    off = int((math.sin(t * 2 + tx * 0.7 + ty * 0.5) + 1) * 8)
                    pygame.draw.line(surf, theme["water_light"], (x + 8, y + 18 + off),
                                     (x + 30, y + 18 + off), 3)
                    pygame.draw.line(surf, theme["water_light"], (x + 34, y + 40 - off // 2),
                                     (x + 56, y + 40 - off // 2), 3)
                    continue
                if img_ground is not None:
                    surf.blit(img_ground, (x, y))
                else:
                    surf.fill(ga if (tx + ty) % 2 == 0 else gb, (x, y, TILE, TILE))
                if ch == GOAL_BLUE or ch == GOAL_RED:
                    _tint(surf, (x, y, TILE, TILE), (70, 140, 255, 110) if ch == GOAL_BLUE
                          else (255, 80, 80, 110))
        if self.gem_mine:
            mx, my = self.gem_mine[0] - cam_x, self.gem_mine[1] - cam_y
            pygame.draw.circle(surf, (60, 30, 90), (int(mx), int(my)), 30)
            pygame.draw.circle(surf, (150, 80, 220), (int(mx), int(my)), 30, 4)

    def draw_solids(self, surf, cam_x, cam_y, theme):
        tx0, ty0, tx1, ty1 = self.visible_range(surf, cam_x, cam_y)
        imgs = {CRATE: images.scaled("tiles/crate.png", TILE, TILE + 12),
                WALL: images.scaled("tiles/wall.png", TILE, TILE + 12),
                STEEL: images.scaled("tiles/steel.png", TILE, TILE + 12)}
        for ty in range(ty0, ty1 + 1):
            row = self.grid[ty]
            for tx in range(tx0, tx1 + 1):
                ch = row[tx]
                if ch not in SOLID_DRAW:
                    continue
                x, y = tx * TILE - cam_x, ty * TILE - cam_y
                if imgs[ch] is not None:          # δική σου εικόνα (λίγο ψηλότερη για "3D")
                    surf.blit(imgs[ch], (x, y - 12))
                    continue
                if ch == CRATE:
                    _draw_crate(surf, x, y, theme)
                else:
                    top_c = theme["steel_top"] if ch == STEEL else theme["wall_top"]
                    side_c = theme["steel_side"] if ch == STEEL else theme["wall_side"]
                    surf.fill(side_c, (x, y, TILE, TILE))
                    top = pygame.Rect(x, y - 12, TILE, TILE)
                    surf.fill(top_c, top)
                    pygame.draw.rect(surf, _lighter(top_c), top, 2)
                    if ch == STEEL:
                        for cx, cy in ((10, 10), (TILE - 10, 10), (10, TILE - 10),
                                       (TILE - 10, TILE - 10)):
                            pygame.draw.circle(surf, side_c, (x + cx, y - 12 + cy), 3)

    def draw_bushes(self, surf, cam_x, cam_y, theme, fade_points=()):
        """fade_points: θέσεις (x, y) γύρω από τις οποίες ο θάμνος γίνεται διάφανος."""
        tx0, ty0, tx1, ty1 = self.visible_range(surf, cam_x, cam_y)
        full, faded = _bush_tiles(theme)
        custom = _custom_bush()
        if custom:
            full, faded = custom
        fr2 = (TILE * 1.3) ** 2
        for ty in range(ty0, ty1 + 1):
            row = self.grid[ty]
            for tx in range(tx0, tx1 + 1):
                if row[tx] != BUSH:
                    continue
                img = full
                cx, cy = (tx + 0.5) * TILE, (ty + 0.5) * TILE
                for fx, fy in fade_points:
                    if (cx - fx) ** 2 + (cy - fy) ** 2 < fr2:
                        img = faded
                        break
                surf.blit(img, (tx * TILE - cam_x - 6, ty * TILE - cam_y - 14))


# ---------- βοηθητικά σχεδίασης ----------
def _lighter(c, f=1.2):
    return tuple(min(255, int(v * f)) for v in c)


def _tint(surf, rect, rgba):
    s = pygame.Surface((rect[2], rect[3]), pygame.SRCALPHA)
    s.fill(rgba)
    surf.blit(s, (rect[0], rect[1]))


def _draw_crate(surf, x, y, theme):
    c, d = theme["crate"], theme["crate_dark"]
    surf.fill(d, (x + 2, y + 2, TILE - 4, TILE - 4))
    top = pygame.Rect(x + 2, y - 8, TILE - 4, TILE - 4)
    surf.fill(c, top)
    pygame.draw.rect(surf, d, top, 4)
    pygame.draw.line(surf, d, top.topleft, top.bottomright, 4)
    pygame.draw.line(surf, d, top.topright, top.bottomleft, 4)


_BUSH_CACHE = {}
_CUSTOM_BUSH = []


def _custom_bush():
    img = images.scaled("tiles/bush.png", TILE + 12, TILE + 18)
    if img is None:
        return None
    if not _CUSTOM_BUSH or _CUSTOM_BUSH[0] is not img:
        faded = img.copy()
        faded.set_alpha(105)
        _CUSTOM_BUSH[:] = [img, faded]
    return _CUSTOM_BUSH


def _bush_tiles(theme):
    key = theme["name"]
    if key not in _BUSH_CACHE:
        s = pygame.Surface((TILE + 12, TILE + 18), pygame.SRCALPHA)
        dark, light = theme["bush_dark"], theme["bush"]
        for cx, cy, r in ((18, 30, 18), (46, 26, 19), (32, 18, 18), (20, 52, 17),
                          (50, 50, 18), (36, 40, 20)):
            pygame.draw.circle(s, dark, (cx + 2, cy + 4), r)
        for cx, cy, r in ((18, 28, 15), (46, 24, 16), (32, 16, 15), (20, 50, 14),
                          (50, 48, 15), (36, 38, 17)):
            pygame.draw.circle(s, light, (cx, cy), r)
            pygame.draw.circle(s, _lighter(light, 1.25), (cx - 4, cy - 5), r // 3)
        faded = s.copy()
        faded.set_alpha(105)
        _BUSH_CACHE[key] = (s, faded)
    return _BUSH_CACHE[key]
