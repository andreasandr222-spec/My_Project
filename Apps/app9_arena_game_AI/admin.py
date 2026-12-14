"""ADMIN έκδοση του Spark Arena (SparkArenaAdmin.exe / python main_admin.py).

- Δική της πρόοδος: save_admin.json (η κανονική σου πρόοδος στο save.json ΔΕΝ αλλάζει).
- Την πρώτη φορά: όλοι οι χαρακτήρες ανοιχτοί, όλοι power 11, πολλά coins/gems.
- Μενού ADMIN: αλλάζεις coins, gems, credits, τρόπαια, power, ξεκλείδωμα,
  cheats στους αγώνες με bots (αθάνατος, super πάντα γεμάτο, άπειρες σφαίρες, ζημιά, ταχύτητα, bots)
  και τα νούμερα κάθε χαρακτήρα (ζωή, ταχύτητα, εμβέλεια, ζημιά...).
- Τα cheats και οι αλλαγές χαρακτήρων αποθηκεύονται στο admin.json.
- Στο LAN τα cheats είναι ΚΛΕΙΣΤΑ (δίκαιο παιχνίδι).
"""
import copy
import json
import math
import os

import pygame

from paths import user_path
from characters import CHARACTERS, RARITY_COLORS, get_character
import economy as eco

ENABLED = False
PATH = user_path("admin.json")
SAVE_NAME = "save_admin.json"

DMG_STEPS = [1, 2, 5, 10, 100]
SPEED_STEPS = [1.0, 1.25, 1.5, 2.0]
BOT_MODES = [("normal", "Κανονικά"), ("passive", "Δεν επιτίθενται"), ("frozen", "Ακίνητα")]
DEFAULTS = {"god": False, "super_full": False, "ammo": False, "dmg": 1, "speed": 1.0,
            "bots": "normal", "characters": {}}

data = copy.deepcopy(DEFAULTS)
live = {}          # τα cheats του τωρινού αγώνα (άδειο = κανένα· π.χ. στο LAN)
_ORIGINAL = {c["id"]: copy.deepcopy(c) for c in CHARACTERS}

# πεδία που αλλάζεις σε κάθε χαρακτήρα: (κλειδί, κείμενο, βήμα, ελάχιστο, μέγιστο)
FIELDS = [
    ("hp", "Ζωή", 100, 100, 50000),
    ("speed", "Ταχύτητα", 10, 60, 600),
    ("range", "Εμβέλεια (τετράγωνα)", 0.5, 1.0, 20.0),
    ("reload", "Επαναφόρτιση σφαίρας (δευτ.)", 0.1, 0.1, 5.0),
    ("attack.damage", "Ζημιά επίθεσης", 20, 0, 20000),
    ("attack.count", "Σφαίρες ανά βολή", 1, 1, 20),
    ("super.damage", "Ζημιά super", 50, 0, 50000),
    ("super_hits", "Χτυπήματα για γέμισμα super", 1, 1, 30),
]


def enable():
    """Καλείται από το main_admin.py πριν ξεκινήσει το παιχνίδι."""
    global ENABLED
    ENABLED = True
    import savegame
    savegame.PATH = user_path(SAVE_NAME)
    load()


# ---------------- αποθήκευση ----------------
def load():
    global data
    data = copy.deepcopy(DEFAULTS)
    try:
        with open(PATH, encoding="utf-8") as f:
            user = json.load(f)
        for k in DEFAULTS:
            if k in user:
                data[k] = user[k]
    except (OSError, ValueError):
        pass
    if not isinstance(data.get("characters"), dict):
        data["characters"] = {}
    apply_overrides()


def save():
    tmp = PATH + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, PATH)
    except OSError as e:
        print(f"[admin] Δεν αποθηκεύτηκε το admin.json: {e}")


# ---------------- χαρακτήρες ----------------
def _get(c, key):
    if key == "range":
        return c["attack"].get("range", c["range"])
    if "." in key:
        a, b = key.split(".")
        return c[a].get(b)
    return c.get(key)


def _set(c, key, value):
    if key == "range":
        c["range"] = value
        if "range" in c["attack"]:
            c["attack"]["range"] = value
    elif "." in key:
        a, b = key.split(".")
        c[a][b] = value
    else:
        c[key] = value


def has_field(cid, key):
    return _get(_ORIGINAL[cid], key) is not None


def original(cid, key):
    return _get(_ORIGINAL[cid], key)


def value(cid, key):
    return _get(get_character(cid), key)


def apply_overrides():
    """Γράφει τις αλλαγές του admin.json πάνω στους χαρακτήρες (τα dict του characters.py)."""
    for c in CHARACTERS:
        orig = _ORIGINAL[c["id"]]
        for key, *_ in FIELDS:
            if _get(orig, key) is not None:
                _set(c, key, copy.deepcopy(_get(orig, key)))
    for cid, changes in data["characters"].items():
        if cid not in _ORIGINAL:
            continue
        c = get_character(cid)
        for key, v in changes.items():
            if has_field(cid, key):
                _set(c, key, v)


def change_field(cid, key, steps):
    field = next(f for f in FIELDS if f[0] == key)
    _, _, step, lo, hi = field
    cur = value(cid, key)
    if cur is None:
        return
    new = min(hi, max(lo, cur + step * steps))
    if isinstance(step, int) and isinstance(original(cid, key), int):
        new = int(round(new))
    else:
        new = round(new, 2)
    ch = data["characters"].setdefault(cid, {})
    if new == original(cid, key):
        ch.pop(key, None)
    else:
        ch[key] = new
    if not ch:
        data["characters"].pop(cid, None)
    apply_overrides()
    save()


def reset_character(cid=None):
    if cid is None:
        data["characters"].clear()
    else:
        data["characters"].pop(cid, None)
    apply_overrides()
    save()


def changed_count():
    return len(data["characters"])


# ---------------- πρόοδος ----------------
def max_out(profile):
    """Όλοι οι χαρακτήρες ανοιχτοί, power 11, πολλά coins/gems."""
    for c in CHARACTERS:
        if c["id"] not in profile.unlocked:
            profile.unlocked.append(c["id"])
        profile.power[c["id"]] = eco.MAX_POWER
    profile.coins = max(profile.coins, 1_000_000)
    profile.gems = max(profile.gems, 100_000)
    profile.credit_target = None


def prepare_save():
    """Πριν φορτωθεί η πρόοδος: αν δεν υπάρχει ακόμα save_admin.json, φτιάξε ένα «γεμάτο»."""
    import savegame
    if os.path.exists(savegame.PATH):
        return
    p = savegame.Profile()
    max_out(p)
    try:
        p.save()
    except OSError:
        pass


def lock_all(profile):
    """Μόνο οι αρχικοί χαρακτήρες ανοιχτοί (για να δοκιμάσεις την πρόοδο από την αρχή)."""
    profile.unlocked = list(eco.START_CHARACTERS)
    if profile.selected not in profile.unlocked:
        profile.selected = profile.unlocked[0]
    profile.credit_target = None
    profile._fix_target()


# ---------------- cheats στον αγώνα ----------------
def start_match(game):
    """Ο αγώνας ξεκινάει: ενεργοποίησε τα cheats (μόνο στην Admin έκδοση και όχι στο LAN)."""
    global live
    live = {}
    if ENABLED and not game.config.lan:
        live = {k: data[k] for k in ("god", "super_full", "ammo", "dmg", "speed", "bots")}


def active_labels():
    out = []
    if live.get("god"):
        out.append("Αθάνατος")
    if live.get("super_full"):
        out.append("Super γεμάτο")
    if live.get("ammo"):
        out.append("Άπειρες σφαίρες")
    if live.get("dmg", 1) != 1:
        out.append(f"Ζημιά x{live['dmg']}")
    if live.get("speed", 1.0) != 1.0:
        out.append(f"Ταχύτητα x{live['speed']:g}")
    if live.get("bots", "normal") != "normal":
        out.append("Bots: " + dict(BOT_MODES)[live["bots"]])
    return out


def player_dmg():
    return live.get("dmg", 1) if live else 1


def player_speed():
    return live.get("speed", 1.0) if live else 1.0


def god():
    return bool(live) and live.get("god", False)


def bots_mode():
    return live.get("bots", "normal") if live else "normal"


def after_update(game):
    """Κάθε frame του αγώνα (μετά την ενημέρωση των παικτών)."""
    if not live:
        return
    p = game.player
    if p is None or not p.alive:
        return
    if live.get("super_full"):
        p.super_charge = 1.0
    if live.get("ammo"):
        p.ammo = float(p.max_ammo)


def draw_hud(screen, game):
    if not live:
        return
    labels = active_labels()
    if not labels:
        return
    import ui
    ui.text(screen, "ADMIN: " + " • ".join(labels), (14, 74), 15, (255, 120, 120), shadow=True, bold=True)


# =====================================================================
#   Μενού ADMIN
# =====================================================================
ROW_Y, ROW_H, ROW_STEP, VISIBLE = 96, 40, 45, 11


def _list_draw(screen, rows, sel, top, x, w, value_col):
    import ui
    from settings import WHITE
    for i in range(top, min(len(rows), top + VISIBLE)):
        key, label, val = rows[i][:3]
        y = ROW_Y + (i - top) * ROW_STEP
        rect = pygame.Rect(x, y, w, ROW_H)
        s = i == sel
        col = (70, 84, 150) if s else (40, 48, 86)
        if key in ("reset", "lock") and s:
            col = (140, 50, 50)
        ui.panel(screen, rect, col, WHITE if s else (80, 90, 140), width=3 if s else 2)
        ui.text(screen, label, (x + 18, y + 8), 19, WHITE, bold=True)
        if val != "":
            txt = f"<  {val}  >" if s and rows[i][3] else str(val)
            ui.text(screen, txt, (rect.right - 18, y + 8), 19, value_col(key, val), right=True, bold=True)
    if top > 0:
        ui.arrow(screen, (x + w // 2, ROW_Y - 12), "up", 9)
    if top + VISIBLE < len(rows):
        ui.arrow(screen, (x + w // 2, ROW_Y + VISIBLE * ROW_STEP + 4), "down", 9)


def _scroll(sel, top):
    if sel < top:
        return sel
    if sel >= top + VISIBLE:
        return sel - VISIBLE + 1
    return top


class AdminScene:
    def __init__(self, app):
        self.app = app
        self.sel = 0
        self.top = 0
        self.armed = (None, 0.0)       # επικίνδυνες ενέργειες: χρειάζονται 2ο πάτημα
        self.msg = None
        self.time = 0.0

    def rows(self):
        a = self.app
        p = a.profile
        cid = a.selected_char
        name = get_character(cid)["name"]
        powers = {p.power_of(c["id"]) for c in CHARACTERS}
        on = lambda k: "Ναι" if data[k] else "Όχι"  # noqa: E731
        armed = lambda k, t: "Πάτα ξανά για επιβεβαίωση!" if self.armed[0] == k else t  # noqa: E731
        # (κλειδί, κείμενο, τιμή, αλλάζει με αριστερά/δεξιά)
        return [
            ("coins", "Coins (X: +100.000)", f"{p.coins:,}".replace(",", "."), True),
            ("gems", "Gems (X: +10.000)", f"{p.gems:,}".replace(",", "."), True),
            ("credits", "Credits", p.credits, True),
            ("trophies", f"Τρόπαια: {name}", p.trophies_of(cid), True),
            ("power", f"Power: {name}", p.power_of(cid), True),
            ("power_all", "Power ΟΛΩΝ των χαρακτήρων", powers.pop() if len(powers) == 1 else "διάφορα", True),
            ("unlock", "Ξεκλείδωσε όλους τους χαρακτήρες", f"{len(p.unlocked)}/{len(CHARACTERS)}", False),
            ("lock", "Κλείδωσε όλους (μόνο οι 3 αρχικοί)", armed("lock", ""), False),
            ("road", "Δρόμος Τροπαίων: πάρε ό,τι έχει ανοίξει", f"{len(p.road_unclaimed())} διαθέσιμα", False),
            ("gift", "Ξαναπάρε το δώρο ημέρας & προσφορά", "", False),
            ("god", "Cheat: Αθάνατος", on("god"), True),
            ("super_full", "Cheat: Super πάντα γεμάτο", on("super_full"), True),
            ("ammo", "Cheat: Άπειρες σφαίρες", on("ammo"), True),
            ("dmg", "Cheat: Η ζημιά σου", f"x{data['dmg']}", True),
            ("speed", "Cheat: Η ταχύτητά σου", f"x{data['speed']:g}", True),
            ("bots", "Cheat: Bots", dict(BOT_MODES).get(data["bots"], "Κανονικά"), True),
            ("chars", "Επεξεργασία χαρακτήρων (ζωή, ζημιά...)",
             f"{changed_count()} αλλαγμένοι" if changed_count() else "", False),
            ("reset", "Γέμισε ξανά τα πάντα (όλοι ανοιχτοί, power 11)", armed("reset", ""), False),
            ("back", "Πίσω", "", False),
        ]

    def handle_event(self, e):
        from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK, MENU_BACK
        if e.type != pygame.KEYDOWN:
            return
        rows = self.rows()
        key = rows[self.sel][0]
        if e.key in MENU_UP:
            self.sel = (self.sel - 1) % len(rows)
        elif e.key in MENU_DOWN:
            self.sel = (self.sel + 1) % len(rows)
        elif e.key in MENU_LEFT or e.key in MENU_RIGHT or e.key in MENU_OK:
            self.change(key, -1 if e.key in MENU_LEFT else 1, e.key in MENU_OK)
        elif e.key in MENU_BACK:
            self.app.open_main_menu()
            return
        self.top = _scroll(self.sel, self.top)
        if self.armed[0] != key:
            self.armed = (None, 0.0)

    def say(self, text):
        self.msg = (text, 2.5)

    def change(self, key, step, ok):
        a = self.app
        p = a.profile
        cid = a.selected_char
        import audio
        if key == "coins":
            p.coins = max(0, p.coins + (100_000 if ok else 1000 * step))
        elif key == "gems":
            p.gems = max(0, p.gems + (10_000 if ok else 100 * step))
        elif key == "credits":
            p.credits = max(0, p.credits + 100 * step)
            notes = []
            p.spend_credits(notes)
            a.queue_unlocks(notes)
        elif key == "trophies":
            p.trophies[cid] = max(0, p.trophies_of(cid) + 50 * step)
            p.best[cid] = max(p.best.get(cid, 0), p.trophies[cid])
        elif key == "power":
            p.power[cid] = (p.power_of(cid) % eco.MAX_POWER) + 1 if ok else \
                max(1, min(eco.MAX_POWER, p.power_of(cid) + step))
        elif key == "power_all":
            cur = max(p.power_of(c["id"]) for c in CHARACTERS)
            new = max(1, min(eco.MAX_POWER, cur + step))
            for c in CHARACTERS:
                p.power[c["id"]] = new
            self.say(f"Όλοι οι χαρακτήρες: Power {new}")
        elif key == "unlock" and ok:
            for c in CHARACTERS:
                if c["id"] not in p.unlocked:
                    p.unlocked.append(c["id"])
            p.credit_target = None
            audio.play("unlock")
            self.say("Όλοι οι χαρακτήρες ξεκλειδώθηκαν!")
        elif key == "lock" and ok:
            if self.armed[0] == "lock":
                lock_all(p)
                self.armed = (None, 0.0)
                self.say("Μόνο οι 3 αρχικοί χαρακτήρες είναι ανοιχτοί τώρα")
            else:
                self.armed = ("lock", 3.0)
                return
        elif key == "road" and ok:
            notes, got = [], []
            for i in p.road_unclaimed():
                r = p.claim_road(i, notes)
                if r:
                    got.append(r)
            if got:
                a.save_profile()
                boxes = [r for r in got if r[0] in eco.BOXES]
                for kind, _ in boxes:
                    items, n2 = p.open_box(kind)
                    notes += n2
                a.queue_unlocks(notes)
                self.say(f"Πήρες {len(got)} ανταμοιβές" + (f" ({len(boxes)} κουτιά άνοιξαν)" if boxes else ""))
            else:
                self.say("Δεν υπάρχουν διαθέσιμες – ανέβασε τρόπαια πρώτα")
        elif key == "gift" and ok:
            p.gift_day = 0
            p.offer_day = 0
            self.say("Το δώρο και η προσφορά της ημέρας είναι ξανά διαθέσιμα στο Κατάστημα")
        elif key in ("god", "super_full", "ammo"):
            data[key] = not data[key]
        elif key == "dmg":
            i = DMG_STEPS.index(data["dmg"]) if data["dmg"] in DMG_STEPS else 0
            data["dmg"] = DMG_STEPS[(i + step) % len(DMG_STEPS)]
        elif key == "speed":
            i = SPEED_STEPS.index(data["speed"]) if data["speed"] in SPEED_STEPS else 0
            data["speed"] = SPEED_STEPS[(i + step) % len(SPEED_STEPS)]
        elif key == "bots":
            keys = [k for k, _ in BOT_MODES]
            i = keys.index(data["bots"]) if data["bots"] in keys else 0
            data["bots"] = keys[(i + step) % len(keys)]
        elif key == "chars" and ok:
            a.scene = CharEditScene(a, self)
            return
        elif key == "reset" and ok:
            if self.armed[0] == "reset":
                max_out(p)
                self.armed = (None, 0.0)
                audio.play("unlock")
                self.say("Όλοι ανοιχτοί, όλοι power 11, πολλά coins και gems!")
            else:
                self.armed = ("reset", 3.0)
                return
        elif key == "back" and ok:
            a.open_main_menu()
            return
        else:
            return
        if key in ("god", "super_full", "ammo", "dmg", "speed", "bots"):
            save()
        else:
            a.save_profile()

    def update(self, dt):
        self.time += dt
        if self.armed[0]:
            t = self.armed[1] - dt
            self.armed = (self.armed[0], t) if t > 0 else (None, 0.0)
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt)
            if self.msg[1] <= 0:
                self.msg = None

    def draw(self, screen):
        import ui
        import controls
        from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW
        ui.gradient(screen, (70, 24, 40), (14, 8, 20))
        ui.text(screen, "ADMIN", (40, 22), 40, (255, 90, 90), shadow=True, bold=True)
        ui.text(screen, "τα cheats ισχύουν στους αγώνες με bots (όχι στο LAN)", (190, 38), 17,
                (230, 200, 210), shadow=True)
        ui.resource_bar(screen, self.app.profile)

        def vcol(key, val):
            if val in ("Ναι",) or (key in ("dmg", "speed") and val not in ("x1",)) or \
                    (key == "bots" and val != "Κανονικά"):
                return (120, 255, 140)
            if key in ("reset", "lock"):
                return (255, 120, 120)
            return YELLOW

        x, w = 190, SCREEN_W - 380
        _list_draw(screen, self.rows(), self.sel, self.top, x, w, vcol)
        if controls.has_controller():
            hint = "Πάνω/Κάτω: επιλογή   Αριστερά/Δεξιά: αλλαγή   X: ενέργεια   O: πίσω"
        else:
            hint = "Πάνω/Κάτω: επιλογή   Αριστερά/Δεξιά: αλλαγή   Enter: ενέργεια   Esc: πίσω"
        ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 30), 17, (220, 210, 220), center=True, shadow=True)
        if self.msg:
            ui.toast(screen, self.msg[0], YELLOW, y=SCREEN_H - 75)


class CharEditScene:
    """Αλλάζεις τα νούμερα κάθε χαρακτήρα. L1/R1 (ή Q/E): άλλος χαρακτήρας, Τρίγωνο/Tab: +10."""

    def __init__(self, app, back):
        self.app = app
        self.back = back
        ids = [c["id"] for c in CHARACTERS]
        cur = app.selected_char
        self.index = ids.index(cur) if cur in ids else 0
        self.sel = 0
        self.top = 0
        self.time = 0.0
        self.msg = None

    @property
    def cid(self):
        return CHARACTERS[self.index]["id"]

    def rows(self):
        cid = self.cid
        out = []
        for key, label, step, *_ in FIELDS:
            if has_field(cid, key):
                v = value(cid, key)
                out.append((key, label, f"{v:g}" if isinstance(v, float) else v, True))
        out += [("reset_one", "Επαναφορά αυτού του χαρακτήρα", "", False),
                ("reset_all", "Επαναφορά ΟΛΩΝ των χαρακτήρων",
                 f"{changed_count()} αλλαγμένοι" if changed_count() else "", False),
                ("back", "Πίσω", "", False)]
        return out

    def handle_event(self, e):
        from controls import MENU_UP, MENU_DOWN, MENU_LEFT, MENU_RIGHT, MENU_OK, MENU_BACK
        if e.type != pygame.KEYDOWN:
            return
        rows = self.rows()
        self.sel = min(self.sel, len(rows) - 1)
        key = rows[self.sel][0]
        n = len(CHARACTERS)
        if e.key == pygame.K_q:
            self.index = (self.index - 1) % n
        elif e.key == pygame.K_e:
            self.index = (self.index + 1) % n
        elif e.key == pygame.K_TAB:
            self.index = (self.index + 10) % n
        elif e.key in MENU_UP:
            self.sel = (self.sel - 1) % len(rows)
        elif e.key in MENU_DOWN:
            self.sel = (self.sel + 1) % len(rows)
        elif e.key in MENU_LEFT or e.key in MENU_RIGHT:
            if rows[self.sel][3]:
                change_field(self.cid, key, -1 if e.key in MENU_LEFT else 1)
        elif e.key in MENU_OK:
            if key == "reset_one":
                reset_character(self.cid)
                self.msg = ("Ο χαρακτήρας γύρισε στα αρχικά του νούμερα", 2.0)
            elif key == "reset_all":
                reset_character(None)
                self.msg = ("Όλοι οι χαρακτήρες γύρισαν στα αρχικά τους νούμερα", 2.0)
            elif key == "back":
                self.app.scene = self.back
            elif rows[self.sel][3]:
                change_field(self.cid, key, 1)
        elif e.key in MENU_BACK:
            self.app.scene = self.back
        self.sel = min(self.sel, len(self.rows()) - 1)
        self.top = _scroll(self.sel, self.top)

    def update(self, dt):
        self.time += dt
        if self.msg:
            self.msg = (self.msg[0], self.msg[1] - dt)
            if self.msg[1] <= 0:
                self.msg = None

    def draw(self, screen):
        import ui
        import controls
        from art import draw_figure, darker
        from characters import describe
        from settings import SCREEN_W, SCREEN_H, WHITE, YELLOW
        ui.gradient(screen, (70, 24, 40), (14, 8, 20))
        ch = CHARACTERS[self.index]
        cid = ch["id"]
        rc = RARITY_COLORS[ch["rarity"]]
        ui.text(screen, "ADMIN – ΧΑΡΑΚΤΗΡΕΣ", (40, 22), 34, (255, 90, 90), shadow=True, bold=True)
        # αριστερά: ο χαρακτήρας
        cx, cy = 200, 300
        pygame.draw.circle(screen, darker(rc, 0.45), (cx, cy), 120)
        pygame.draw.circle(screen, rc, (cx, cy), 120, 5)
        draw_figure(screen, cx, cy + 8, 70, ch, (math.sin(self.time) * 0.6, 1), t=self.time)
        ui.text(screen, ch["name"], (cx, cy + 140), 28, WHITE, center=True, shadow=True, bold=True)
        ui.text(screen, f"{ch['rarity']}   ({self.index + 1}/{len(CHARACTERS)})", (cx, cy + 176), 18, rc,
                center=True, bold=True)
        ui.arrow(screen, (cx - 150, cy), "left", 14)
        ui.arrow(screen, (cx + 150, cy), "right", 14)
        lr = "L1 / R1" if controls.has_controller() else "Q / E"
        ui.text(screen, f"{lr}: άλλος χαρακτήρας", (cx, cy + 206), 16, (220, 210, 220), center=True)
        ui.text(screen, ch["super"].get("name", "Super"), (cx, cy + 236), 17, YELLOW, center=True, bold=True)
        sup = describe(ch["super"])
        ui.text(screen, sup[:44] + ("…" if len(sup) > 44 else ""), (cx, cy + 260), 14, (220, 220, 230),
                center=True)

        def vcol(key, val):
            if key in dict((f[0], 1) for f in FIELDS) and data["characters"].get(cid, {}).get(key) is not None:
                return (120, 255, 140)       # αλλαγμένο
            return YELLOW

        x, w = 420, SCREEN_W - 460
        rows = self.rows()
        _list_draw(screen, rows, self.sel, self.top, x, w, vcol)
        for i, r in enumerate(rows):         # το αρχικό νούμερο δίπλα, όταν άλλαξε
            if not (self.top <= i < self.top + VISIBLE) or not r[3]:
                continue
            orig = original(cid, r[0])
            if data["characters"].get(cid, {}).get(r[0]) is not None:
                y = ROW_Y + (i - self.top) * ROW_STEP
                ui.text(screen, f"αρχικό: {orig:g}" if isinstance(orig, float) else f"αρχικό: {orig}",
                        (x + w - 230, y + 11), 15, (200, 190, 200), right=True)
        if controls.has_controller():
            hint = "Πάνω/Κάτω: επιλογή   Αριστερά/Δεξιά: αλλαγή   Τρίγωνο: +10 χαρακτήρες   O: πίσω"
        else:
            hint = "Πάνω/Κάτω: επιλογή   Αριστερά/Δεξιά: αλλαγή   Tab: +10 χαρακτήρες   Esc: πίσω"
        ui.text(screen, hint, (SCREEN_W / 2, SCREEN_H - 30), 17, (220, 210, 220), center=True, shadow=True)
        ui.text(screen, "Οι αλλαγές ισχύουν από τον επόμενο αγώνα. Αν αλλάξεις ζωή/ταχύτητα, στο LAN "
                "συνδέεσαι μόνο με Admin που έχει τις ίδιες αλλαγές.", (SCREEN_W / 2, SCREEN_H - 56), 14,
                (200, 170, 180), center=True)
        if self.msg:
            ui.toast(screen, self.msg[0], YELLOW, y=SCREEN_H - 95)
