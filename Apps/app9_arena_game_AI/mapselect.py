"""Οθόνη επιλογής πίστας: καρτέλες για τα modes (Q/E ή L1/R1), κάρτες πιστών με μικρή εικόνα.
T/Τετράγωνο: θέμα χρωμάτων.  B/Create: δυσκολία bots.  C/Τρίγωνο: χαρακτήρας."""
import math

import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW, MODES, MODE_ORDER, MODE_DESC, THEMES
from characters import get_character, RARITY_COLORS
from art import draw_figure
import controls
from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK, MENU_BACK
import ui

COLS = 4
CARD_W, CARD_H = 290, 178
GAP = 12
TOP = 196
VISIBLE_ROWS = 2
DIFFICULTIES = [("easy", "Εύκολα"), ("normal", "Κανονικά"), ("hard", "Δύσκολα")]
PREV_W, PREV_H = 200, 120


class MapSelectScene:
    def __init__(self, app, selected=None):
        self.app = app
        self.all_maps = app.maps()
        self.mode = MODE_ORDER[0]
        self.sel_by_mode = {m: 0 for m in MODE_ORDER}
        if selected is not None:
            self.mode = selected.mode if selected.mode in MODE_ORDER else self.mode
            for i, m in enumerate(self.maps_of(self.mode)):
                if m.path == selected.path:
                    self.sel_by_mode[self.mode] = i
        self.time = 0.0
        self.sel = self.sel_by_mode[self.mode]
        self.set_mode(self.mode)

    def maps_of(self, mode):
        return [m for m in self.all_maps if m.mode == mode]

    def set_mode(self, mode):
        self.sel_by_mode[self.mode] = getattr(self, "sel", 0)
        self.mode = mode
        self.maps = self.maps_of(mode)
        self.sel = min(self.sel_by_mode.get(mode, 0), max(0, len(self.maps) - 1))
        self.scroll = 0
        self._fix_scroll()

    def _fix_scroll(self):
        row = self.sel // COLS
        if row < self.scroll:
            self.scroll = row
        elif row >= self.scroll + VISIBLE_ROWS:
            self.scroll = row - VISIBLE_ROWS + 1

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        if e.key in (pygame.K_q, pygame.K_e):
            i = MODE_ORDER.index(self.mode) + (1 if e.key == pygame.K_e else -1)
            self.set_mode(MODE_ORDER[i % len(MODE_ORDER)])
            return
        if e.key == pygame.K_t:
            self.app.cycle_theme(1)
            return
        if e.key == pygame.K_b:
            keys = [k for k, _ in DIFFICULTIES]
            cur = self.app.prefs.get("bot_difficulty", "normal")
            self.app.prefs["bot_difficulty"] = keys[(keys.index(cur) + 1) % len(keys)] if cur in keys else "normal"
            self.app.save_prefs()
            return
        if e.key in (pygame.K_TAB, pygame.K_c):
            here = self.maps[self.sel] if self.maps else None
            self.app.open_char_select(back=lambda: self.app.open_map_select(here))
            return
        if e.key in MENU_BACK:
            self.app.open_main_menu()
            return
        if not self.maps:
            return
        n = len(self.maps)
        if e.key in MENU_LEFT:
            self.sel = (self.sel - 1) % n
        elif e.key in MENU_RIGHT:
            self.sel = (self.sel + 1) % n
        elif e.key in MENU_UP:
            if self.sel - COLS >= 0:
                self.sel -= COLS
        elif e.key in MENU_DOWN:
            self.sel = min(n - 1, self.sel + COLS)
        elif e.key in MENU_OK:
            self.app.start_match(self.maps[self.sel], self.mode)
            return
        self._fix_scroll()

    def update(self, dt):
        self.time += dt

    def draw(self, screen):
        _gradient(screen, (34, 40, 78), (16, 18, 36))
        ui.text(screen, "ΕΠΙΛΟΓΗ ΠΙΣΤΑΣ", (SCREEN_W / 2, 44), 40, WHITE, center=True,
                shadow=True, bold=True)
        # ο χαρακτήρας μου (πάνω δεξιά)
        ch = get_character(self.app.selected_char)
        rc = RARITY_COLORS[ch["rarity"]]
        pygame.draw.circle(screen, (30, 30, 50), (SCREEN_W - 48, 42), 30)
        pygame.draw.circle(screen, rc, (SCREEN_W - 48, 42), 30, 3)
        draw_figure(screen, SCREEN_W - 48, 44, 19, ch, (0.0, 1.0), t=self.time)
        ui.text(screen, ch["name"], (SCREEN_W - 90, 22), 20, WHITE, right=True, shadow=True, bold=True)
        key = "Τρίγωνο" if controls.has_controller() else "C"
        ui.text(screen, f"{key}: αλλαγή χαρακτήρα", (SCREEN_W - 90, 48), 15, rc, right=True, shadow=True)
        self.draw_tabs(screen)
        if not self.maps:
            ui.text(screen, "Δεν υπάρχουν πίστες για αυτό το mode", (SCREEN_W / 2, 330), 26,
                    WHITE, center=True)
            return
        left = (SCREEN_W - (COLS * CARD_W + (COLS - 1) * GAP)) // 2
        first = self.scroll * COLS
        for i in range(first, min(len(self.maps), first + VISIBLE_ROWS * COLS)):
            m = self.maps[i]
            col, row = i % COLS, i // COLS - self.scroll
            x = left + col * (CARD_W + GAP)
            y = TOP + row * (CARD_H + GAP)
            self.draw_card(screen, m, x, y, i == self.sel)
        # βελάκια κύλισης
        total_rows = (len(self.maps) + COLS - 1) // COLS
        if self.scroll > 0:
            ui.arrow(screen, (SCREEN_W - 30, TOP + 20), "up")
        if self.scroll + VISIBLE_ROWS < total_rows:
            ui.arrow(screen, (SCREEN_W - 30, TOP + VISIBLE_ROWS * (CARD_H + GAP) - 30), "down")
        pad = controls.has_controller()
        theme_name = "Αυτόματο (της πίστας)" if self.app.theme == "auto" \
            else THEMES[self.app.theme]["name"]
        diff = dict(DIFFICULTIES).get(self.app.prefs.get("bot_difficulty", "normal"), "Κανονικά")
        k_theme, k_diff = ("Τετράγωνο", "Create") if pad else ("T", "B")
        ui.text(screen, f"Θέμα χρωμάτων ({k_theme}):  {theme_name}        Bots ({k_diff}):  {diff}",
                (SCREEN_W / 2, SCREEN_H - 56), 21, YELLOW, center=True, shadow=True, bold=True)
        if pad:
            hint = "L1/R1: mode    Stick/D-pad: πίστα    X: παιχνίδι με bots    Τρίγωνο: χαρακτήρας    O: μενού"
        else:
            hint = "Q/E: mode    Βελάκια: πίστα    Enter: παιχνίδι με bots    C: χαρακτήρας    Esc: μενού"
        ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 26), 18, (210, 210, 220), center=True,
                shadow=True)

    def draw_tabs(self, screen):
        n = len(MODE_ORDER)
        tw, th, gap = 250, 46, 12
        x0 = (SCREEN_W - (n * tw + (n - 1) * gap)) // 2
        y0 = 84
        for i, mode in enumerate(MODE_ORDER):
            name, col = MODES[mode]
            r = pygame.Rect(x0 + i * (tw + gap), y0, tw, th)
            active = mode == self.mode
            pygame.draw.rect(screen, col if active else (40, 44, 78), r, border_radius=12)
            pygame.draw.rect(screen, col, r, 3, border_radius=12)
            count = len(self.maps_of(mode))
            ui.text(screen, f"{name}  ({count})", r.center, 22, (20, 20, 30) if active else col,
                    center=True, bold=True)
        lab = "L1" if controls.has_controller() else "Q"
        ui.text(screen, lab, (x0 - 26, y0 + th // 2), 18, (200, 200, 220), center=True, bold=True)
        lab = "R1" if controls.has_controller() else "E"
        ui.text(screen, lab, (x0 + n * (tw + gap) + 14, y0 + th // 2), 18, (200, 200, 220),
                center=True, bold=True)
        ui.text(screen, MODE_DESC[self.mode], (SCREEN_W / 2, y0 + th + 24), 18, WHITE, center=True,
                shadow=True)
        players = {"last_stand": "8 παίκτες", "duel": "2 παίκτες", "crystal_rush": "3 vs 3",
                   "arena_ball": "3 vs 3"}[self.mode]
        ui.text(screen, f"{players}  •  οι κενές θέσεις παίρνουν bots", (SCREEN_W / 2, y0 + th + 46),
                15, (190, 190, 210), center=True, shadow=True)

    def draw_card(self, screen, m, x, y, selected):
        rect = pygame.Rect(x, y, CARD_W, CARD_H)
        pygame.draw.rect(screen, (46, 52, 92) if not selected else (70, 78, 130), rect,
                         border_radius=12)
        if selected:
            pulse = int(40 * (0.5 + 0.5 * math.sin(self.time * 5)))
            pygame.draw.rect(screen, (255, 215 - pulse // 2, 70), rect, 4, border_radius=12)
        else:
            pygame.draw.rect(screen, (90, 98, 150), rect, 2, border_radius=12)
        theme_key = self.app.theme_for(m)
        img = m.preview(theme_key, PREV_W, PREV_H)
        ir = img.get_rect(center=(x + CARD_W // 2, y + 12 + PREV_H // 2))
        pygame.draw.rect(screen, (20, 20, 30), ir.inflate(6, 6), border_radius=4)
        screen.blit(img, ir)
        ui.text(screen, m.name, (x + CARD_W // 2, y + PREV_H + 30), 20, WHITE, center=True,
                shadow=True, bold=True)
        if m.custom:
            mode_col = MODES.get(m.mode, (m.mode, WHITE))[1]
            ui.text(screen, "δική μου", (x + CARD_W - 12, y + 10), 15, mode_col, right=True,
                    shadow=True, bold=True)


def _gradient(screen, top, bottom):
    h = SCREEN_H
    for i in range(0, h, 4):
        t = i / h
        c = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        screen.fill(c, (0, i, SCREEN_W, 4))
