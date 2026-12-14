"""Οθόνη χαρακτήρων: 100 κάρτες με χρώμα σπανιότητας + πάνελ με στοιχεία.
Ανοιχτοί: X διαλέγει, Τετράγωνο/T αναβαθμίζει (coins). Κλειδωμένοι: X = στόχος credits, Τετράγωνο/T = αγορά με gems."""
import math

import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW
from characters import (CHARACTERS, RARITIES, RARITY_COLORS, ARCHETYPES, ELEMENTS, PASSIVES,
                        describe, rarity_index)
from art import draw_figure, darker
from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK, MENU_BACK
import audio
import controls
import economy as eco
import ui

COLS = 10
CARD_W, CARD_H = 66, 74
GAP = 6
LEFT, TOP = 24, 84
VISIBLE_ROWS = 7
PANEL_X = LEFT + COLS * (CARD_W + GAP) + 18


class CharSelectScene:
    def __init__(self, app, back):
        self.app = app
        self.back = back             # συνάρτηση επιστροφής
        self.confirm = False         # αγορά με gems: περιμένει 2ο πάτημα
        self.msg = None
        self.chars = sorted(CHARACTERS, key=rarity_index)    # ταξινόμηση κατά σπανιότητα
        self.sel = next((i for i, c in enumerate(self.chars) if c["id"] == app.selected_char), 0)
        self.scroll = 0
        self.time = 0.0
        # μέγιστα για τις μπάρες στατιστικών
        self.max_hp = max(c["hp"] for c in CHARACTERS)
        self.max_dmg = max(_attack_power(c) for c in CHARACTERS)
        self.max_rng = max(c["attack"].get("range", c["range"]) for c in CHARACTERS)
        self.max_spd = max(c["speed"] * (1.1 if "swift" in c.get("passives", []) else 1)
                           for c in CHARACTERS)
        self._fix_scroll()

    def _fix_scroll(self):
        row = self.sel // COLS
        if row < self.scroll:
            self.scroll = row
        elif row >= self.scroll + VISIBLE_ROWS:
            self.scroll = row - VISIBLE_ROWS + 1

    def _jump_rarity(self, step):
        cur = rarity_index(self.chars[self.sel])
        target = (cur + step) % len(RARITIES)
        for i, c in enumerate(self.chars):
            if rarity_index(c) == target:
                self.sel = i
                return

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        n = len(self.chars)
        if self.confirm:
            self.confirm = False
            if e.key in MENU_OK or e.key == pygame.K_t:
                self.buy_with_gems(self.chars[self.sel])
            return
        if e.key in MENU_LEFT:
            self.sel = (self.sel - 1) % n
        elif e.key in MENU_RIGHT:
            self.sel = (self.sel + 1) % n
        elif e.key in MENU_UP:
            self.sel = self.sel - COLS if self.sel >= COLS else self.sel
        elif e.key in MENU_DOWN:
            self.sel = min(n - 1, self.sel + COLS)
        elif e.key == pygame.K_q:
            self._jump_rarity(-1)
        elif e.key == pygame.K_e:
            self._jump_rarity(1)
        elif e.key in MENU_OK:
            c = self.chars[self.sel]
            p = self.app.profile
            if p.is_unlocked(c["id"]):
                self.app.select_character(c["id"])
                self.back()
                return
            p.set_credit_target(c["id"])
            self.app.save_profile()
            self.say(f"Τα credits πάνε τώρα στον {c['name']}")
        elif e.key == pygame.K_t:
            self.action_square(self.chars[self.sel])
        elif e.key in MENU_BACK:
            self.back()
            return
        self._fix_scroll()

    def say(self, text, t=2.2):
        self.msg = (text, t)

    def action_square(self, c):
        p = self.app.profile
        cid = c["id"]
        if p.is_unlocked(cid):
            if p.test_mode and cid not in p.unlocked:
                self.say("Δοκιμαστική λειτουργία: δεν αναβαθμίζεται")
                return
            cost = eco.upgrade_cost(p.power_of(cid))
            if cost is None:
                self.say("Είναι ήδη στο μέγιστο power (11)")
            elif p.upgrade(cid):
                self.app.save_profile()
                self.say(f"{c['name']}: Power {p.power_of(cid)}!")
                controls.rumble(0.4, 0.4, 120)
                audio.play("coin")
            else:
                self.say(f"Χρειάζεσαι {cost} coins (έχεις {p.coins})")
            return
        price = eco.GEM_PRICE[c["rarity"]]
        if p.gems < price:
            self.say(f"Χρειάζεσαι {price} gems (έχεις {p.gems})")
        else:
            self.confirm = True

    def buy_with_gems(self, c):
        p = self.app.profile
        if not p.pay("gems", eco.GEM_PRICE[c["rarity"]]):
            return
        notes = []
        p.unlock(c["id"], notes)
        self.app.save_profile()
        me = self
        self.app.show_rewards([("character", c["id"])], lambda: setattr(me.app, "scene", me),
                              title="Αγορά χαρακτήρα")

    def update(self, dt):
        self.time += dt
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt)
            if self.msg[1] <= 0:
                self.msg = None

    # ---------- σχεδίαση ----------
    def draw(self, screen):
        _gradient(screen, (40, 30, 70), (14, 14, 30))
        p = self.app.profile
        ui.text(screen, "ΧΑΡΑΚΤΗΡΕΣ", (LEFT, 22), 36, WHITE, shadow=True, bold=True)
        n_open = len(CHARACTERS) if p.test_mode else len(p.unlocked)
        ui.text(screen, f"Ξεκλείδωτοι: {n_open}/{len(CHARACTERS)}", (LEFT + 250, 36), 18,
                (200, 200, 220), shadow=True, bold=True)
        ui.resource_bar(screen, p)
        first = self.scroll * COLS
        for i in range(first, min(len(self.chars), first + VISIBLE_ROWS * COLS)):
            col, row = i % COLS, i // COLS - self.scroll
            x = LEFT + col * (CARD_W + GAP)
            y = TOP + row * (CARD_H + GAP)
            self.draw_card(screen, self.chars[i], x, y, i == self.sel)
        total_rows = (len(self.chars) + COLS - 1) // COLS
        if self.scroll > 0:
            ui.arrow(screen, (PANEL_X - 14, TOP + 10), "up", 10)
        if self.scroll + VISIBLE_ROWS < total_rows:
            ui.arrow(screen, (PANEL_X - 14, TOP + VISIBLE_ROWS * (CARD_H + GAP) - 16), "down", 10)
        self.draw_panel(screen, self.chars[self.sel])
        if controls.has_controller():
            hint = "D-pad: επιλογή   L1/R1: σπανιότητα   X: διάλεξε   Τετράγωνο: αναβάθμιση/αγορά   O: πίσω"
        else:
            hint = "Βελάκια: επιλογή   Q/E: σπανιότητα   Enter: διάλεξε   T: αναβάθμιση/αγορά   Esc: πίσω"
        ui.text(screen, hint, (LEFT, SCREEN_H - 30), 17, (210, 210, 220), shadow=True)
        if self.confirm:
            c = self.chars[self.sel]
            ui.dim(screen, 170)
            box = pygame.Rect(0, 0, 640, 200)
            box.center = (SCREEN_W // 2, SCREEN_H // 2)
            ui.panel(screen, box, border=YELLOW, width=3)
            ui.text(screen, f"Αγορά: {c['name']}", (box.centerx, box.y + 46), 28, WHITE, center=True, bold=True)
            ui.icon(screen, "gems", box.centerx - 60, box.y + 100, 14)
            ui.text(screen, f"{eco.GEM_PRICE[c['rarity']]} gems", (box.centerx + 10, box.y + 100), 26, WHITE,
                    center=True, bold=True)
            ui.text(screen, "X / Enter: ναι      O / Esc: όχι", (box.centerx, box.y + 156), 22, YELLOW,
                    center=True, bold=True)
        if self.msg:
            ui.toast(screen, self.msg[0], YELLOW, y=SCREEN_H - 80)

    def rarity_color(self, c):
        if c["rarity"] == "Ultra Legendary":
            col = pygame.Color(0)
            col.hsva = ((self.time * 90) % 360, 60, 100, 100)
            return (col.r, col.g, col.b)
        return RARITY_COLORS[c["rarity"]]

    def draw_card(self, screen, c, x, y, selected):
        rc = self.rarity_color(c)
        rect = pygame.Rect(x, y, CARD_W, CARD_H)
        pygame.draw.rect(screen, darker(rc, 0.45), rect, border_radius=8)
        pygame.draw.rect(screen, darker(rc, 0.7), (x, y + CARD_H - 18, CARD_W, 18),
                         border_bottom_left_radius=8, border_bottom_right_radius=8)
        draw_figure(screen, x + CARD_W // 2, y + 30, 17, c, (0.0, 1.0), t=self.time)
        name = c["name"] if len(c["name"]) <= 10 else c["name"][:9] + "."
        ui.text(screen, name, (x + CARD_W // 2, y + CARD_H - 9), 12, WHITE, center=True, bold=True)
        p = self.app.profile
        if not p.is_unlocked(c["id"]):
            shade = pygame.Surface((CARD_W, CARD_H), pygame.SRCALPHA)
            shade.fill((0, 0, 0, 150))
            screen.blit(shade, (x, y))
            _lock(screen, x + CARD_W // 2, y + 28)
            if c["id"] == p.credit_target:
                ui.icon(screen, "credits", x + 11, y + 11, 7)
        else:
            pw = p.power_of(c["id"])
            if pw > 1:
                ui.text(screen, str(pw), (x + 4, y + 1), 13, (230, 200, 255), bold=True)
        if c["id"] == self.app.selected_char:
            pygame.draw.circle(screen, (80, 220, 100), (x + CARD_W - 9, y + 9), 6)
        if selected:
            pulse = int(3 + 2 * math.sin(self.time * 6))
            pygame.draw.rect(screen, YELLOW, rect.inflate(pulse, pulse), 3, border_radius=10)
        else:
            pygame.draw.rect(screen, rc, rect, 2, border_radius=8)

    def draw_panel(self, screen, c):
        x0, y0 = PANEL_X, 70
        w = SCREEN_W - x0 - 20
        rc = self.rarity_color(c)
        pygame.draw.rect(screen, (24, 24, 44), (x0, y0, w, 600), border_radius=14)
        pygame.draw.rect(screen, rc, (x0, y0, w, 600), 3, border_radius=14)
        # μεγάλη εικόνα
        cx, cy = x0 + 86, y0 + 92
        pygame.draw.circle(screen, darker(rc, 0.4), (cx, cy), 66)
        ang = self.time * 1.2
        draw_figure(screen, cx, cy, 44, c, (math.cos(ang) * 0.6, 0.8), t=self.time)
        tx = x0 + 172
        ui.text(screen, c["name"], (tx, y0 + 22), 28, WHITE, shadow=True, bold=True)
        ui.text(screen, c["rarity"], (tx, y0 + 60), 20, rc, shadow=True, bold=True)
        ui.text(screen, f"{ARCHETYPES.get(c['archetype'], '')} • {ELEMENTS.get(c['element'], '')}",
                (tx, y0 + 88), 17, (210, 210, 230))
        p = self.app.profile
        unlocked = p.is_unlocked(c["id"])
        if unlocked:
            pw = p.power_of(c["id"])
            bonus = int(round((eco.power_mult(pw) - 1) * 100))
            line = f"Power {pw}/11 (+{bonus}%)   •   Τρόπαια {p.trophies_of(c['id'])}"
            ui.text(screen, line, (tx, y0 + 116), 16, (110, 230, 120), bold=True)
            if c["id"] == self.app.selected_char:
                ui.text(screen, "ΕΠΙΛΕΓΜΕΝΟΣ", (tx, y0 + 140), 15, (255, 230, 120), bold=True)
        else:
            ui.text(screen, "ΚΛΕΙΔΩΜΕΝΟΣ", (tx, y0 + 116), 16, (255, 120, 120), bold=True)
        # στατιστικά
        y = y0 + 168
        speed = c["speed"] * (1.1 if "swift" in c.get("passives", []) else 1)
        rng = c["attack"].get("range", c["range"])
        for label, val, mx, txt in (
                ("Ζωή", c["hp"], self.max_hp, str(c["hp"])),
                ("Ζημιά", _attack_power(c), self.max_dmg, str(_attack_power(c))),
                ("Βεληνεκές", rng, self.max_rng, f"{rng:g} τετρ."),
                ("Ταχύτητα", speed, self.max_spd, f"{int(speed)}"),
        ):
            ui.text(screen, label, (x0 + 18, y), 17, (220, 220, 235))
            bx, bw = x0 + 130, w - 230
            pygame.draw.rect(screen, (50, 50, 70), (bx, y + 4, bw, 14), border_radius=6)
            pygame.draw.rect(screen, rc, (bx, y + 4, int(bw * val / mx), 14), border_radius=6)
            ui.text(screen, txt, (x0 + w - 18, y), 17, WHITE, right=True, bold=True)
            y += 28
        ui.text(screen, f"Επαναφόρτιση: {c['reload']}s ανά σφαίρα", (x0 + 18, y), 15, (180, 180, 200))
        y += 26
        ui.text(screen, "ΕΠΙΘΕΣΗ", (x0 + 18, y), 17, (255, 170, 80), bold=True)
        y += 22
        y += ui.wrap(screen, describe(c["attack"]), (x0 + 18, y), w - 36, 16)
        y += 8
        ui.text(screen, f"SUPER: {c['super'].get('name', '')}", (x0 + 18, y), 17, YELLOW, bold=True)
        y += 22
        y += ui.wrap(screen, describe(c["super"]), (x0 + 18, y), w - 36, 16)
        if c.get("passives"):
            y += 8
            ui.text(screen, "ΠΑΘΗΤΙΚΑ", (x0 + 18, y), 17, (150, 220, 255), bold=True)
            y += 22
            for ps in c["passives"]:
                y += ui.wrap(screen, "• " + PASSIVES.get(ps, ps), (x0 + 18, y), w - 36, 16)
        self.draw_actions(screen, c, x0, y0 + 600 - 58, w)

    def draw_actions(self, screen, c, x0, y, w):
        """Κάτω μέρος του πάνελ: αναβάθμιση ή τρόποι ξεκλειδώματος."""
        p = self.app.profile
        pad = controls.has_controller()
        k_ok, k_sq = ("X", "Τετράγωνο") if pad else ("Enter", "T")
        pygame.draw.line(screen, (70, 70, 100), (x0 + 14, y - 8), (x0 + w - 14, y - 8), 2)
        if p.is_unlocked(c["id"]):
            pw = p.power_of(c["id"])
            cost = eco.upgrade_cost(pw)
            if cost is None:
                ui.text(screen, "Μέγιστο power (11)!", (x0 + 18, y + 12), 17, YELLOW, bold=True)
            else:
                ui.icon(screen, "coins", x0 + 28, y + 22, 9)
                ui.text(screen, f"{k_sq}: αναβάθμιση σε Power {pw + 1} για {cost} coins", (x0 + 44, y + 12),
                        16, WHITE if p.coins >= cost else (255, 150, 150), bold=True)
        else:
            cost = eco.CREDIT_COST[c["rarity"]]
            target = c["id"] == p.credit_target
            ui.icon(screen, "credits", x0 + 28, y + 10, 9)
            msg = f"Credits: {p.credits}/{cost}" + ("  (ο στόχος σου)" if target else f"  •  {k_ok}: κάν' τον στόχο")
            ui.text(screen, msg, (x0 + 44, y), 16, ui.CREDIT_C, bold=True)
            price = eco.GEM_PRICE[c["rarity"]]
            ui.icon(screen, "gems", x0 + 28, y + 36, 9)
            ui.text(screen, f"{k_sq}: αγορά για {price} gems", (x0 + 44, y + 26), 16,
                    WHITE if p.gems >= price else (255, 150, 150))


def _lock(screen, x, y):
    pygame.draw.arc(screen, (230, 230, 240), (x - 9, y - 18, 18, 22), 0, 3.15, 4)
    pygame.draw.rect(screen, (230, 230, 240), (x - 13, y - 6, 26, 20), border_radius=4)
    pygame.draw.circle(screen, (40, 40, 50), (x, y + 3), 3)


def _attack_power(c):
    """Συνολική ζημιά μίας επίθεσης (αν πετύχουν όλα τα βλήματα)."""
    a = c["attack"]
    n = a.get("count", 1) if a["type"] in ("shot", "burst", "homing", "bounce", "flame") else 1
    return int(a.get("damage", 0) * n)


def _gradient(screen, top, bottom):
    for i in range(0, SCREEN_H, 4):
        t = i / SCREEN_H
        c = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        screen.fill(c, (0, i, SCREEN_W, 4))
