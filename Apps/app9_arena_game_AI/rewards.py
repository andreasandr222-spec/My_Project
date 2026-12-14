"""Οθόνη ανταμοιβών: άνοιγμα κουτιού και αποκάλυψη αντικειμένων ένα-ένα (coins, credits, gems, χαρακτήρες).

Χρησιμοποιείται για κουτιά, Δρόμο Τροπαίων, δώρο ημέρας και νέους χαρακτήρες από credits.
Οι ανταμοιβές έχουν ΗΔΗ μπει στο save πριν ανοίξει η οθόνη (αν κλείσεις, δεν χάνεις τίποτα).
"""
import math
import random

import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW
from characters import get_character, RARITY_COLORS
from art import draw_figure, darker
from economy import BOXES
from controls import MENU_OK, MENU_BACK
import audio
import controls
import ui

NAMES = {"coins": "Coins", "gems": "Gems", "credits": "Credits"}


class RewardScene:
    def __init__(self, app, items, then, box=None, title=None):
        """items: λίστα (είδος, τιμή). box: "box"/"big"/"mega" ή None. then: συνάρτηση επιστροφής."""
        self.app = app
        self.items = [it for it in items if not (it[0] in NAMES and it[1] == 0)]
        self.then = then
        self.box = box
        self.title = title or (BOXES[box]["name"] if box else "Ανταμοιβή")
        self.opened = box is None
        self.index = 0             # πόσα έχουν αποκαλυφθεί
        self.anim = 0.0
        self.time = 0.0
        self.shake = 0.0
        self.particles = []
        self.rng = random.Random()
        if self.opened:
            self._reveal()

    def _reveal(self):
        self.index += 1
        self.anim = 0.0
        if self.index <= len(self.items):
            kind, val = self.items[self.index - 1]
            col = RARITY_COLORS[get_character(val)["rarity"]] if kind == "character" else YELLOW
            n = 80 if kind == "character" else 30
            for _ in range(n):
                a = self.rng.uniform(0, math.tau)
                sp = self.rng.uniform(150, 520)
                self.particles.append([SCREEN_W / 2, SCREEN_H / 2 - 20, math.cos(a) * sp,
                                       math.sin(a) * sp, self.rng.uniform(0.6, 1.3), col])
            if kind == "character":
                controls.rumble(0.8, 0.8, 300)
            audio.play("unlock" if kind == "character" else "coin")

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        if e.key in MENU_OK:
            if not self.opened:
                self.opened = True
                audio.play("box")
                self._reveal()
            elif self.index < len(self.items):
                self._reveal()
            else:
                self.then()
        elif e.key in MENU_BACK:       # προσπέρασε όλα
            self.then()

    def update(self, dt):
        self.time += dt
        self.anim += dt
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[3] += 400 * dt
            p[4] -= dt
        self.particles = [p for p in self.particles if p[4] > 0]

    def draw(self, screen):
        ui.gradient(screen, (50, 30, 90), (12, 10, 30))
        # ακτίνες φωτός
        cx, cy = SCREEN_W // 2, SCREEN_H // 2 - 20
        for i in range(12):
            a = self.time * 0.4 + i * math.tau / 12
            pts = [(cx, cy), (cx + math.cos(a) * 900, cy + math.sin(a) * 900),
                   (cx + math.cos(a + 0.12) * 900, cy + math.sin(a + 0.12) * 900)]
            pygame.draw.polygon(screen, (60, 42, 105), pts)
        ui.text(screen, self.title, (SCREEN_W / 2, 50), 40, WHITE, center=True, shadow=True, bold=True)
        if not self.opened:
            self.draw_box(screen, cx, cy)
            ui.text(screen, "Πάτα X / Enter για να ανοίξει!", (SCREEN_W / 2, SCREEN_H - 110), 26, YELLOW,
                    center=True, shadow=True, bold=True)
        elif self.index <= len(self.items) and self.items:
            self.draw_item(screen, *self.items[self.index - 1])
            left = len(self.items) - self.index
            hint = f"X / Enter: επόμενο ({left} ακόμα)" if left else "X / Enter: συνέχεια"
            ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 60), 22, WHITE, center=True, shadow=True)
        else:
            ui.text(screen, "Τίποτα εδώ", (cx, cy), 30, WHITE, center=True)
        # λίστα με όσα πήρες μέχρι τώρα
        x = 30
        for kind, val in self.items[:self.index - 1] if self.opened else []:
            if kind == "character":
                ch = get_character(val)
                pygame.draw.circle(screen, darker(RARITY_COLORS[ch["rarity"]], 0.5), (x + 16, SCREEN_H - 30), 18)
                draw_figure(screen, x + 16, SCREEN_H - 28, 11, ch, (0, 1), t=self.time)
                x += 44
            else:
                ui.icon(screen, kind, x + 12, SCREEN_H - 30, 10)
                r = ui.text(screen, str(val), (x + 28, SCREEN_H - 42), 18, WHITE, bold=True)
                x = r.right + 18
        for p in self.particles:
            pygame.draw.circle(screen, p[5], (int(p[0]), int(p[1])), max(1, int(5 * p[4])))

    def draw_box(self, screen, cx, cy):
        col = BOXES[self.box]["color"]
        wob = math.sin(self.time * 9) * 4
        w, h = 200, 160
        body = pygame.Rect(0, 0, w, h)
        body.center = (cx + wob, cy + 30)
        pygame.draw.rect(screen, darker(col, 0.6), body.move(0, 10), border_radius=18)
        pygame.draw.rect(screen, col, body, border_radius=18)
        lid = pygame.Rect(body.x - 12, body.y - 30 + abs(wob), w + 24, 50)
        pygame.draw.rect(screen, ui_lighter(col), lid, border_radius=14)
        pygame.draw.rect(screen, WHITE, lid, 3, border_radius=14)
        pygame.draw.rect(screen, WHITE, body, 3, border_radius=18)
        pygame.draw.rect(screen, (255, 240, 170), (cx - 18 + wob, body.y - 14, 36, 44), border_radius=6)

    def draw_item(self, screen, kind, val):
        cx, cy = SCREEN_W // 2, SCREEN_H // 2 - 20
        s = min(1.0, self.anim * 4)
        if kind == "character":
            ch = get_character(val)
            rc = RARITY_COLORS[ch["rarity"]]
            pygame.draw.circle(screen, darker(rc, 0.45), (cx, cy), int(120 * s))
            pygame.draw.circle(screen, rc, (cx, cy), int(120 * s), 5)
            if s > 0.3:
                draw_figure(screen, cx, cy + 6, int(70 * s), ch, (math.sin(self.time) * 0.5, 1), t=self.time)
            ui.text(screen, "ΝΕΟΣ ΧΑΡΑΚΤΗΡΑΣ!", (cx, cy - 175), 34, YELLOW, center=True, shadow=True, bold=True)
            ui.text(screen, ch["name"], (cx, cy + 150), 40, WHITE, center=True, shadow=True, bold=True)
            ui.text(screen, ch["rarity"], (cx, cy + 190), 24, rc, center=True, shadow=True, bold=True)
        else:
            r = int(70 * s) + 1
            ui.icon(screen, kind, cx, cy, r)
            ui.text(screen, f"+{val}", (cx, cy + 120), 54, WHITE, center=True, shadow=True, bold=True)
            label = NAMES.get(kind, BOXES.get(kind, {}).get("name", kind))
            ui.text(screen, label, (cx, cy + 172), 26, YELLOW, center=True, shadow=True, bold=True)


def ui_lighter(c, k=1.25):
    return tuple(min(255, int(v * k)) for v in c)
