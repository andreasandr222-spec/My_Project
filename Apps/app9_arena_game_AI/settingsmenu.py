"""Ρυθμίσεις: όνομα, θέμα, δυσκολία bots, πλήρης οθόνη, ήχος/μουσική, δόνηση, δοκιμαστική λειτουργία,
χειρισμός, διαγραφή προόδου."""
import pygame

from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW, THEMES
from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK, MENU_BACK
import audio
import controls
import savegame
import ui

DIFFS = [("easy", "Εύκολα"), ("normal", "Κανονικά"), ("hard", "Δύσκολα")]
MAX_NAME = 14


class SettingsScene:
    def __init__(self, app):
        self.app = app
        self.sel = 0
        self.reset_armed = 0.0     # διαγραφή προόδου: χρειάζεται 2ο πάτημα
        self.msg = None
        self.time = 0.0

    def rows(self):
        a = self.app
        theme = "Αυτόματο (της πίστας)" if a.theme == "auto" else THEMES[a.theme]["name"]
        diff = dict(DIFFS).get(a.prefs.get("bot_difficulty", "normal"), "Κανονικά")
        return [
            ("name", "Όνομα παίκτη", a.profile.name),
            ("theme", "Θέμα χρωμάτων πίστας", theme),
            ("diff", "Δυσκολία bots", diff),
            ("full", "Πλήρης οθόνη (F11)", "Ναι" if a.fullscreen else "Όχι"),
            ("music", "Μουσική", "Ναι" if a.prefs.get("music", True) else "Όχι"),
            ("music_volume", "Ένταση μουσικής", a.prefs.get("music_volume", 5)),
            ("sfx_volume", "Ένταση εφέ", a.prefs.get("sfx_volume", 7)),
            ("rumble", "Δόνηση controller", "Ναι" if a.prefs.get("rumble", True) else "Όχι"),
            ("test", "Δοκιμαστική λειτουργία", "Ναι – όλοι ανοιχτοί, χωρίς ανταμοιβές"
             if a.profile.test_mode else "Όχι"),
            ("help", "Χειρισμός (πλήκτρα & controller)", ""),
            ("reset", "Διαγραφή προόδου", "Πάτα ξανά για ΔΙΑΓΡΑΦΗ!" if self.reset_armed > 0 else ""),
            ("back", "Πίσω", ""),
        ]

    def handle_event(self, e):
        if e.type != pygame.KEYDOWN:
            return
        a = self.app
        rows = self.rows()
        key = rows[self.sel][0]
        if e.key in MENU_UP:
            self.sel = (self.sel - 1) % len(rows)
        elif e.key in MENU_DOWN:
            self.sel = (self.sel + 1) % len(rows)
        elif e.key in MENU_LEFT or e.key in MENU_RIGHT or e.key in MENU_OK:
            step = -1 if e.key in MENU_LEFT else 1
            self.change(key, step, e.key in MENU_OK)
        elif e.key in MENU_BACK:
            a.open_main_menu()
        if key != "reset":
            self.reset_armed = 0.0

    def change(self, key, step, ok):
        a = self.app
        if key == "name" and ok:
            from osk import TextInputScene

            def done(value):
                if value:
                    a.profile.name = value[:MAX_NAME]
                    a.save_profile()
                a.scene = self
            a.scene = TextInputScene(a, "Όνομα παίκτη", a.profile.name, done, max_len=MAX_NAME)
        elif key == "theme":
            a.cycle_theme(step)
        elif key == "diff":
            keys = [k for k, _ in DIFFS]
            cur = a.prefs.get("bot_difficulty", "normal")
            i = keys.index(cur) if cur in keys else 1
            a.prefs["bot_difficulty"] = keys[(i + step) % len(keys)]
            a.save_prefs()
        elif key == "full":
            a.toggle_fullscreen()
        elif key == "music":
            a.prefs["music"] = not a.prefs.get("music", True)
            audio.apply_prefs(a.prefs)
            if a.prefs["music"]:
                audio.restart_music()
            a.save_prefs()
        elif key in ("music_volume", "sfx_volume"):
            v = int(a.prefs.get(key, 5)) + step
            a.prefs[key] = (v % 11) if ok else max(0, min(10, v))
            audio.apply_prefs(a.prefs)
            if key == "sfx_volume":
                audio.play("coin")
            a.save_prefs()
        elif key == "rumble":
            a.prefs["rumble"] = not a.prefs.get("rumble", True)
            a.pads.cfg["rumble"] = a.prefs["rumble"]
            if a.prefs["rumble"]:
                controls.rumble(0.6, 0.6, 250)
            a.save_prefs()
        elif key == "help" and ok:
            a.open_help(lambda: setattr(a, "scene", self))
        elif key == "test":
            a.profile.test_mode = not a.profile.test_mode
            a.save_prefs()
        elif key == "reset" and ok:
            if self.reset_armed > 0:
                old = a.profile
                a.profile = savegame.Profile()
                a.profile.test_mode = old.test_mode
                a.profile.name = old.name
                a.save_profile()
                self.reset_armed = 0.0
                self.msg = ("Η πρόοδος διαγράφηκε – ξεκινάς από την αρχή", 3.0)
            else:
                self.reset_armed = 3.0
        elif key == "back" and ok:
            a.open_main_menu()

    def update(self, dt):
        self.time += dt
        self.reset_armed = max(0.0, self.reset_armed - dt)
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt)
            if self.msg[1] <= 0:
                self.msg = None

    def draw(self, screen):
        ui.gradient(screen, (30, 50, 80), (10, 14, 28))
        ui.text(screen, "ΡΥΘΜΙΣΕΙΣ", (SCREEN_W / 2, 50), 40, WHITE, center=True, shadow=True, bold=True)
        x, w = 190, SCREEN_W - 380
        for i, (key, label, value) in enumerate(self.rows()):
            y = 92 + i * 49
            rect = pygame.Rect(x, y, w, 44)
            sel = i == self.sel
            danger = key == "reset"
            col = (70, 84, 150) if sel else (40, 48, 86)
            if danger and sel:
                col = (140, 50, 50)
            ui.panel(screen, rect, col, WHITE if sel else (80, 90, 140), width=3 if sel else 2)
            ui.text(screen, label, (x + 20, y + 9), 21, WHITE, bold=True)
            vcol = YELLOW
            if key == "test" and self.app.profile.test_mode:
                vcol = (255, 130, 130)
            if danger:
                vcol = (255, 120, 120)
            if key in ("music_volume", "sfx_volume"):
                bx = rect.right - 20 - 10 * 22
                for k in range(10):
                    pygame.draw.rect(screen, YELLOW if k < value else (70, 74, 110),
                                     (bx + k * 22, y + 12, 18, 20), border_radius=4)
                ui.text(screen, str(value), (bx - 14, y + 10), 20, YELLOW, right=True, bold=True)
                if sel:
                    ui.arrow(screen, (bx - 50, y + 22), "left", 8)
                    ui.arrow(screen, (rect.right - 8, y + 22), "right", 8)
            elif value:
                txt = f"<  {value}  >" if sel and key in ("theme", "diff", "full", "test", "music", "rumble") else value
                ui.text(screen, txt, (rect.right - 20, y + 10), 20, vcol, right=True, bold=True)
        if controls.has_controller():
            hint = "Πάνω/Κάτω: επιλογή   Αριστερά/Δεξιά ή X: αλλαγή   O: πίσω"
        else:
            hint = "Πάνω/Κάτω: επιλογή   Αριστερά/Δεξιά ή Enter: αλλαγή   Esc: πίσω"
        ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 30), 17, (210, 210, 220), center=True, shadow=True)
        if self.msg:
            ui.toast(screen, self.msg[0], YELLOW, y=SCREEN_H - 75)


# =====================================================================
#   Χειρισμός: όλα τα πλήκτρα και τα κουμπιά σε μία οθόνη
# =====================================================================
HELP = [
    ("ΣΤΟΝ ΑΓΩΝΑ", [
        ("Κίνηση", "WASD", "Αριστερό stick"),
        ("Επίθεση (auto-aim)", "J", "R2"),
        ("Στόχευση με το χέρι", "-", "Δεξί stick (+ R2)"),
        ("Super", "K", "R1"),
        ("Παύση", "Esc", "Options"),
        ("Arena Ball: σουτ", "άφησε & ξαναπάτα J", "άφησε & ξαναπάτα R2"),
    ]),
    ("ΣΤΑ ΜΕΝΟΥ", [
        ("Επιλογή", "Βελάκια", "D-pad / touchpad"),
        ("ΟΚ / Πίσω", "Enter / Esc", "X / O"),
        ("Καρτέλες", "Q / E", "L1 / R1"),
        ("Χαρακτήρες", "C / Tab", "Τρίγωνο"),
        ("Αναβάθμιση / θέμα", "T", "Τετράγωνο"),
        ("Δυσκολία bots", "B", "Create"),
    ]),
    ("EDITOR ΠΙΣΤΩΝ", [
        ("Βάψιμο (κράτα & κινήσου)", "Space", "X"),
        ("Σβήσιμο / αναίρεση", "Delete / Z", "Τετράγωνο / O"),
        ("Πλακάκι", "Q / E ή 1-9", "L1 / R1"),
        ("Πινέλο / συμμετρία", "B / M", "Create / Τρίγωνο"),
    ]),
    ("ΠΑΝΤΟΥ", [
        ("Πλήρης οθόνη", "F11", "-"),
        ("Έλεγχος controller", "F1", "-"),
    ]),
]


class HelpScene:
    def __init__(self, app, back):
        self.app = app
        self.back = back

    def handle_event(self, e):
        if e.type == pygame.KEYDOWN and (e.key in MENU_BACK or e.key in MENU_OK):
            self.back()

    def update(self, dt):
        pass

    def draw(self, screen):
        ui.gradient(screen, (30, 50, 80), (10, 14, 28))
        ui.text(screen, "ΧΕΙΡΙΣΜΟΣ", (SCREEN_W / 2, 34), 36, WHITE, center=True, shadow=True, bold=True)
        c1, c2, c3 = 70, 560, 900
        ui.text(screen, "Πληκτρολόγιο", (c2, 72), 20, (150, 220, 255), bold=True)
        ui.text(screen, "Controller (PS5)", (c3, 72), 20, (150, 220, 255), bold=True)
        y = 104
        for title, rows in HELP:
            ui.text(screen, title, (c1, y), 19, YELLOW, bold=True)
            y += 27
            for label, kb, pad in rows:
                ui.text(screen, label, (c1 + 16, y), 17, WHITE)
                ui.text(screen, kb, (c2, y), 17, (230, 230, 240), bold=True)
                ui.text(screen, pad, (c3, y), 17, (230, 230, 240), bold=True)
                y += 23
            y += 8
        ui.text(screen, "Enter / Esc: πίσω", (SCREEN_W / 2, SCREEN_H - 22), 17, (210, 210, 220), center=True,
                shadow=True)
