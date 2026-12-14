"""Πληκτρολόγιο οθόνης: γράφεις κείμενο με το controller (ή κανονικά με το πληκτρολόγιο).

Controller: D-pad = επιλογή πλήκτρου, X = πάτα, Τετράγωνο = σβήσιμο, L1/R1 = αλλαγή γραμμάτων,
            Options = ακύρωση.   Πληκτρολόγιο: γράφεις κανονικά, Enter = τέλος, Esc = ακύρωση.
"""
import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW
from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK
import controls
import ui

PAGES = {
    "text": [
        ("ABC", ["ABCDEFGHIJ", "KLMNOPQRST", "UVWXYZ0123", "456789-_.!"]),
        ("abc", ["abcdefghij", "klmnopqrst", "uvwxyz0123", "456789-_.!"]),
        ("ΑΒΓ", ["ΑΒΓΔΕΖΗΘΙΚ", "ΛΜΝΞΟΠΡΣΤΥ", "ΦΧΨΩ012345", "6789-_.!  "]),
        ("αβγ", ["αβγδεζηθικ", "λμνξοπρστυ", "φχψωάέήίόύ", "ώςϊϋ-_.!  "]),
    ],
    "ip": [("123", ["123", "456", "789", ".0 "])],
}
SPECIAL = ["ΣΒΗΣΙΜΟ", "ΚΕΝΟ", "ΑΛΛΑΓΗ", "ΤΕΛΟΣ"]


class TextInputScene:
    def __init__(self, app, title, initial, on_done, max_len=16, kind="text", allowed=None):
        """on_done(κείμενο) όταν τελειώσεις, on_done(None) αν ακυρώσεις."""
        self.app = app
        self.title = title
        self.text = initial or ""
        self.on_done = on_done
        self.max_len = max_len
        self.kind = kind
        self.pages = PAGES[kind]
        self.page = 0
        self.row, self.col = 0, 0
        self.allowed = allowed          # σύνολο επιτρεπτών χαρακτήρων (π.χ. για IP)
        self.time = 0.0

    # ---------- βοηθητικά ----------
    def grid(self):
        rows = [list(r) for r in self.pages[self.page][1]]
        specials = SPECIAL if len(self.pages) > 1 else [s for s in SPECIAL if s != "ΑΛΛΑΓΗ"]
        return rows + [specials]

    def type_char(self, ch):
        if ch.strip() == "" and ch != " ":
            return
        if self.allowed is not None and ch not in self.allowed:
            return
        if len(self.text) < self.max_len:
            self.text += ch

    def finish(self, value):
        self.on_done(value)

    def press_key(self):
        grid = self.grid()
        key = grid[self.row][self.col]
        if key == "ΣΒΗΣΙΜΟ":
            self.text = self.text[:-1]
        elif key == "ΚΕΝΟ":
            self.type_char(" ")
        elif key == "ΑΛΛΑΓΗ":
            self.page = (self.page + 1) % len(self.pages)
        elif key == "ΤΕΛΟΣ":
            self.finish(self.text.strip())
        elif key != " ":
            self.type_char(key)

    def clamp(self):
        grid = self.grid()
        self.row = max(0, min(self.row, len(grid) - 1))
        self.col = max(0, min(self.col, len(grid[self.row]) - 1))

    # ---------- γεγονότα ----------
    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        pad = controls.from_pad(e)
        grid = self.grid()
        if e.key in MENU_UP and (pad or e.key == pygame.K_UP):
            self.row = (self.row - 1) % len(grid)
            if self.row == len(grid) - 1:
                self.col = min(self.col * len(grid[-1]) // max(1, len(grid[0])), len(grid[-1]) - 1)
        elif e.key in MENU_DOWN and (pad or e.key == pygame.K_DOWN):
            old = self.row
            self.row = (self.row + 1) % len(grid)
            if self.row == len(grid) - 1 and old != self.row:
                self.col = min(self.col * len(grid[-1]) // max(1, len(grid[0])), len(grid[-1]) - 1)
            elif old == len(grid) - 1:
                self.col = min(self.col * len(grid[0]) // max(1, len(grid[-1])), len(grid[0]) - 1)
        elif e.key in MENU_LEFT and (pad or e.key == pygame.K_LEFT):
            self.col = (self.col - 1) % len(grid[self.row])
        elif e.key in MENU_RIGHT and (pad or e.key == pygame.K_RIGHT):
            self.col = (self.col + 1) % len(grid[self.row])
        elif pad and e.key in MENU_OK:
            self.press_key()
        elif pad and e.key in (pygame.K_t, pygame.K_BACKSPACE):     # Τετράγωνο / O: σβήσιμο
            self.text = self.text[:-1]
        elif pad and e.key in (pygame.K_q, pygame.K_e):
            self.page = (self.page + (1 if e.key == pygame.K_e else -1)) % len(self.pages)
        elif e.key == pygame.K_ESCAPE:
            self.finish(None)
            return
        elif not pad and e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.finish(self.text.strip())
            return
        elif not pad and e.key == pygame.K_BACKSPACE:
            self.text = self.text[:-1]
        elif not pad and e.unicode and e.unicode.isprintable():
            self.type_char(e.unicode)
        self.clamp()

    def update(self, dt):
        self.time += dt

    # ---------- σχεδίαση ----------
    def draw(self, screen):
        ui.gradient(screen, (30, 40, 80), (10, 12, 28))
        ui.text(screen, self.title, (SCREEN_W / 2, 50), 34, WHITE, center=True, shadow=True, bold=True)
        box = pygame.Rect(0, 0, 640, 64)
        box.center = (SCREEN_W // 2, 130)
        ui.panel(screen, box, (16, 16, 32), YELLOW, width=3)
        cursor = "|" if int(self.time * 2) % 2 == 0 else " "
        ui.text(screen, self.text + cursor, box.center, 32, WHITE, center=True, bold=True)
        ui.text(screen, f"{len(self.text)}/{self.max_len}", (box.right - 10, box.bottom + 6), 15,
                (170, 170, 190), right=True)
        grid = self.grid()
        key_w, key_h, gap = (64, 58, 8) if self.kind == "text" else (110, 70, 10)
        y = 210
        for r, row in enumerate(grid):
            special = r == len(grid) - 1
            w = 150 if special else key_w
            total = len(row) * w + (len(row) - 1) * gap
            x = (SCREEN_W - total) // 2
            for c, key in enumerate(row):
                rect = pygame.Rect(x + c * (w + gap), y, w, key_h)
                sel = r == self.row and c == self.col
                col = (90, 104, 190) if sel else (44, 52, 96)
                if key == " ":
                    col = (24, 26, 44)
                pygame.draw.rect(screen, col, rect, border_radius=10)
                if sel:
                    pygame.draw.rect(screen, YELLOW, rect, 3, border_radius=10)
                ui.text(screen, key, rect.center, 18 if special else 26, WHITE, center=True, bold=True)
            y += key_h + gap
        if len(self.pages) > 1:
            tabs = "   ".join(f"[{n}]" if i == self.page else n for i, (n, _) in enumerate(self.pages))
            ui.text(screen, tabs, (SCREEN_W / 2, y + 16), 20, (200, 200, 230), center=True, bold=True)
        if controls.has_controller():
            hint = "D-pad: πλήκτρο   X: πάτα   Τετράγωνο: σβήσιμο   L1/R1: γράμματα   Options: ακύρωση"
        else:
            hint = "Γράψε με το πληκτρολόγιο   Enter: τέλος   Backspace: σβήσιμο   Esc: ακύρωση"
        ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 30), 17, (210, 210, 220), center=True, shadow=True)
