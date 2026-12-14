"""Επεξεργαστής πιστών (Map Editor): φτιάχνεις δικές σου πίστες με πληκτρολόγιο ή controller.

Οι πίστες αποθηκεύονται στο my_maps/ (δίπλα στο παιχνίδι / στο .exe) και εμφανίζονται
μόνες τους στην επιλογή πίστας («Mode & Πίστα»).

Πληκτρολόγιο:  βελάκια/WASD κέρσορας · Space/Enter βάψιμο (κράτα & κινήσου) · Delete/Backspace σβήσιμο
               Q/E ή 1-9 πλακάκι · B πινέλο · M συμμετρία · Z αναίρεση · Esc μενού
Controller:    D-pad/L-stick κέρσορας · X βάψιμο (κράτα & κινήσου) · Τετράγωνο σβήσιμο
               L1/R1 πλακάκι · Create πινέλο · Τρίγωνο συμμετρία · O αναίρεση · Options μενού
"""
import json
import math
import os
from collections import deque

import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW, THEMES, THEME_KEYS, MODES, MODE_ORDER
from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK, MENU_BACK
from tilemap import BLOCKS_MOVE
import controls
import maps as maps_mod
import ui

# ---------------- πλακάκια ----------------
COMMON_TILES = [
    (".", "Έδαφος"),
    ("X", "Ατσάλι (δεν σπάει)"),
    ("#", "Τοίχος (σπάει με super)"),
    ("C", "Κουτί (σπάει με super)"),
    ("*", "Θάμνος (κρύβει)"),
    ("~", "Νερό (δεν περνάς)"),
]
MODE_TILES = {
    "last_stand": [("S", "Εκκίνηση παίκτη")],
    "duel": [("1", "Εκκίνηση μπλε"), ("2", "Εκκίνηση κόκκινου")],
    "crystal_rush": [("1", "Εκκίνηση μπλε"), ("2", "Εκκίνηση κόκκινων"), ("M", "Ορυχείο διαμαντιών")],
    "arena_ball": [("1", "Εκκίνηση μπλε"), ("2", "Εκκίνηση κόκκινων"), ("O", "Μπάλα"),
                   ("Y", "Τέρμα μπλε (εδώ σκοράρουν οι κόκκινοι)"),
                   ("Z", "Τέρμα κόκκινων (εδώ σκοράρουν οι μπλε)")],
}
UNIQUE = {"M", "O"}                      # μόνο ένα σε κάθε πίστα
TEAM_SWAP = {"1": "2", "2": "1", "Y": "Z", "Z": "Y"}
WALKABLE_MARKS = set("S12MOYZ")

SIZES = {
    "last_stand": [("Μεγάλη", 40, 40), ("Μεσαία", 32, 32), ("Μικρή", 26, 26)],
    "duel": [("Κανονική", 21, 15), ("Μεγαλύτερη", 25, 19)],
    "crystal_rush": [("Κανονική", 21, 33), ("Φαρδιά", 27, 33)],
    "arena_ball": [("Κανονική", 21, 33), ("Φαρδιά", 27, 33)],
}

# συμμετρία: (όνομα, καθρέφτης αριστερά-δεξιά, καθρέφτης πάνω-κάτω, περιστροφή 180°)
SYMMETRY = [
    ("Καμία", ()),
    ("Καθρέφτης αριστερά-δεξιά", ("h",)),
    ("Καθρέφτης πάνω-κάτω", ("v",)),
    ("Περιστροφή 180°", ("r",)),
    ("4 γωνίες", ("h", "v", "r")),
]

MARK_COLORS = {"S": (255, 255, 255), "1": (70, 140, 255), "2": (255, 80, 80),
               "M": (190, 100, 255), "O": (255, 255, 255), "Y": (70, 140, 255), "Z": (255, 80, 80)}

VIEW = pygame.Rect(16, 64, 960, 640)      # περιοχή πλέγματος
PANEL_X = 992


def tiles_for(mode):
    return COMMON_TILES + MODE_TILES.get(mode, [])


def safe_filename(name):
    out = "".join(ch if (ch.isalnum() or ch in "-_ ") else "" for ch in name).strip().replace(" ", "_")
    return out[:40] or "pista"


# ---------------- έλεγχος εγκυρότητας ----------------
def requirements(rows, mode):
    """Λίστα (περιγραφή, ΟΚ;) – τι χρειάζεται η πίστα για να παιχτεί σε αυτό το mode."""
    count = {}
    for row in rows:
        for ch in row:
            count[ch] = count.get(ch, 0) + 1
    c = lambda ch: count.get(ch, 0)
    req = []
    if mode == "last_stand":
        req.append((f"Εκκινήσεις S: {c('S')}/8", c("S") >= 8))
    elif mode == "duel":
        req.append((f"Εκκίνηση μπλε: {c('1')}/1", c("1") >= 1))
        req.append((f"Εκκίνηση κόκκινου: {c('2')}/1", c("2") >= 1))
    else:
        req.append((f"Εκκινήσεις μπλε: {c('1')}/3", c("1") >= 3))
        req.append((f"Εκκινήσεις κόκκινων: {c('2')}/3", c("2") >= 3))
    if mode == "crystal_rush":
        req.append((f"Ορυχείο διαμαντιών: {c('M')}/1", c("M") == 1))
    if mode == "arena_ball":
        req.append((f"Μπάλα: {c('O')}/1", c("O") == 1))
        req.append((f"Τέρμα μπλε (Y): {c('Y')}", c("Y") >= 1))
        req.append((f"Τέρμα κόκκινων (Z): {c('Z')}", c("Z") >= 1))
    req.append(("Όλοι φτάνουν παντού", connected(rows)))
    return req


def connected(rows):
    """Μπορούν όλες οι εκκινήσεις/στόχοι να φτάσουν ο ένας στον άλλον περπατώντας;"""
    h, w = len(rows), max(len(r) for r in rows)
    grid = [r.ljust(w, ".") for r in rows]
    points = [(x, y) for y in range(h) for x in range(w) if grid[y][x] in WALKABLE_MARKS]
    if not points:
        return False

    def free(x, y):
        return 0 <= x < w and 0 <= y < h and grid[y][x] not in BLOCKS_MOVE

    seen = {points[0]}
    q = deque([points[0]])
    while q:
        x, y = q.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in seen and free(nx, ny):
                seen.add((nx, ny))
                q.append((nx, ny))
    return all(p in seen for p in points)


def problems(rows, mode):
    return [label for label, ok in requirements(rows, mode) if not ok]


# ---------------- καινούργια πίστα ----------------
def blank_rows(mode, w, h):
    g = [["X" if x in (0, w - 1) or y in (0, h - 1) else "." for x in range(w)] for y in range(h)]
    cx, cy = w // 2, h // 2
    if mode == "last_stand":
        r = min(w, h) * 0.36
        for i in range(8):
            a = i * math.pi / 4
            g[int(round(cy + math.sin(a) * r))][int(round(cx + math.cos(a) * r))] = "S"
    elif mode == "duel":
        g[2][cx] = "2"
        g[h - 3][cx] = "1"
    else:
        for dx in (-6, 0, 6):
            g[4][cx + dx] = "2"
            g[h - 5][cx + dx] = "1"
        if mode == "crystal_rush":
            g[cy][cx] = "M"
        else:
            g[cy][cx] = "O"
            for x in range(1, w - 1):
                g[1][x] = "Z" if abs(x - cx) <= 2 else "X"
                g[h - 2][x] = "Y" if abs(x - cx) <= 2 else "X"
    return ["".join(r) for r in g]


# =====================================================================
#   Αρχική οθόνη editor: νέα πίστα / οι πίστες μου / αντίγραφο έτοιμης
# =====================================================================
class EditorHomeScene:
    def __init__(self, app, sel=0):
        self.app = app
        self.state = "list"            # list | mode | size | copy
        self.sel = sel
        self.mode = MODE_ORDER[0]
        self.delete_armed = 0.0
        self.msg = None
        self.time = 0.0
        self.refresh()

    def refresh(self):
        all_maps = maps_mod.load_all_maps()
        self.mine = [m for m in all_maps if m.custom]
        self.builtin = [m for m in all_maps if not m.custom]
        self.sel = min(self.sel, len(self.options()) - 1)

    def options(self):
        if self.state == "list":
            return ([("new", "+  Νέα πίστα"), ("copy", "+  Αντίγραφο έτοιμης πίστας")]
                    + [("map", m) for m in self.mine])
        if self.state == "mode":
            return [("mode", k) for k in MODE_ORDER]
        if self.state == "size":
            return [("size", s) for s in SIZES[self.mode]]
        return [("map", m) for m in self.builtin]

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        opts = self.options()
        if e.key in MENU_UP:
            self.sel = (self.sel - 1) % len(opts)
        elif e.key in MENU_DOWN:
            self.sel = (self.sel + 1) % len(opts)
        elif e.key in MENU_OK:
            self.choose(opts[self.sel])
        elif e.key in (pygame.K_t, pygame.K_DELETE) and self.state == "list":
            kind, val = opts[self.sel]
            if kind == "map":
                if self.delete_armed > 0:
                    try:
                        os.remove(val.path)
                        self.msg = (f"Η πίστα «{val.name}» διαγράφηκε", 2.5)
                    except OSError as err:
                        self.msg = (f"Δεν διαγράφηκε: {err}", 3.0)
                    self.delete_armed = 0.0
                    self.app._maps = None
                    self.refresh()
                else:
                    self.delete_armed = 3.0
            return
        elif e.key in MENU_BACK:
            if self.state == "list":
                self.app.open_main_menu()
            else:
                self.sel = {"mode": 0, "size": MODE_ORDER.index(self.mode), "copy": 1}[self.state]
                self.state = "mode" if self.state == "size" else "list"
        self.delete_armed = 0.0

    def choose(self, opt):
        kind, val = opt
        if kind == "new":
            self.state, self.sel = "mode", 0
        elif kind == "copy":
            self.state, self.sel = "copy", 0
        elif kind == "mode":
            self.mode, self.state, self.sel = val, "size", 0
        elif kind == "size":
            _, w, h = val
            n = len(self.mine) + 1
            self.app.scene = EditorScene(self.app, f"Η πίστα μου {n}", self.mode,
                                         THEME_KEYS[n % len(THEME_KEYS)], blank_rows(self.mode, w, h))
        elif kind == "map":
            if self.state == "copy":
                self.app.scene = EditorScene(self.app, f"{val.name} (δική μου)"[:24], val.mode, val.theme,
                                             list(val.rows))
            else:
                self.app.scene = EditorScene(self.app, val.name, val.mode, val.theme, list(val.rows),
                                             path=val.path)

    def update(self, dt):
        self.time += dt
        self.delete_armed = max(0.0, self.delete_armed - dt)
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt)
            if self.msg[1] <= 0:
                self.msg = None

    def draw(self, screen):
        ui.gradient(screen, (40, 46, 90), (12, 14, 30))
        titles = {"list": "ΕΠΕΞΕΡΓΑΣΤΗΣ ΠΙΣΤΩΝ", "mode": "Νέα πίστα: διάλεξε mode",
                  "size": f"Νέα πίστα ({MODES[self.mode][0]}): μέγεθος", "copy": "Αντίγραφο έτοιμης πίστας"}
        ui.text(screen, titles[self.state], (40, 26), 36, WHITE, shadow=True, bold=True)
        opts = self.options()
        top = max(0, min(self.sel - 5, len(opts) - 11))
        x, w = 40, 560
        for i in range(top, min(len(opts), top + 11)):
            kind, val = opts[i]
            y = 96 + (i - top) * 54
            sel = i == self.sel
            rect = pygame.Rect(x, y, w, 46)
            col = (76, 90, 160) if sel else (40, 46, 84)
            if sel and kind == "map" and self.state == "list" and self.delete_armed > 0:
                col = (150, 50, 50)
            ui.panel(screen, rect, col, WHITE if sel else (80, 90, 140), width=3 if sel else 2)
            if kind == "map":
                ui.text(screen, val.name, (x + 16, y + 11), 21, WHITE, bold=True)
                ui.text(screen, f"{MODES[val.mode][0]}  {val.size[0]}x{val.size[1]}", (rect.right - 14, y + 13),
                        17, MODES[val.mode][1], right=True, bold=True)
            elif kind == "mode":
                ui.text(screen, MODES[val][0], (x + 16, y + 10), 22, MODES[val][1], bold=True)
            elif kind == "size":
                ui.text(screen, f"{val[0]}  ({val[1]}x{val[2]})", (x + 16, y + 10), 22, WHITE, bold=True)
            else:
                ui.text(screen, val, (x + 16, y + 10), 22, YELLOW, bold=True)
        if top > 0:
            ui.arrow(screen, (x + w / 2, 84), "up")
        if top + 11 < len(opts):
            ui.arrow(screen, (x + w / 2, 96 + 11 * 54), "down")
        # δεξιά: προεπισκόπηση / περιγραφή
        kind, val = opts[self.sel]
        px = 650
        if kind == "map":
            prev = val.preview(val.theme, 560, 470)
            screen.blit(prev, (px + (580 - prev.get_width()) // 2, 96))
            if self.state == "list":
                ui.text(screen, "Αποθηκευμένη στο my_maps/", (px + 290, 590), 17, (200, 200, 220), center=True)
        elif kind == "mode":
            from settings import MODE_DESC
            ui.text(screen, MODES[val][0], (px, 110), 30, MODES[val][1], bold=True, shadow=True)
            ui.wrap(screen, MODE_DESC.get(val, ""), (px, 160), 560, 20, (220, 220, 235))
            need = {"last_stand": "Χρειάζεται: 8 εκκινήσεις S",
                    "duel": "Χρειάζεται: 1 μπλε + 1 κόκκινη εκκίνηση",
                    "crystal_rush": "Χρειάζεται: 3+3 εκκινήσεις και 1 ορυχείο",
                    "arena_ball": "Χρειάζεται: 3+3 εκκινήσεις, 1 μπάλα, 2 τέρματα"}[val]
            ui.text(screen, need, (px, 300), 19, YELLOW, bold=True)
            ui.text(screen, "(η νέα πίστα τα έχει ήδη – μπορείς να τα μετακινήσεις)", (px, 330), 17,
                    (190, 190, 210))
        elif kind == "size":
            prev = maps_mod.render_preview(blank_rows(self.mode, val[1], val[2]), THEMES["meadow"], 560, 470)
            screen.blit(prev, (px + (580 - prev.get_width()) // 2, 96))
        else:
            ui.wrap(screen, "Φτιάξε μια καινούργια πίστα από την αρχή ή ξεκίνα από αντίγραφο μιας έτοιμης. "
                            "Ό,τι αποθηκεύσεις εμφανίζεται στο «Mode & Πίστα».", (px, 110), 560, 20,
                    (220, 220, 235))
            ui.text(screen, f"Οι πίστες μου: {len(self.mine)}", (px, 220), 22, YELLOW, bold=True)
        pad = controls.has_controller()
        if self.state == "list":
            hint = ("X: άνοιγμα   Τετράγωνο: διαγραφή (2 φορές)   O: πίσω" if pad
                    else "Enter: άνοιγμα   Delete/T: διαγραφή (2 φορές)   Esc: πίσω")
        else:
            hint = "X: επιλογή   O: πίσω" if pad else "Enter: επιλογή   Esc: πίσω"
        ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 26), 17, (210, 210, 220), center=True, shadow=True)
        if self.delete_armed > 0:
            ui.toast(screen, "Πάτα ξανά για ΔΙΑΓΡΑΦΗ της πίστας", (255, 140, 140), y=SCREEN_H - 70)
        elif self.msg:
            ui.toast(screen, self.msg[0], YELLOW, y=SCREEN_H - 70)


# =====================================================================
#   Ο επεξεργαστής
# =====================================================================
class EditorScene:
    MENU = ["resume", "save", "test", "name", "theme", "symmetry", "clear", "exit"]

    @property
    def ui_sounds(self):
        return self.menu_open

    def __init__(self, app, name, mode, theme, rows, path=None):
        self.app = app
        self.name = name
        self.mode = mode
        self.theme = theme if theme in THEMES else "meadow"
        self.path = path
        self.w = max(len(r) for r in rows)
        self.h = len(rows)
        self.grid = [list(r.ljust(self.w, ".")) for r in rows]
        self.tiles = tiles_for(mode)
        self.tile_i = 1
        self.brush = 1
        self.sym = 3 if mode != "last_stand" else 4
        self.cx, self.cy = self.w // 2, self.h // 2
        self.undo_stack = []
        self.stroke = None          # "paint" | "erase" όσο κρατάς πατημένο
        self.dirty = path is None
        self.menu_open = False
        self.menu_sel = 0
        self.exit_armed = 0.0
        self.msg = None
        self.time = 0.0
        self.kb_hold = None         # επανάληψη κίνησης όταν κρατάς βελάκι στο πληκτρολόγιο
        self.ts = max(12, min(40, VIEW.w // self.w, VIEW.h // self.h))

    # ---------- δεδομένα ----------
    def rows(self):
        return ["".join(r) for r in self.grid]

    def say(self, text, secs=2.5, color=YELLOW):
        self.msg = (text, secs, color)

    def push_undo(self):
        self.undo_stack.append(self.rows())
        if len(self.undo_stack) > 80:
            self.undo_stack.pop(0)

    def undo(self):
        if not self.undo_stack:
            self.say("Δεν υπάρχει κάτι για αναίρεση")
            return
        self.grid = [list(r) for r in self.undo_stack.pop()]
        self.dirty = True

    def mirrored(self, x, y):
        """Οι θέσεις (x, y, αλλαγή ομάδας;) που βάφονται μαζί λόγω συμμετρίας."""
        out = [(x, y, False)]
        for t in SYMMETRY[self.sym][1]:
            if t == "h":
                out.append((self.w - 1 - x, y, False))
            elif t == "v":
                out.append((x, self.h - 1 - y, True))
            elif t == "r":
                out.append((self.w - 1 - x, self.h - 1 - y, True))
        return out

    def set_cell(self, x, y, ch):
        if not (1 <= x < self.w - 1 and 1 <= y < self.h - 1):
            return                   # το περίγραμμα μένει πάντα ατσάλι
        if self.grid[y][x] != ch:
            self.grid[y][x] = ch
            self.dirty = True

    def paint(self, ch):
        if ch in UNIQUE:             # π.χ. μόνο ένα ορυχείο: σβήσε το παλιό
            for row in self.grid:
                for i, c in enumerate(row):
                    if c == ch:
                        row[i] = "."
            self.set_cell(self.cx, self.cy, ch)
            return
        r = self.brush // 2
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                for x, y, swap in self.mirrored(self.cx + dx, self.cy + dy):
                    self.set_cell(x, y, TEAM_SWAP.get(ch, ch) if swap else ch)

    def apply_stroke(self):
        if self.stroke == "paint":
            self.paint(self.tiles[self.tile_i][0])
        elif self.stroke == "erase":
            self.paint(".")

    def begin_stroke(self, kind):
        if self.stroke != kind:
            self.push_undo()
            self.stroke = kind
        self.apply_stroke()

    def held(self, kind):
        keys = pygame.key.get_pressed()
        if kind == "paint":
            return keys[pygame.K_SPACE] or keys[pygame.K_RETURN] or controls.button_held("confirm")
        return keys[pygame.K_DELETE] or keys[pygame.K_BACKSPACE] or controls.button_held("extra2")

    def move(self, dx, dy):
        self.cx = max(1, min(self.w - 2, self.cx + dx))
        self.cy = max(1, min(self.h - 2, self.cy + dy))
        if self.stroke and self.held(self.stroke):
            self.apply_stroke()

    # ---------- αποθήκευση / δοκιμή ----------
    def save(self):
        bad = problems(self.rows(), self.mode)
        if bad:
            self.say("Δεν αποθηκεύτηκε – λείπει: " + ", ".join(bad), 4.5, (255, 140, 140))
            return False
        os.makedirs(maps_mod.CUSTOM_DIR, exist_ok=True)
        if self.path is None:
            base = os.path.join(maps_mod.CUSTOM_DIR, safe_filename(self.name))
            path, n = base + ".json", 2
            while os.path.exists(path):
                path, n = f"{base}_{n}.json", n + 1
            self.path = path
        data = {"name": self.name, "mode": self.mode, "theme": self.theme, "rows": self.rows()}
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError as err:
            self.say(f"Σφάλμα αποθήκευσης: {err}", 4.0, (255, 140, 140))
            return False
        self.dirty = False
        self.app._maps = None            # να ξαναφορτωθούν οι πίστες
        self.say("Αποθηκεύτηκε! Θα τη βρεις στο «Mode & Πίστα»", 3.0, (130, 255, 150))
        return True

    def test_play(self):
        bad = problems(self.rows(), self.mode)
        if bad:
            self.say("Για δοκιμή λείπει: " + ", ".join(bad), 4.5, (255, 140, 140))
            return
        from match import solo_config
        info = maps_mod.MapInfo({"name": self.name, "mode": self.mode, "theme": self.theme,
                                 "rows": self.rows()}, self.path, True)
        a = self.app
        cid = a.selected_char
        cfg = solo_config(self.mode, info, cid, my_name=a.profile.name,
                          difficulty=a.prefs.get("bot_difficulty", "normal"), power=a.profile.power_of(cid))
        cfg.practice = True
        cfg.on_exit = self.back_from_test
        self.menu_open = False
        a.start_config(cfg)

    def back_from_test(self):
        self.app.scene = self
        self.say("Πίσω στον editor")

    def rename(self):
        from osk import TextInputScene

        def done(value):
            if value:
                self.name = value
                self.dirty = True
            self.app.scene = self
        self.app.scene = TextInputScene(self.app, "Όνομα πίστας", self.name, done, max_len=24)

    def leave(self):
        self.app.scene = EditorHomeScene(self.app)

    # ---------- γεγονότα ----------
    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        if self.menu_open:
            self.menu_event(e)
            return
        pad = controls.from_pad(e)
        k = e.key
        moves = {pygame.K_UP: (0, -1), pygame.K_w: (0, -1), pygame.K_DOWN: (0, 1), pygame.K_s: (0, 1),
                 pygame.K_LEFT: (-1, 0), pygame.K_a: (-1, 0), pygame.K_RIGHT: (1, 0), pygame.K_d: (1, 0)}
        if k in moves:
            self.move(*moves[k])
            if not pad:
                self.kb_hold = [k, moves[k], 0.25]
        elif k in MENU_OK:
            self.begin_stroke("paint")
        elif (pad and k == pygame.K_t) or (not pad and k in (pygame.K_DELETE, pygame.K_BACKSPACE, pygame.K_x)):
            self.begin_stroke("erase")
        elif (pad and k == pygame.K_BACKSPACE) or (not pad and k == pygame.K_z):
            self.undo()
        elif k in (pygame.K_q, pygame.K_e):
            self.tile_i = (self.tile_i + (1 if k == pygame.K_e else -1)) % len(self.tiles)
        elif not pad and pygame.K_1 <= k <= pygame.K_9:
            i = k - pygame.K_1
            if i < len(self.tiles):
                self.tile_i = i
        elif not pad and k == pygame.K_0 and len(self.tiles) >= 10:
            self.tile_i = 9
        elif k == pygame.K_b:
            self.brush = 3 if self.brush == 1 else 1
            self.say(f"Πινέλο: {self.brush}x{self.brush}", 1.5)
        elif k in (pygame.K_TAB, pygame.K_m):
            self.sym = (self.sym + 1) % len(SYMMETRY)
            self.say(f"Συμμετρία: {SYMMETRY[self.sym][0]}", 1.5)
        elif k == pygame.K_F5:
            self.test_play()
        elif k == pygame.K_ESCAPE:
            self.menu_open, self.menu_sel = True, 0
            self.exit_armed = 0.0

    def menu_event(self, e):
        k = e.key
        item = self.MENU[self.menu_sel]
        if k in MENU_UP:
            self.menu_sel = (self.menu_sel - 1) % len(self.MENU)
        elif k in MENU_DOWN:
            self.menu_sel = (self.menu_sel + 1) % len(self.MENU)
        elif k in MENU_LEFT or k in MENU_RIGHT:
            step = -1 if k in MENU_LEFT else 1
            if item == "theme":
                self.theme = THEME_KEYS[(THEME_KEYS.index(self.theme) + step) % len(THEME_KEYS)]
                self.dirty = True
            elif item == "symmetry":
                self.sym = (self.sym + step) % len(SYMMETRY)
        elif k in MENU_OK:
            if item == "resume":
                self.menu_open = False
            elif item == "save":
                if self.save():
                    self.menu_open = False
            elif item == "test":
                self.test_play()
            elif item == "name":
                self.rename()
            elif item == "theme":
                self.theme = THEME_KEYS[(THEME_KEYS.index(self.theme) + 1) % len(THEME_KEYS)]
                self.dirty = True
            elif item == "symmetry":
                self.sym = (self.sym + 1) % len(SYMMETRY)
            elif item == "clear":
                self.push_undo()
                self.grid = [list(r) for r in blank_rows(self.mode, self.w, self.h)]
                self.dirty = True
                self.menu_open = False
                self.say("Η πίστα καθάρισε (O / Z για αναίρεση)")
            elif item == "exit":
                if not self.dirty or self.exit_armed > 0:
                    self.leave()
                    return
                self.exit_armed = 3.0
                return
        elif k in MENU_BACK:
            self.menu_open = False
        if item != "exit":
            self.exit_armed = 0.0

    def update(self, dt):
        self.time += dt
        self.exit_armed = max(0.0, self.exit_armed - dt)
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt, self.msg[2])
            if self.msg[1] <= 0:
                self.msg = None
        if self.stroke and not self.held(self.stroke):
            self.stroke = None
        if self.kb_hold:
            key, (dx, dy), t = self.kb_hold
            if not pygame.key.get_pressed()[key]:
                self.kb_hold = None
            else:
                t -= dt
                if t <= 0:
                    t = 0.055
                    self.move(dx, dy)
                self.kb_hold[2] = t

    # ---------- σχεδίαση ----------
    def origin(self):
        ts = self.ts
        mw, mh = self.w * ts, self.h * ts
        ox = VIEW.x + (VIEW.w - mw) // 2 if mw <= VIEW.w else VIEW.x - max(
            0, min(mw - VIEW.w, self.cx * ts - VIEW.w // 2))
        oy = VIEW.y + (VIEW.h - mh) // 2 if mh <= VIEW.h else VIEW.y - max(
            0, min(mh - VIEW.h, self.cy * ts - VIEW.h // 2))
        return ox, oy

    def draw_tile(self, screen, ch, rect, th):
        ts = rect.w
        if ch in "XC#":
            col = maps_mod.tile_color(ch, th)
            pygame.draw.rect(screen, col, rect)
            pygame.draw.rect(screen, tuple(max(0, v - 50) for v in col), rect, max(1, ts // 10))
            if ch == "C":
                pygame.draw.line(screen, tuple(max(0, v - 60) for v in col), rect.topleft, rect.bottomright, 2)
                pygame.draw.line(screen, tuple(max(0, v - 60) for v in col), rect.topright, rect.bottomleft, 2)
        elif ch == "*":
            pygame.draw.rect(screen, th["bush_dark"], rect)
            pygame.draw.circle(screen, th["bush"], rect.center, ts // 2)
        elif ch == "~":
            pygame.draw.rect(screen, th["water"], rect)
            pygame.draw.line(screen, th["water_light"], (rect.x + 3, rect.centery),
                             (rect.right - 3, rect.centery), max(1, ts // 12))
        elif ch in "YZ":
            col = MARK_COLORS[ch]
            pygame.draw.rect(screen, tuple(v // 2 + 40 for v in col), rect)
            pygame.draw.rect(screen, col, rect, max(1, ts // 8))
        elif ch in MARK_COLORS:
            col = MARK_COLORS[ch]
            pygame.draw.circle(screen, (20, 20, 30), rect.center, ts // 2 - 1)
            pygame.draw.circle(screen, col, rect.center, ts // 2 - 3)
            if ts >= 16:
                ui.text(screen, ch, rect.center, max(10, ts // 2 + 2), (20, 20, 30), center=True, bold=True)

    def draw(self, screen):
        th = THEMES[self.theme]
        screen.fill((14, 16, 30))
        ts = self.ts
        ox, oy = self.origin()
        screen.set_clip(VIEW)
        for y in range(self.h):
            for x in range(self.w):
                rect = pygame.Rect(ox + x * ts, oy + y * ts, ts, ts)
                if not rect.colliderect(VIEW):
                    continue
                pygame.draw.rect(screen, th["ground_a"] if (x + y) % 2 else th["ground_b"], rect)
                ch = self.grid[y][x]
                if ch != ".":
                    self.draw_tile(screen, ch, rect, th)
        # βοηθητικές γραμμές συμμετρίας
        axes = SYMMETRY[self.sym][1]
        if "h" in axes or "r" in axes:
            mx = ox + self.w * ts // 2
            pygame.draw.line(screen, (255, 255, 255), (mx, oy), (mx, oy + self.h * ts), 1)
        if "v" in axes or "r" in axes:
            my = oy + self.h * ts // 2
            pygame.draw.line(screen, (255, 255, 255), (ox, my), (ox + self.w * ts, my), 1)
        # κέρσορας (και οι "καθρέφτες" του)
        unique = self.tiles[self.tile_i][0] in UNIQUE
        r = 0 if unique else self.brush // 2
        pulse = 150 + int(100 * abs(math.sin(self.time * 4)))
        spots = self.mirrored(self.cx, self.cy)[:1 if unique else None]
        for i, (x, y, _) in enumerate(spots):
            rect = pygame.Rect(ox + (x - r) * ts, oy + (y - r) * ts, ts * (2 * r + 1), ts * (2 * r + 1))
            if i == 0:
                pygame.draw.rect(screen, (255, 230, 80), rect, 3)
            else:
                pygame.draw.rect(screen, (pulse, pulse, pulse), rect, 1)
        screen.set_clip(None)
        pygame.draw.rect(screen, (90, 98, 150), VIEW.inflate(4, 4), 2)
        # πάνω μπάρα
        ui.text(screen, self.name + (" *" if self.dirty else ""), (16, 16), 26, WHITE, shadow=True, bold=True)
        ui.text(screen, f"{MODES[self.mode][0]}  •  {self.w}x{self.h}  •  {th['name']}", (VIEW.right, 22), 18,
                MODES[self.mode][1], right=True, bold=True)
        self.draw_panel(screen)
        if self.menu_open:
            self.draw_menu(screen)
        if self.msg:
            ui.toast(screen, self.msg[0], self.msg[2], y=SCREEN_H - 40)

    def draw_panel(self, screen):
        th = THEMES[self.theme]
        x = PANEL_X
        ui.text(screen, "ΠΛΑΚΑΚΙΑ", (x, 16), 20, YELLOW, bold=True)
        y = 48
        for i, (ch, label) in enumerate(self.tiles):
            sel = i == self.tile_i
            rect = pygame.Rect(x, y, SCREEN_W - x - 12, 30)
            if sel:
                pygame.draw.rect(screen, (70, 84, 150), rect, border_radius=6)
                pygame.draw.rect(screen, YELLOW, rect, 2, border_radius=6)
            sw = pygame.Rect(x + 6, y + 3, 24, 24)
            pygame.draw.rect(screen, th["ground_a"], sw)
            if ch != ".":
                self.draw_tile(screen, ch, sw, th)
            num = str(i + 1) if i < 9 else ("0" if i == 9 else "")
            ui.text(screen, num, (x + 40, y + 6), 14, (170, 170, 190))
            short = label.split(" (")[0]
            ui.text(screen, short, (x + 54, y + 5), 16, WHITE if sel else (200, 200, 215), bold=sel)
            y += 32
        desc = self.tiles[self.tile_i][1]
        y += 4
        y += ui.wrap(screen, desc, (x, y), SCREEN_W - x - 14, 15, (230, 220, 160))
        y += 10
        ui.text(screen, f"Πινέλο: {self.brush}x{self.brush}", (x, y), 16, WHITE)
        ui.text(screen, f"Συμμετρία: {SYMMETRY[self.sym][0]}", (x, y + 22), 16, WHITE)
        y += 54
        ui.text(screen, "ΕΛΕΓΧΟΣ", (x, y), 18, YELLOW, bold=True)
        y += 24
        for label, ok in requirements(self.rows(), self.mode):
            col = (120, 235, 130) if ok else (255, 130, 130)
            pygame.draw.circle(screen, col, (x + 6, y + 10), 5)
            ui.text(screen, label, (x + 16, y), 15, col, bold=True)
            y += 20
        pad = controls.has_controller()
        if pad:
            lines = ["X: βάψε (κράτα & κινήσου)", "Τετρ.: σβήσε   O: αναίρεση", "L1/R1: πλακάκι",
                     "Create: πινέλο   Τρίγ.: συμμ.", "Options: μενού / αποθήκευση"]
        else:
            lines = ["Space: βάψε (κράτα & κινήσου)", "Delete: σβήσε   Z: αναίρεση", "Q/E ή 1-9: πλακάκι",
                     "B: πινέλο   M: συμμετρία", "F5: δοκιμή   Esc: μενού"]
        y = SCREEN_H - 20 - len(lines) * 19
        for ln in lines:
            ui.text(screen, ln, (x, y), 14, (190, 190, 210))
            y += 19

    def draw_menu(self, screen):
        ui.dim(screen, 160)
        box = pygame.Rect(0, 0, 520, 80 + len(self.MENU) * 50)
        box.center = (SCREEN_W // 2, SCREEN_H // 2)
        ui.panel(screen, box, (26, 28, 52), YELLOW, width=3)
        ui.text(screen, "ΜΕΝΟΥ EDITOR", (box.centerx, box.y + 30), 26, WHITE, center=True, bold=True)
        labels = {
            "resume": "Συνέχεια",
            "save": "Αποθήκευση",
            "test": "Δοκιμή: παίξε την πίστα",
            "name": f"Όνομα: {self.name}",
            "theme": f"Θέμα: {THEMES[self.theme]['name']}",
            "symmetry": f"Συμμετρία: {SYMMETRY[self.sym][0]}",
            "clear": "Καθάρισμα πίστας",
            "exit": "Πάτα ξανά: έξοδος ΧΩΡΙΣ αποθήκευση" if self.exit_armed > 0 else "Έξοδος",
        }
        for i, item in enumerate(self.MENU):
            y = box.y + 62 + i * 50
            rect = pygame.Rect(box.x + 24, y, box.w - 48, 42)
            sel = i == self.menu_sel
            col = (76, 90, 160) if sel else (40, 46, 84)
            if sel and item == "exit" and self.exit_armed > 0:
                col = (150, 50, 50)
            pygame.draw.rect(screen, col, rect, border_radius=8)
            txt = labels[item]
            if sel and item in ("theme", "symmetry"):
                txt = f"<  {txt}  >"
            ui.text(screen, txt, rect.center, 20, WHITE, center=True, bold=sel)
