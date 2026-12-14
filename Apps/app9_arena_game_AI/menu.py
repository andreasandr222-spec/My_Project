"""Κεντρικό μενού: ο χαρακτήρας σου, τρόπαια, coins/gems/credits και τα κουμπιά του παιχνιδιού."""
import math

import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW, MODES
from characters import get_character, RARITY_COLORS
from art import draw_figure, darker
from controls import MENU_UP, MENU_DOWN, MENU_OK, MENU_BACK
import controls
import economy as eco
import admin
import images
import savegame
import ui

BTN_X, BTN_Y, BTN_W, BTN_H, BTN_GAP = 30, 112, 330, 46, 8


class MainMenuScene:
    def __init__(self, app):
        self.app = app
        self.sel = 0
        self.time = 0.0
        self.msg = None            # (κείμενο, χρόνος)
        self.items = self.build_items()

    def build_items(self):
        a = self.app
        p = a.profile
        gift = p.gift_day != savegame.today()
        road = len(p.road_unclaimed())
        items = [
            # (κείμενο, ενέργεια, ενεργό, σήμα/υπότιτλος)
            ("ΠΑΙΞΕ", a.play_last, True, "με bots"),
            ("Mode & Πίστα", a.open_map_select, True, ""),
            ("Χαρακτήρες", a.open_char_select, True, f"{len(p.unlocked)}/100"),
            ("Κατάστημα", a.open_shop, True, "Δώρο!" if gift else ""),
            ("Δρόμος Τροπαίων", a.open_trophy_road, True, f"{road} νέα!" if road else ""),
            ("LAN: Host (φιλοξενία)", a.open_lan_host, True, ""),
            ("LAN: Join (σύνδεση)", a.open_lan_join, True, ""),
            ("Επεξεργαστής πιστών", a.open_editor, True, ""),
            ("Ρυθμίσεις", a.open_settings, True, ""),
            ("Έξοδος", a.quit, True, ""),
        ]
        if admin.ENABLED:
            items.insert(1, ("ADMIN", a.open_admin, True, "cheats"))
        return items

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        n = len(self.items)
        if e.key in MENU_UP:
            self.sel = (self.sel - 1) % n
        elif e.key in MENU_DOWN:
            self.sel = (self.sel + 1) % n
        elif e.key in (pygame.K_TAB, pygame.K_c):
            self.app.open_char_select()
        elif e.key in MENU_OK:
            label, action, enabled, sub = self.items[self.sel]
            if enabled:
                action()
            else:
                self.msg = (f"Το «{label}» έρχεται στη {sub}", 2.5)
        elif e.key in MENU_BACK:
            self.sel = n - 1           # πήγαινε στο "Έξοδος"

    def update(self, dt):
        self.time += dt
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt)
            if self.msg[1] <= 0:
                self.msg = None
        if self.app.pending_chars:     # νέοι χαρακτήρες (από credits/αγώνα): γιορτή!
            chars, self.app.pending_chars = self.app.pending_chars, []
            self.app.show_rewards([("character", c) for c in chars], self.app.open_main_menu,
                                  title="Δρόμος Credits")

    # ---------- σχεδίαση ----------
    def draw(self, screen):
        a = self.app
        p = a.profile
        bg = images.scaled("menu_bg.png", SCREEN_W, SCREEN_H)
        if bg is not None:
            screen.blit(bg, (0, 0))
        else:
            ui.gradient(screen, (36, 52, 110), (12, 14, 34))
        # πάνω μπάρα
        ui.text(screen, "SPARK ARENA", (BTN_X, 14), 34, YELLOW, shadow=True, bold=True)
        ui.text(screen, p.name, (BTN_X, 60), 20, WHITE, shadow=True, bold=True)
        r = ui.pill(screen, BTN_X + 150, 58, "trophies", p.total_trophies(), w=130)
        x = ui.resource_bar(screen, p)
        if p.test_mode:
            ui.text(screen, "ΔΟΚΙΜΑΣΤΙΚΗ ΛΕΙΤΟΥΡΓΙΑ (χωρίς ανταμοιβές)", (x - 16, 16), 16,
                    (255, 120, 120), right=True, shadow=True, bold=True)
        # κουμπιά
        if admin.ENABLED:
            ui.text(screen, "ADMIN", (BTN_X + 240, 22), 22, (255, 90, 90), shadow=True, bold=True)
        for i, (label, _, enabled, sub) in enumerate(self.items):
            self.draw_button(screen, i, label, enabled, sub)
        self.draw_character(screen)
        self.draw_credits(screen)
        self.draw_mode_card(screen)
        if controls.has_controller():
            hint = "D-pad: επιλογή   X: OK   Τρίγωνο: χαρακτήρες   F11: πλήρης οθόνη"
        else:
            hint = "Βελάκια: επιλογή   Enter: OK   C: χαρακτήρες   F11: πλήρης οθόνη"
        ui.text(screen, hint, (BTN_X, SCREEN_H - 30), 17, (200, 200, 220), shadow=True)
        if self.msg:
            ui.toast(screen, self.msg[0], YELLOW)

    def draw_button(self, screen, i, label, enabled, sub):
        bh, gap = (BTN_H, BTN_GAP) if len(self.items) <= 10 else (BTN_H - 4, BTN_GAP - 3)
        y = BTN_Y + i * (bh + gap)
        rect = pygame.Rect(BTN_X, y, BTN_W, bh)
        oy = (bh - BTN_H) // 2          # κείμενο στο κέντρο και στα πιο μικρά κουμπιά
        sel = i == self.sel
        if i == 0:      # ΠΑΙΞΕ: μεγάλο κίτρινο
            base = (255, 200, 40) if sel else (220, 165, 30)
            pygame.draw.rect(screen, darker(base, 0.6), rect.move(0, 4), border_radius=12)
            pygame.draw.rect(screen, base, rect, border_radius=12)
            ui.text(screen, label, (rect.x + 20, rect.y + 6 + oy), 28, (50, 30, 0), bold=True)
            ui.text(screen, sub, (rect.right - 16, rect.y + 13 + oy), 18, (70, 45, 0), right=True, bold=True)
        else:
            col = (52, 62, 120) if enabled else (40, 42, 60)
            if sel:
                col = (78, 92, 170) if enabled else (60, 62, 84)
            pygame.draw.rect(screen, col, rect, border_radius=12)
            tc = WHITE if enabled else (130, 130, 150)
            ui.text(screen, label, (rect.x + 20, rect.y + 10 + oy), 21, tc, bold=True)
            if sub:
                badge = enabled and sub and not sub[0].isdigit()
                sc = (255, 90, 90) if badge else (170, 170, 200)
                ui.text(screen, sub, (rect.right - 14, rect.y + 13 + oy), 17, sc, right=True, bold=True)
        if sel:
            pulse = int(2 + 2 * math.sin(self.time * 6))
            pygame.draw.rect(screen, WHITE, rect.inflate(pulse + 4, pulse + 4), 3, border_radius=14)

    def draw_character(self, screen):
        a = self.app
        p = a.profile
        ch = get_character(a.selected_char)
        rc = RARITY_COLORS[ch["rarity"]]
        cx, cy = 790, 330
        # βάθρο
        pygame.draw.ellipse(screen, (20, 22, 44), (cx - 150, cy + 95, 300, 60))
        pygame.draw.ellipse(screen, rc, (cx - 150, cy + 95, 300, 60), 4)
        bob = math.sin(self.time * 2) * 6
        draw_figure(screen, cx, cy + bob, 95, ch, (math.sin(self.time * 0.7) * 0.6, 1), t=self.time)
        ui.text(screen, ch["name"], (cx, 112), 40, WHITE, center=True, shadow=True, bold=True)
        ui.text(screen, ch["rarity"], (cx, 150), 22, rc, center=True, shadow=True, bold=True)
        # power & τρόπαια του χαρακτήρα
        y = cy + 168
        pw = p.power_of(ch["id"])
        box = pygame.Rect(cx - 150, y, 140, 40)
        ui.panel(screen, box, (40, 30, 70), (200, 120, 255))
        ui.text(screen, f"Power {pw}", box.center, 22, (230, 200, 255), center=True, bold=True)
        box2 = pygame.Rect(cx + 10, y, 140, 40)
        ui.panel(screen, box2, (50, 36, 10), ui.TROPHY_C)
        ui.icon(screen, "trophies", box2.x + 24, box2.centery, 11)
        ui.text(screen, str(p.trophies_of(ch["id"])), (box2.x + 84, box2.centery), 22, WHITE,
                center=True, bold=True)

    def draw_credits(self, screen):
        p = self.app.profile
        info = p.credit_target_info()
        rect = pygame.Rect(SCREEN_W - 330, 80, 310, 92)
        ui.panel(screen, rect)
        ui.text(screen, "Δρόμος Credits", (rect.x + 14, rect.y + 8), 18, ui.CREDIT_C, bold=True)
        if not info:
            ui.text(screen, "Όλοι οι χαρακτήρες ξεκλείδωτοι!", (rect.x + 14, rect.y + 44), 18, WHITE)
            return
        ch, cost = info
        rc = RARITY_COLORS[ch["rarity"]]
        pygame.draw.circle(screen, darker(rc, 0.5), (rect.right - 40, rect.y + 46), 28)
        draw_figure(screen, rect.right - 40, rect.y + 48, 18, ch, (0, 1), t=self.time)
        ui.text(screen, ch["name"], (rect.x + 14, rect.y + 32), 18, rc, bold=True)
        bar = pygame.Rect(rect.x + 14, rect.y + 60, 220, 18)
        pygame.draw.rect(screen, (50, 50, 70), bar, border_radius=9)
        fill = bar.copy()
        fill.width = int(bar.width * min(1.0, p.credits / cost))
        pygame.draw.rect(screen, ui.CREDIT_C, fill, border_radius=9)
        ui.text(screen, f"{p.credits}/{cost}", bar.center, 15, WHITE, center=True, bold=True)

    def draw_mode_card(self, screen):
        m = self.app.last_map()
        if not m:
            return
        mode = self.app.prefs.get("last_mode") if self.app.prefs.get("last_map") == m.path else m.mode
        name, col = MODES.get(mode, ("", WHITE))
        rect = pygame.Rect(SCREEN_W - 330, SCREEN_H - 230, 310, 180)
        ui.panel(screen, rect, border=col, width=3)
        ui.text(screen, name, (rect.x + 14, rect.y + 8), 22, col, bold=True)
        ui.text(screen, m.name, (rect.x + 14, rect.y + 36), 18, WHITE)
        img = m.preview(self.app.theme_for(m), 150, 110)
        r = img.get_rect(bottomright=(rect.right - 14, rect.bottom - 12))
        screen.blit(img, r)
        diff = {"easy": "Εύκολα", "normal": "Κανονικά", "hard": "Δύσκολα"}.get(
            self.app.prefs.get("bot_difficulty", "normal"), "")
        ui.text(screen, f"Bots: {diff}", (rect.x + 14, rect.bottom - 34), 16, (200, 200, 220))
