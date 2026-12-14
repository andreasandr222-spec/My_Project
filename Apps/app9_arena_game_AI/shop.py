"""Κατάστημα: δώρο ημέρας, προσφορά χαρακτήρα της ημέρας, κουτιά, coins και αγορά χαρακτήρων."""
import math

import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW
from characters import get_character, RARITY_COLORS
from art import draw_figure, darker
from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK, MENU_BACK
import controls
import economy as eco
import savegame
import ui

COLS = 4
CARD_W, CARD_H = 288, 220
GAP = 14
LEFT = (SCREEN_W - (COLS * CARD_W + (COLS - 1) * GAP)) // 2
TOP = 110
NAMES = {"coins": "coins", "gems": "gems", "credits": "credits"}


class ShopScene:
    def __init__(self, app, sel=0):
        self.app = app
        self.sel = sel
        self.time = 0.0
        self.confirm = None        # δείκτης κάρτας που περιμένει επιβεβαίωση
        self.msg = None
        self.build()

    def build(self):
        """Κάθε κάρτα: dict(title, kind, price=(νόμισμα, ποσό) ή None, ...)."""
        p = self.app.profile
        day = savegame.today()
        cards = []
        gk, gv = eco.daily_gift(day)
        cards.append({"id": "gift", "title": "Δώρο ημέρας", "reward": (gk, gv), "price": None,
                      "done": p.gift_day == day})
        offer = eco.daily_offer(day, p.locked_ids()) if not p.test_mode else None
        if offer and p.offer_day != day:
            cards.append({"id": "offer", "title": "Προσφορά ημέρας", "reward": ("character", offer[0]),
                          "price": ("coins", offer[1])})
        else:
            cards.append({"id": "offer", "title": "Προσφορά ημέρας", "reward": None, "price": None,
                          "done": True})
        for kind, cur, amount in eco.SHOP_BOXES:
            cards.append({"id": kind, "title": eco.BOXES[kind]["name"], "reward": (kind, 1),
                          "price": (cur, amount)})
        gems, coins = eco.SHOP_COIN_PACK
        cards.append({"id": "coinpack", "title": "Πακέτο coins", "reward": ("coins", coins),
                      "price": ("gems", gems)})
        cards.append({"id": "chars", "title": "Χαρακτήρες με gems", "reward": None, "price": None})
        self.cards = cards
        self.sel = min(self.sel, len(cards) - 1)

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        n = len(self.cards)
        if self.confirm is not None:
            if e.key in MENU_OK:
                self.buy(self.cards[self.confirm])
            self.confirm = None
            return
        if e.key in MENU_LEFT:
            self.sel = (self.sel - 1) % n
        elif e.key in MENU_RIGHT:
            self.sel = (self.sel + 1) % n
        elif e.key in MENU_UP:
            self.sel = self.sel - COLS if self.sel >= COLS else self.sel
        elif e.key in MENU_DOWN:
            self.sel = min(n - 1, self.sel + COLS)
        elif e.key in MENU_OK:
            c = self.cards[self.sel]
            if c["id"] == "chars":
                self.app.open_char_select(back=lambda: self.app.open_shop())
            elif c.get("done"):
                self.msg = ("Ξανά αύριο!", 2.0)
            elif c["price"] is None:
                self.buy(c)
            elif getattr(self.app.profile, c["price"][0]) < c["price"][1]:
                self.msg = (f"Δεν έχεις αρκετά {NAMES[c['price'][0]]}", 2.0)
            else:
                self.confirm = self.sel
        elif e.key in MENU_BACK:
            self.app.open_main_menu()

    def buy(self, c):
        a = self.app
        p = a.profile
        if c["price"] and not p.pay(*c["price"]):
            self.msg = ("Δεν έχεις αρκετά", 2.0)
            return
        kind, val = c["reward"]
        notes = []
        if c["id"] == "gift":
            p.gift_day = savegame.today()
        if c["id"] == "offer":
            p.offer_day = savegame.today()
        if kind in eco.BOXES:
            items, notes = p.open_box(kind)
            a.save_profile()
            a.show_rewards(items, self._back, box=kind)
            return
        p.add(kind, val, notes)
        a.save_profile()
        items = [(kind, val)] + [n for n in notes if n[0] == "character" and n[1] != val]
        a.show_rewards(items, self._back, title=c["title"])

    def _back(self):
        self.app.scene = ShopScene(self.app, self.sel)

    def update(self, dt):
        self.time += dt
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt)
            if self.msg[1] <= 0:
                self.msg = None

    def draw(self, screen):
        ui.gradient(screen, (70, 40, 100), (16, 12, 34))
        ui.text(screen, "ΚΑΤΑΣΤΗΜΑ", (30, 22), 38, WHITE, shadow=True, bold=True)
        ui.resource_bar(screen, self.app.profile)
        for i, c in enumerate(self.cards):
            x = LEFT + (i % COLS) * (CARD_W + GAP)
            y = TOP + (i // COLS) * (CARD_H + GAP)
            self.draw_card(screen, c, pygame.Rect(x, y, CARD_W, CARD_H), i == self.sel)
        if controls.has_controller():
            hint = "D-pad: επιλογή   X: αγορά   O: πίσω"
        else:
            hint = "Βελάκια: επιλογή   Enter: αγορά   Esc: πίσω"
        ui.text(screen, hint, (30, SCREEN_H - 30), 17, (210, 210, 220), shadow=True)
        if self.confirm is not None:
            c = self.cards[self.confirm]
            cur, amount = c["price"]
            ui.dim(screen, 170)
            box = pygame.Rect(0, 0, 620, 200)
            box.center = (SCREEN_W // 2, SCREEN_H // 2)
            ui.panel(screen, box, border=YELLOW, width=3)
            ui.text(screen, f"Αγορά: {c['title']}", (box.centerx, box.y + 46), 28, WHITE, center=True, bold=True)
            ui.icon(screen, cur, box.centerx - 60, box.y + 100, 14)
            ui.text(screen, f"{amount} {NAMES[cur]}", (box.centerx + 10, box.y + 100), 26, WHITE,
                    center=True, bold=True)
            ui.text(screen, "X / Enter: ναι      O / Esc: όχι", (box.centerx, box.y + 156), 22, YELLOW,
                    center=True, bold=True)
        if self.msg:
            ui.toast(screen, self.msg[0], (255, 150, 120))

    def draw_card(self, screen, c, rect, selected):
        done = c.get("done")
        col = (48, 40, 86) if not done else (34, 32, 48)
        ui.panel(screen, rect, col, YELLOW if selected else (110, 90, 160), width=4 if selected else 2)
        ui.text(screen, c["title"], (rect.x + 16, rect.y + 10), 22, WHITE if not done else (140, 140, 160),
                bold=True)
        cx, cy = rect.x + 70, rect.y + 112
        reward = c["reward"]
        if c["id"] == "chars":
            for k, cid in enumerate(("nightglass", "omega_prime", "frost_archer")):
                try:
                    ch = get_character(cid)
                except KeyError:
                    continue
                draw_figure(screen, rect.x + 80 + k * 64, cy - 10, 24, ch, (0, 1), t=self.time + k)
            ui.text(screen, "Δες τους κλειδωμένους και", (rect.x + 16, rect.bottom - 62), 16, (220, 220, 235))
            ui.text(screen, "αγόρασε με gems (Τετράγωνο/T)", (rect.x + 16, rect.bottom - 40), 16, (220, 220, 235))
            return
        if reward is None:
            ui.text(screen, "Ξανά αύριο!", rect.center, 24, (150, 150, 170), center=True, bold=True)
            return
        kind, val = reward
        if kind == "character":
            ch = get_character(val)
            rc = RARITY_COLORS[ch["rarity"]]
            pygame.draw.circle(screen, darker(rc, 0.45), (cx, cy), 52)
            pygame.draw.circle(screen, rc, (cx, cy), 52, 3)
            draw_figure(screen, cx, cy + 4, 32, ch, (0, 1), t=self.time)
            ui.text(screen, ch["name"], (rect.x + 136, rect.y + 76), 18, WHITE, bold=True)
            ui.text(screen, ch["rarity"], (rect.x + 136, rect.y + 100), 16, rc, bold=True)
        else:
            bob = math.sin(self.time * 3) * 3 if selected else 0
            ui.icon(screen, kind, cx, cy + bob, 36)
            label = eco.BOXES[kind]["name"] if kind in eco.BOXES else f"+{val} {NAMES.get(kind, kind)}"
            ui.text(screen, label, (rect.x + 136, rect.y + 84), 19, WHITE, bold=True)
            if kind in eco.BOXES:
                n = eco.BOXES[kind]["rolls"]
                ui.text(screen, f"{n}x ανταμοιβές" if n > 1 else "1 ανταμοιβή", (rect.x + 136, rect.y + 110),
                        15, (200, 200, 220))
        # τιμή
        price = c["price"]
        pr = pygame.Rect(rect.right - 150, rect.bottom - 52, 136, 40)
        if done:
            ui.text(screen, "Πάρθηκε" if c["id"] == "gift" else "", pr.center, 20, (140, 200, 140),
                    center=True, bold=True)
        elif price is None:
            pygame.draw.rect(screen, (60, 180, 90), pr, border_radius=12)
            ui.text(screen, "ΔΩΡΕΑΝ", pr.center, 22, WHITE, center=True, bold=True)
        else:
            cur, amount = price
            afford = getattr(self.app.profile, cur) >= amount
            pygame.draw.rect(screen, (60, 120, 200) if afford else (80, 60, 70), pr, border_radius=12)
            ui.icon(screen, cur, pr.x + 22, pr.centery, 11)
            ui.text(screen, str(amount), (pr.right - 14, pr.y + 7), 22, WHITE if afford else (255, 140, 140),
                    right=True, bold=True)
