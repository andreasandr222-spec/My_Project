"""Δρόμος Τροπαίων: ανταμοιβές στα συνολικά τρόπαια. Αριστερά/δεξιά για κίνηση, X για να πάρεις."""
import math

import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW
from characters import get_character, RARITY_COLORS
from art import draw_figure, darker
from controls import MENU_LEFT, MENU_RIGHT, MENU_UP, MENU_DOWN, MENU_OK, MENU_BACK
import controls
import economy as eco
import ui

ROAD = eco.TROPHY_ROAD
NODE_W, NODE_GAP = 150, 22
STEP = NODE_W + NODE_GAP
ROAD_Y = 380


class TrophyRoadScene:
    def __init__(self, app, sel=None):
        self.app = app
        p = app.profile
        unclaimed = p.road_unclaimed()
        if sel is None:
            if unclaimed:
                sel = unclaimed[0]
            else:
                tot = p.total_trophies()
                sel = next((i for i, (t, _) in enumerate(ROAD) if t > tot), len(ROAD) - 1)
        self.sel = sel
        self.view = float(sel)
        self.time = 0.0
        self.msg = None

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        n = len(ROAD)
        if e.key in MENU_LEFT:
            self.sel = max(0, self.sel - 1)
        elif e.key in MENU_RIGHT:
            self.sel = min(n - 1, self.sel + 1)
        elif e.key in (pygame.K_q,) + MENU_UP:
            self.sel = max(0, self.sel - 10)
        elif e.key in (pygame.K_e,) + MENU_DOWN:
            self.sel = min(n - 1, self.sel + 10)
        elif e.key in MENU_OK:
            self.claim()
        elif e.key in MENU_BACK:
            self.app.open_main_menu()

    def claim(self):
        a = self.app
        p = a.profile
        t, (kind, val) = ROAD[self.sel]
        if self.sel in p.road_claimed:
            self.msg = ("Το πήρες ήδη", 1.5)
            return
        if t > p.total_trophies():
            self.msg = (f"Χρειάζεσαι {t} τρόπαια (έχεις {p.total_trophies()})", 2.0)
            return
        notes = []
        p.claim_road(self.sel, notes)
        left = p.road_unclaimed()                  # μετά πήγαινε στην επόμενη διαθέσιμη
        nxt = left[0] if left else self.sel
        back = lambda: setattr(a, "scene", TrophyRoadScene(a, nxt))
        if kind in eco.BOXES:
            items, notes2 = p.open_box(kind)
            a.save_profile()
            a.show_rewards(items, back, box=kind)
        else:
            a.save_profile()
            items = [(kind, val)] + [x for x in notes if x[0] == "character" and x[1] != val]
            a.show_rewards(items, back, title=f"Δρόμος Τροπαίων: {t}")

    def update(self, dt):
        self.time += dt
        self.view += (self.sel - self.view) * min(1.0, dt * 10)
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt)
            if self.msg[1] <= 0:
                self.msg = None

    def node_x(self, i):
        return SCREEN_W / 2 + (i - self.view) * STEP

    def draw(self, screen):
        p = self.app.profile
        tot = p.total_trophies()
        ui.gradient(screen, (60, 44, 20), (16, 12, 10))
        ui.text(screen, "ΔΡΟΜΟΣ ΤΡΟΠΑΙΩΝ", (30, 22), 38, WHITE, shadow=True, bold=True)
        ui.resource_bar(screen, p)
        ui.pill(screen, 30, 78, "trophies", tot, w=150)
        claimed = len(p.road_claimed)
        ui.text(screen, f"Ανταμοιβές: {claimed}/{len(ROAD)}", (200, 84), 20, (230, 210, 170), bold=True)
        # η γραμμή προόδου
        first = max(0, int(self.view) - 6)
        last = min(len(ROAD) - 1, int(self.view) + 7)
        x0, x1 = self.node_x(first), self.node_x(last)
        pygame.draw.line(screen, (70, 60, 40), (x0, ROAD_Y + 120), (x1, ROAD_Y + 120), 14)
        # πόσο έχεις προχωρήσει (μέχρι το σημείο ανάμεσα σε δύο ανταμοιβές)
        k = next((i for i, (t, _) in enumerate(ROAD) if t > tot), None)
        if k is None:
            prog_x = self.node_x(len(ROAD) - 1)
        elif k == 0:
            prog_x = self.node_x(0) - STEP * (1 - tot / ROAD[0][0])
        else:
            t0, t1 = ROAD[k - 1][0], ROAD[k][0]
            prog_x = self.node_x(k - 1) + STEP * (tot - t0) / (t1 - t0)
        prog_x = max(x0 - STEP, min(x1, prog_x))
        pygame.draw.line(screen, ui.TROPHY_C, (x0, ROAD_Y + 120), (prog_x, ROAD_Y + 120), 14)
        for i in range(first, last + 1):
            self.draw_node(screen, i, tot)
        ui.text(screen, "Οι ανταμοιβές μπαίνουν όταν φτάσεις τα τρόπαια – πάτα X για να τις πάρεις",
                (SCREEN_W / 2, SCREEN_H - 80), 18, (230, 210, 170), center=True, shadow=True)
        if controls.has_controller():
            hint = "Αριστερά/Δεξιά: κίνηση   Πάνω/Κάτω: 10 βήματα   X: πάρε   O: πίσω"
        else:
            hint = "Αριστερά/Δεξιά: κίνηση   Πάνω/Κάτω: 10 βήματα   Enter: πάρε   Esc: πίσω"
        ui.text(screen, hint, (30, SCREEN_H - 30), 17, (210, 210, 220), shadow=True)
        if self.msg:
            ui.toast(screen, self.msg[0], YELLOW, y=170)

    def draw_node(self, screen, i, tot):
        p = self.app.profile
        t, (kind, val) = ROAD[i]
        cx = int(self.node_x(i))
        rect = pygame.Rect(0, 0, NODE_W, 190)
        rect.midbottom = (cx, ROAD_Y + 90)
        reached = tot >= t
        got = i in p.road_claimed
        if got:
            col, border = (40, 52, 40), (90, 140, 90)
        elif reached:
            col, border = (92, 70, 20), YELLOW
        else:
            col, border = (40, 36, 30), (90, 80, 60)
        sel = i == self.sel
        if sel:
            rect = rect.inflate(10, 10)
        ui.panel(screen, rect, col, WHITE if sel else border, width=4 if sel else 2)
        icy = rect.y + 70
        if kind == "character":
            ch = get_character(val)
            rc = RARITY_COLORS[ch["rarity"]]
            pygame.draw.circle(screen, darker(rc, 0.45), (cx, icy), 46)
            pygame.draw.circle(screen, rc, (cx, icy), 46, 3)
            draw_figure(screen, cx, icy + 4, 28, ch, (0, 1), t=self.time)
            name = ch["name"] if len(ch["name"]) <= 14 else ch["name"][:13] + "."
            ui.text(screen, name, (cx, rect.bottom - 46), 16, WHITE, center=True, bold=True)
            ui.text(screen, ch["rarity"], (cx, rect.bottom - 24), 14, rc, center=True, bold=True)
        else:
            bob = math.sin(self.time * 4) * 3 if reached and not got else 0
            ui.icon(screen, kind, cx, icy + bob, 30)
            label = eco.BOXES[kind]["name"] if kind in eco.BOXES else f"+{val}"
            ui.text(screen, label, (cx, rect.bottom - 36), 20 if kind not in eco.BOXES else 16, WHITE,
                    center=True, bold=True)
        if got:
            ui.text(screen, "ΠΑΡΘΗΚΕ", (cx, rect.y + 16), 15, (150, 230, 150), center=True, bold=True)
        elif reached:
            ui.text(screen, "ΠΑΡΕ ΤΟ!", (cx, rect.y + 16), 15, YELLOW, center=True, bold=True)
        # τρόπαια κάτω από τη γραμμή
        pygame.draw.circle(screen, ui.TROPHY_C if reached else (90, 80, 60), (cx, ROAD_Y + 120), 14)
        ui.text(screen, str(t), (cx, ROAD_Y + 152), 20, WHITE if reached else (150, 140, 120), center=True,
                bold=True)
