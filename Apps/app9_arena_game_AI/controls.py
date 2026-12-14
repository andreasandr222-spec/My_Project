"""Χειρισμός: πληκτρολόγιο + controller (PS5 DualSense, PS4, Xbox, άλλα).

- Το controller αναγνωρίζεται αυτόματα (και όταν συνδεθεί/αποσυνδεθεί ενώ παίζεις).
- Το mapping των κουμπιών είναι στο controller.json (δημιουργείται αυτόματα δίπλα στο
  παιχνίδι/.exe την πρώτη φορά). Πάτα F1 μέσα στο παιχνίδι για να δεις τους αριθμούς
  των κουμπιών/αξόνων του controller σου, αν θέλεις να αλλάξεις κάτι.
- Στα μενού, τα κουμπιά του controller μετατρέπονται σε "εικονικά πλήκτρα"
  (βελάκια, Enter, Esc...), οπότε κάθε οθόνη δουλεύει αυτόματα και με controller.
- Touchpad (PS4/PS5): σύρε το δάχτυλο για να κινηθείς στα μενού, κλικ = επιλογή.
"""
import json
import math
import os

import pygame

from paths import user_path

try:  # GameController API του SDL: χρειάζεται για το touchpad του DualSense
    import pygame._sdl2.controller as _sdl_ctrl
except ImportError:  # pragma: no cover
    _sdl_ctrl = None

# Πλήκτρα πλοήγησης μενού
MENU_UP = (pygame.K_UP, pygame.K_w)
MENU_DOWN = (pygame.K_DOWN, pygame.K_s)
MENU_LEFT = (pygame.K_LEFT, pygame.K_a)
MENU_RIGHT = (pygame.K_RIGHT, pygame.K_d)
MENU_OK = (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE)
MENU_BACK = (pygame.K_ESCAPE, pygame.K_BACKSPACE)

CONFIG_PATH = user_path("controller.json")

DEFAULT_CONFIG = {
    "_οδηγίες": [
        "Αριθμοί κουμπιών/αξόνων ανά τύπο controller. Πάτα F1 στο παιχνίδι για να δεις",
        "ποιο νούμερο έχει κάθε κουμπί του δικού σου controller. null = δεν χρησιμοποιείται.",
        "Το attack γίνεται με τη σκανδάλη attack_trigger (άξονας) Ή με το κουμπί attack.",
        "Για να επανέλθουν οι αρχικές ρυθμίσεις, σβήσε αυτό το αρχείο."
    ],
    "deadzone": 0.25,
    "aim_deadzone": 0.4,
    "trigger_threshold": 0.3,
    "rumble": True,
    "touchpad_swipe": 0.14,
    "profiles": {
        "playstation": {
            "match": ["dualsense", "ps5", "ps4", "dualshock", "playstation", "wireless controller"],
            "axes": {"move_x": 0, "move_y": 1, "aim_x": 2, "aim_y": 3, "attack_trigger": 5},
            "buttons": {"attack": None, "super": 10, "pause": 6, "confirm": 0, "back": 1,
                        "prev": 9, "next": 10, "up": 11, "down": 12, "left": 13, "right": 14,
                        "touch_click": 15, "extra": 3, "extra2": 2, "extra3": 4}
        },
        "xbox": {
            "match": ["xbox", "xinput", "x-box"],
            "axes": {"move_x": 0, "move_y": 1, "aim_x": 2, "aim_y": 3, "attack_trigger": 5},
            "buttons": {"attack": None, "super": 5, "pause": 7, "confirm": 0, "back": 1,
                        "prev": 4, "next": 5, "up": None, "down": None, "left": None, "right": None,
                        "touch_click": None, "extra": 3, "extra2": 2, "extra3": 6}
        }
    },
    "default_profile": "playstation"
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                user = json.load(f)
            _merge(cfg, user)   # ό,τι λείπει από το αρχείο του χρήστη παίρνει την προεπιλογή
        except (OSError, ValueError) as e:
            print(f"[controls] Πρόβλημα στο controller.json ({e}) – χρησιμοποιώ τα προεπιλεγμένα")
    else:
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
        except OSError:
            pass
    return cfg


def _merge(base, user):
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v


class PlayerInput:
    """Τι θέλει να κάνει ο παίκτης σε αυτό το frame."""

    def __init__(self):
        self.move = (0.0, 0.0)
        self.aim = None          # (x, y) χειροκίνητη στόχευση (δεξί stick) ή None = auto-aim
        self.attack = False
        self.super = False


class Pad:
    def __init__(self, joy, cfg):
        self.joy = joy
        self.name = joy.get_name()
        self.id = joy.get_instance_id()
        low = self.name.lower()
        prof_name = cfg.get("default_profile", "playstation")
        for pname, prof in cfg["profiles"].items():
            if any(m in low for m in prof.get("match", [])):
                prof_name = pname
                break
        self.profile_name = prof_name
        self.profile = cfg["profiles"].get(prof_name) or next(iter(cfg["profiles"].values()))

    def axis(self, name):
        idx = self.profile["axes"].get(name)
        if idx is None or idx >= self.joy.get_numaxes():
            return 0.0
        return self.joy.get_axis(idx)

    def button(self, name):
        idx = self.profile["buttons"].get(name)
        if idx is None or idx >= self.joy.get_numbuttons():
            return False
        return bool(self.joy.get_button(idx))

    def menu_key(self, index):
        """Εικονικό πλήκτρο μενού για ένα κουμπί (ένα κουμπί μπορεί να έχει πολλούς ρόλους,
        π.χ. R1 = super στο παιχνίδι και 'επόμενο' στα μενού)."""
        names = {n for n, idx in self.profile["buttons"].items() if idx == index}
        for name, key in (("confirm", pygame.K_RETURN), ("touch_click", pygame.K_RETURN),
                          ("back", pygame.K_BACKSPACE), ("pause", pygame.K_ESCAPE),
                          ("extra", pygame.K_TAB), ("extra2", pygame.K_t), ("extra3", pygame.K_b),
                          ("prev", pygame.K_q), ("next", pygame.K_e)):
            if name in names:
                return key
        return None


class ControllerManager:
    NAV_FIRST_REPEAT = 0.38
    NAV_REPEAT = 0.12

    def __init__(self):
        pygame.joystick.init()
        self.cfg = load_config()
        self.pads = {}
        self.active = None
        self.toast = ""
        self.toast_timer = 0.0
        self.nav_dir = None
        self.nav_timer = 0.0
        self.gamecontrollers = {}      # για το touchpad
        self.touch_anchor = None
        if _sdl_ctrl:
            try:
                _sdl_ctrl.init()
            except pygame.error:
                pass
        for i in range(pygame.joystick.get_count()):
            self._add(i, announce=False)

    # ---------- σύνδεση / αποσύνδεση ----------
    def _add(self, index, announce=True):
        try:
            joy = pygame.joystick.Joystick(index)
            joy.init()
        except pygame.error:
            return
        if joy.get_instance_id() in self.pads:
            return
        pad = Pad(joy, self.cfg)
        self.pads[pad.id] = pad
        self.active = pad
        if _sdl_ctrl:
            try:
                if _sdl_ctrl.is_controller(index):
                    self.gamecontrollers[pad.id] = _sdl_ctrl.Controller(index)
            except (pygame.error, AttributeError):
                pass
        if announce:
            self._toast(f"Controller συνδέθηκε: {pad.name}")

    def _toast(self, msg):
        self.toast, self.toast_timer = msg, 3.0

    @property
    def connected(self):
        return self.active is not None

    # ---------- γεγονότα ----------
    def handle_event(self, e):
        """Επιστρέφει λίστα με εικονικά KEYDOWN για τα μενού (ή [] αν δεν αφορά controller)."""
        out = []
        if e.type == pygame.JOYDEVICEADDED:
            self._add(e.device_index)
        elif e.type == pygame.JOYDEVICEREMOVED:
            pad = self.pads.pop(e.instance_id, None)
            gc = self.gamecontrollers.pop(e.instance_id, None)
            if gc:
                try:
                    gc.quit()
                except (pygame.error, AttributeError):
                    pass
            if pad:
                self._toast(f"Controller αποσυνδέθηκε: {pad.name}")
            if self.active is pad:
                self.active = next(iter(self.pads.values()), None)
        elif e.type == pygame.JOYBUTTONDOWN:
            pad = self.pads.get(e.instance_id)
            if pad:
                self.active = pad
                key = pad.menu_key(e.button)
                if key:
                    out.append(_key(key))
        elif e.type == pygame.CONTROLLERTOUCHPADDOWN:
            self.touch_anchor = (e.x, e.y)
        elif e.type == pygame.CONTROLLERTOUCHPADUP:
            self.touch_anchor = None
        elif e.type == pygame.CONTROLLERTOUCHPADMOTION and self.touch_anchor:
            # σύρσιμο δαχτύλου: κάθε "βήμα" κινεί μία θέση στο μενού
            ax, ay = self.touch_anchor
            dx, dy = e.x - ax, (e.y - ay) * 0.5     # το touchpad είναι πιο φαρδύ απ' ό,τι ψηλό
            step = self.cfg.get("touchpad_swipe", 0.14)
            if max(abs(dx), abs(dy)) > step:
                if abs(dx) >= abs(dy):
                    out.append(_key(pygame.K_RIGHT if dx > 0 else pygame.K_LEFT))
                else:
                    out.append(_key(pygame.K_DOWN if dy > 0 else pygame.K_UP))
                self.touch_anchor = (e.x, e.y)
        elif e.type in (pygame.JOYAXISMOTION, pygame.JOYHATMOTION):
            pad = self.pads.get(e.instance_id)
            if pad and (e.type == pygame.JOYHATMOTION or abs(e.value) > 0.5):
                self.active = pad
        return out

    def update(self, dt):
        """Κάθε frame: πλοήγηση μενού με D-pad/αριστερό stick (με επανάληψη όταν κρατάς πατημένο)."""
        self.toast_timer = max(0.0, self.toast_timer - dt)
        pad = self.active
        d = self._nav_direction(pad) if pad else None
        out = []
        if d is None:
            self.nav_dir = None
        elif d != self.nav_dir:
            self.nav_dir = d
            self.nav_timer = self.NAV_FIRST_REPEAT
            out.append(_key(d))
        else:
            self.nav_timer -= dt
            if self.nav_timer <= 0:
                self.nav_timer = self.NAV_REPEAT
                out.append(_key(d))
        return out

    def _nav_direction(self, pad):
        if pad.button("up"):
            return pygame.K_UP
        if pad.button("down"):
            return pygame.K_DOWN
        if pad.button("left"):
            return pygame.K_LEFT
        if pad.button("right"):
            return pygame.K_RIGHT
        if pad.joy.get_numhats() > 0:
            hx, hy = pad.joy.get_hat(0)
            if hy > 0:
                return pygame.K_UP
            if hy < 0:
                return pygame.K_DOWN
            if hx < 0:
                return pygame.K_LEFT
            if hx > 0:
                return pygame.K_RIGHT
        x, y = pad.axis("move_x"), pad.axis("move_y")
        if max(abs(x), abs(y)) > 0.6:
            if abs(x) > abs(y):
                return pygame.K_RIGHT if x > 0 else pygame.K_LEFT
            return pygame.K_DOWN if y > 0 else pygame.K_UP
        return None

    # ---------- παιχνίδι ----------
    def apply(self, inp):
        pad = self.active
        if not pad:
            return
        dz = self.cfg.get("deadzone", 0.25)
        mx, my = pad.axis("move_x"), pad.axis("move_y")
        if math.hypot(mx, my) > dz and inp.move == (0.0, 0.0):
            d = math.hypot(mx, my)
            inp.move = (mx / d, my / d)          # πλήρης ταχύτητα προς την κατεύθυνση του stick
        ax, ay = pad.axis("aim_x"), pad.axis("aim_y")
        d = math.hypot(ax, ay)
        if d > self.cfg.get("aim_deadzone", 0.4):
            # κρατάμε και το "πόσο" σπρώχνεις το stick (για βόμβες/άλματα: πιο μακριά)
            k = 1.0 / d if d > 0.95 else 1.0
            inp.aim = (ax * k, ay * k)
        thr = self.cfg.get("trigger_threshold", 0.3)
        if pad.axis("attack_trigger") > thr or pad.button("attack"):
            inp.attack = True
        if pad.button("super"):
            inp.super = True

    def rumble(self, low, high, ms):
        if self.active and self.cfg.get("rumble", True):
            try:
                self.active.joy.rumble(low, high, ms)
            except (pygame.error, AttributeError):
                pass

    # ---------- σχεδίαση: μήνυμα σύνδεσης + debug (F1) ----------
    def draw_toast(self, screen):
        if self.toast_timer <= 0:
            return
        import ui
        w = screen.get_width()
        r = ui.text(screen, self.toast, (w / 2, 90), 22, (255, 255, 255), center=True, bold=True)
        bg = pygame.Surface(r.inflate(30, 14).size, pygame.SRCALPHA)
        bg.fill((0, 0, 0, 160))
        screen.blit(bg, r.inflate(30, 14))
        ui.text(screen, self.toast, (w / 2, 90), 22, (255, 255, 255), center=True, bold=True)

    def draw_debug(self, screen):
        import ui
        bg = pygame.Surface((540, 310), pygame.SRCALPHA)
        bg.fill((0, 0, 0, 200))
        screen.blit(bg, (20, 80))
        y = 90
        if not self.pads:
            ui.text(screen, "Δεν βρέθηκε controller. Σύνδεσέ το με USB ή Bluetooth.", (30, y), 18)
            return
        pad = self.active
        j = pad.joy
        ui.text(screen, f"{pad.name}  (προφίλ: {pad.profile_name})", (30, y), 18, bold=True)
        y += 28
        axes = "  ".join(f"{i}:{j.get_axis(i):+.2f}" for i in range(j.get_numaxes()))
        ui.text(screen, f"Άξονες  {axes}", (30, y), 16)
        y += 26
        pressed = [str(i) for i in range(j.get_numbuttons()) if j.get_button(i)]
        ui.text(screen, f"Πατημένα κουμπιά: {', '.join(pressed) or '-'}", (30, y), 16)
        y += 26
        if j.get_numhats():
            ui.text(screen, f"D-pad (hat): {j.get_hat(0)}", (30, y), 16)
            y += 26
        y += 6
        ui.text(screen, "Τρέχον mapping (ενέργεια: αριθμός κουμπιού):", (30, y), 15, (200, 200, 200))
        y += 22
        items = list(pad.profile["buttons"].items())
        for i, (name, idx) in enumerate(items):
            ui.text(screen, f"{name}: {idx}", (30 + (i % 3) * 165, y + (i // 3) * 20), 15,
                    (200, 200, 200))
        ui.text(screen, "F1: κλείσιμο  •  αλλαγές στο controller.json", (30, 352), 15,
                (255, 215, 70))


def _key(k):
    # pad=True: το "πλήκτρο" ήρθε από το controller (π.χ. στο πληκτρολόγιο οθόνης: X = πάτα το κουμπί)
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0, pad=True)


# Ένας κοινός διαχειριστής για όλο το παιχνίδι (δημιουργείται από το main.App)
manager = None


def init():
    global manager
    manager = ControllerManager()
    return manager


def read_keyboard():
    keys = pygame.key.get_pressed()
    inp = PlayerInput()
    inp.move = (float(keys[pygame.K_d] - keys[pygame.K_a]),
                float(keys[pygame.K_s] - keys[pygame.K_w]))
    inp.attack = bool(keys[pygame.K_j])
    inp.super = bool(keys[pygame.K_k])
    return inp


def read_input():
    """Πληκτρολόγιο + controller μαζί: μπορείς να χρησιμοποιείς όποιο θέλεις."""
    inp = read_keyboard()
    if manager:
        manager.apply(inp)
    return inp


def rumble(low, high, ms):
    if manager:
        manager.rumble(low, high, ms)


def has_controller():
    return bool(manager and manager.connected)


def button_held(name):
    """Είναι πατημένο τώρα το κουμπί του controller με αυτό το όνομα (π.χ. "confirm", "extra2");"""
    if manager and manager.active:
        return manager.active.button(name)
    return False


def from_pad(e):
    return bool(getattr(e, "pad", False))
