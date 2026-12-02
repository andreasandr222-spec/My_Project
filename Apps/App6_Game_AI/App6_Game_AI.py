"""
ΔΙΑΣΤΗΜΙΚΗ ΟΔΥΣΣΕΙΑ  –  παιχνίδι δράσης (tkinter, μόνο standard library)

* 100 επίπεδα σε 10 τομείς, με αρχηγό στο τέλος κάθε τομέα
* 9 τύποι εχθρών, 10 αρχηγοί με διαφορετικές επιθέσεις
* Shop: 12 σκάφη, 10 όπλα, 8 αναβαθμίσεις (×20 επίπεδα), 6 drones, βόμβες
* Power-ups μέσα στο επίπεδο, αστέρια ανά επίπεδο, αυτόματη αποθήκευση
"""
import json
import math
import random
import time
import tkinter as tk
from pathlib import Path

W, H = 560, 720
FRAME = 1 / 60
SAVE = Path.home() / ".space_odyssey_save.json"
FONT = "Consolas"
GOLD, GREEN, RED, MUTED, WHITE = "#ffd166", "#4ade80", "#ff5577", "#8888a0", "#ffffff"
FINAL_LEVEL = 100

# ======================================================================
#  ΔΕΔΟΜΕΝΑ
# ======================================================================
SHIPS = [
    dict(id="s0", name="Σκαραβαίος", price=0, color="#4ade80", hull=0, speed=0.0, dmg=1.00, desc="Βασικό σκάφος"),
    dict(id="s1", name="Κομήτης", price=400, color="#38bdf8", hull=0, speed=1.2, dmg=1.00, desc="Πολύ γρήγορο"),
    dict(id="s2", name="Φρουρός", price=1200, color="#fbbf24", hull=2, speed=0.0, dmg=1.00, desc="+2 ζωές"),
    dict(id="s3", name="Φοίνικας", price=3000, color="#f472b6", hull=1, speed=0.6, dmg=1.05, desc="Ισορροπημένο"),
    dict(id="s4", name="Σέλας", price=7000, color="#a78bfa", hull=0, speed=0.6, dmg=1.12, desc="+12% ζημιά"),
    dict(id="s5", name="Τιτάνας", price=14000, color="#94a3b8", hull=4, speed=-0.4, dmg=1.05, desc="+4 ζωές, αργός"),
    dict(id="s6", name="Φάντασμα", price=28000, color="#e2e8f0", hull=1, speed=1.6, dmg=1.10, desc="Ταχύτατο"),
    dict(id="s7", name="Πυρσός", price=55000, color="#fb923c", hull=0, speed=0.0, dmg=1.25, desc="+25% ζημιά"),
    dict(id="s8", name="Αρχάγγελος", price=110000, color="#fde047", hull=3, speed=0.8, dmg=1.18, desc="Άγιο σκάφος"),
    dict(id="s9", name="Νόβα", price=220000, color="#22d3ee", hull=4, speed=0.8, dmg=1.30, desc="Αστρική ισχύς"),
    dict(id="s10", name="Πάνθεον", price=450000, color="#c084fc", hull=5, speed=1.2, dmg=1.40, desc="Θεϊκή τεχνολογία"),
    dict(id="s11", name="Δημιουργός", price=1000000, color="#ffffff", hull=7, speed=1.5, dmg=1.60, desc="Το απόλυτο σκάφος"),
]
WEAPONS = [
    dict(id="w0", name="Παλμικό", price=0, kind="pulse", dmg=1.0, delay=10, desc="1 βολή"),
    dict(id="w1", name="Δίδυμο", price=500, kind="twin", dmg=1.0, delay=10, desc="2 βολές"),
    dict(id="w2", name="Βεντάλια", price=1500, kind="spread", dmg=1.0, delay=11, desc="3 βολές σε βεντάλια"),
    dict(id="w3", name="Λέιζερ", price=4000, kind="laser", dmg=0.8, delay=5, desc="Γρήγορο, διαπερνά εχθρούς"),
    dict(id="w4", name="Πύραυλοι", price=9000, kind="missile", dmg=2.5, delay=22, desc="Αυτοκατευθυνόμενοι"),
    dict(id="w5", name="Πλάσμα", price=20000, kind="plasma", dmg=1.1, delay=10, desc="5 βολές"),
    dict(id="w6", name="Κύμα", price=40000, kind="wave", dmg=2.0, delay=16, desc="Φαρδύ κύμα που διαπερνά"),
    dict(id="w7", name="Τρι-Λέιζερ", price=80000, kind="trilaser", dmg=1.0, delay=5, desc="3 λέιζερ"),
    dict(id="w8", name="Κομήτης", price=160000, kind="comet", dmg=9.0, delay=28, desc="Τεράστια ζημιά, διαπερνά"),
    dict(id="w9", name="Θεϊκό Όπλο", price=350000, kind="divine", dmg=1.6, delay=7, desc="7 βολές + πύραυλοι"),
]
UPGRADES = [
    dict(id="dmg", name="Ισχύς Πυρός", base=150, growth=1.35, desc="+8% ζημιά ανά επίπεδο"),
    dict(id="rate", name="Ταχυβολία", base=150, growth=1.35, desc="-3% χρόνος ανάμεσα στις βολές"),
    dict(id="hull", name="Θωράκιση", base=200, growth=1.38, desc="+1 ζωή ανά 2 επίπεδα"),
    dict(id="speed", name="Κινητήρες", base=120, growth=1.32, desc="+4% ταχύτητα"),
    dict(id="magnet", name="Μαγνήτης", base=100, growth=1.30, desc="Τραβάει νομίσματα από πιο μακριά"),
    dict(id="coins", name="Κέρδη", base=250, growth=1.40, desc="+5% νομίσματα"),
    dict(id="shield", name="Ασπίδα", base=300, growth=1.40, desc="+1 ασπίδα (απορροφά χτύπημα) ανά 2 επίπεδα"),
    dict(id="crit", name="Κρίσιμο Χτύπημα", base=200, growth=1.38, desc="+2% πιθανότητα διπλής ζημιάς"),
]
UPG_MAX = 20
DRONES = [
    dict(id="d0", name="Σκοπευτής", price=3000, desc="Πυροβολεί μαζί σου"),
    dict(id="d1", name="Φρουρός Ασπίδας", price=8000, desc="Καταστρέφει εχθρικά πυρά κοντά του"),
    dict(id="d2", name="Μαγνητικός", price=12000, desc="Μεγάλο πεδίο έλξης νομισμάτων"),
    dict(id="d3", name="Γιατρός", price=25000, desc="Επισκευάζει +1 ζωή κάθε 25 δλ"),
    dict(id="d4", name="Βομβαρδιστής", price=60000, desc="Εκτοξεύει αυτοκατευθυνόμενους πυραύλους"),
    dict(id="d5", name="Πυρήνας Ισχύος", price=120000, desc="+15% ζημιά"),
]
BOMB_PRICE, BOMB_MAX = 150, 9

ETYPES = {
    "grunt": dict(hp=3, r=16, speed=1.6, val=4, color="#ff4d6d"),
    "zig": dict(hp=2, r=14, speed=2.4, val=5, color="#ff9f1c"),
    "tank": dict(hp=14, r=22, speed=0.9, val=14, color="#b24dff"),
    "kami": dict(hp=3, r=14, speed=3.4, val=7, color="#ffd166"),
    "sniper": dict(hp=6, r=16, speed=1.2, val=12, color="#38bdf8"),
    "splitter": dict(hp=8, r=20, speed=1.3, val=12, color="#4ade80"),
    "armored": dict(hp=10, r=20, speed=1.2, val=16, color="#9aa5b1"),
    "carrier": dict(hp=22, r=26, speed=0.7, val=26, color="#f472b6"),
    "mini": dict(hp=2, r=10, speed=2.2, val=2, color="#4ade80"),
}
ENEMY_ORDER = ["grunt", "zig", "tank", "kami", "sniper", "splitter", "armored", "carrier"]
ENEMY_WEIGHT = {"grunt": 4, "zig": 3, "tank": 2, "kami": 2, "sniper": 1, "splitter": 2, "armored": 2, "carrier": 1}

SECTORS = [  # όνομα τομέα, χρώμα φόντου, αρχηγός, χρώμα αρχηγού, επιθέσεις
    ("Ζώνη Αστεροειδών", "#05060f", "Φρουρός Αστεροειδών", "#ff4d6d", ["fan"]),
    ("Νεφέλωμα Ορίωνα", "#0a0618", "Σμήναρχος", "#ff9f1c", ["fan", "aim"]),
    ("Πεδίο Σιδήρου", "#0b1116", "Θωρακισμένος Λεβιάθαν", "#9aa5b1", ["aim", "rain"]),
    ("Κόκκινος Γίγαντας", "#180806", "Ο Σκορπιός", "#ff6b4a", ["fan", "ring"]),
    ("Σταθμοί Τροχιάς", "#06141a", "Κυνηγός Τροχιάς", "#38bdf8", ["aim", "spiral"]),
    ("Κυψέλη Σμήνους", "#0f1a08", "Μητέρα Σμήνους", "#84cc16", ["summon", "ring"]),
    ("Κοσμικός Τάφος", "#12081a", "Ο Τιτάνας", "#a78bfa", ["rain", "fan", "aim"]),
    ("Αυτοκρατορία", "#1a1606", "Ο Αυτοκράτορας", "#ffd166", ["spiral", "ring", "summon"]),
    ("Μαύρη Τρύπα", "#020204", "Μαύρο Φεγγάρι", "#e2e8f0", ["spiral", "rain", "aim", "ring"]),
    ("Πύλη του Δημιουργού", "#14001f", "Ο ΔΗΜΙΟΥΡΓΟΣ", "#ff2bd6",
     ["fan", "aim", "ring", "spiral", "rain", "summon"]),
]

DEFAULT = dict(coins=0, unlocked=1, stars={}, owned=["s0", "w0"], ship="s0", weapon="w0", up={},
               drones_owned=[], drones=[], bombs=3, won=False, auto=True, played=0.0)


def fmt(n):
    n = int(n)
    if n >= 1e9:
        return f"{n / 1e9:.2f}B"
    if n >= 1e6:
        return f"{n / 1e6:.2f}M"
    if n >= 1e4:
        return f"{n / 1e3:.1f}K"
    return str(n)


def load_data():
    d = json.loads(json.dumps(DEFAULT))
    try:
        saved = json.loads(SAVE.read_text(encoding="utf-8"))
        for k in d:
            if k in saved:
                d[k] = saved[k]
    except (OSError, ValueError, TypeError):
        pass
    return d


def mk_bullet(x, y, vx, vy, dmg, pierce=False, homing=False, r=3, color="#7cf7ff"):
    return dict(x=x, y=y, vx=vx, vy=vy, dmg=dmg, pierce=pierce, homing=homing, r=r, color=color, hits=set(), dead=False)


# ======================================================================
#  ΠΑΙΧΝΙΔΙ
# ======================================================================
class Game(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Διαστημική Οδύσσεια")
        self.resizable(False, False)
        self.canvas = tk.Canvas(self, width=W, height=H, bg="#05060f", highlightthickness=0)
        self.canvas.pack()
        self.keys = set()
        self.bind("<KeyPress>", self.on_press)
        self.bind("<KeyRelease>", lambda e: self.keys.discard(e.keysym.lower()))
        self.protocol("WM_DELETE_WINDOW", self.quit_game)

        self.d = load_data()
        self.state = "title"  # title | map | shop | play | paused | over | clear
        self.sel = min(self.d["unlocked"], FINAL_LEVEL)
        self.shop_tab = 0
        self.shop_sel = 0
        self.msg, self.msg_t, self.msg_col = "", 0, GOLD
        self.frame = 0
        self.level = 1
        self.stars = [[random.uniform(0, W), random.uniform(0, H), random.choice([0.5, 1, 2])] for _ in range(110)]
        self.sector, self.is_boss_level, self.spawn_gap = 0, False, 50
        self.bonus, self.last_stars = 0, 1
        self.reset_level_objects()
        self.last_time = time.time()
        self.acc = 0.0
        self.tick()

    # ---------- στατιστικά παίκτη ----------
    def ship(self):
        return next(s for s in SHIPS if s["id"] == self.d["ship"])

    def weapon(self):
        return next(w for w in WEAPONS if w["id"] == self.d["weapon"])

    def up(self, k):
        return self.d["up"].get(k, 0)

    def has_drone(self, did):
        return did in self.d["drones"]

    def max_hull(self):
        return 5 + self.ship()["hull"] + self.up("hull") // 2

    def move_speed(self):
        return (4.6 + self.ship()["speed"]) * (1 + 0.04 * self.up("speed"))

    def dmg_mult(self):
        m = self.ship()["dmg"] * (1 + 0.08 * self.up("dmg"))
        if self.has_drone("d5"):
            m *= 1.15
        if self.power_t > 0:
            m *= 2
        return m

    def fire_delay(self):
        d = self.weapon()["delay"] * (0.97 ** self.up("rate"))
        if self.rapid_t > 0:
            d /= 2
        return max(2, round(d))

    def magnet_radius(self):
        return 60 + 25 * self.up("magnet") + (130 if self.has_drone("d2") else 0)

    def save(self):
        try:
            SAVE.write_text(json.dumps(self.d, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def quit_game(self):
        self.save()
        self.destroy()

    def notify(self, text, col=GOLD):
        self.msg, self.msg_t, self.msg_col = text, 180, col

    # ---------- επίπεδο ----------
    def reset_level_objects(self):
        self.px, self.py = W / 2, H - 90
        self.bullets, self.enemies, self.ebullets = [], [], []
        self.coins, self.pickups, self.particles, self.drone_shots = [], [], [], []
        self.boss = None
        self.boss_spawned = False
        self.victory_t = 0
        self.cooldown = self.invuln = self.spawn_cd = 0
        self.shield_t = self.rapid_t = self.power_t = 0
        self.hull = self.max_hull()
        self.shield_pts = self.up("shield") // 2
        self.lost = 0
        self.earned = 0
        self.killed = 0
        self.spawned = 0
        self.n_total = 10
        self.banner, self.banner_text = 0, ""
        self.flash = 0
        self.drone_t = 0
        self.medic_t = 0
        self.bomb_ring = 0
        self.shake = 0

    def start_level(self, L):
        self.level = L
        self.reset_level_objects()
        sector = (L - 1) // 10
        self.is_boss_level = L % 10 == 0
        self.n_total = 12 + int(L * 0.5)
        if self.is_boss_level:
            self.n_total = max(6, self.n_total // 2)
        self.spawn_gap = max(14, int(55 - L * 0.4))
        self.spawn_cd = 60
        self.invuln = 90
        self.sector = sector
        self.banner = 180
        self.banner_text = f"ΕΠΙΠΕΔΟ {L}"
        self.state = "play"

    # ---------- είσοδος ----------
    def on_press(self, e):
        k = e.keysym.lower()
        self.keys.add(k)
        st = self.state
        if st == "title":
            if k in ("return", "space"):
                self.state = "map"
            elif k == "escape":
                self.quit_game()
        elif st == "map":
            self.map_key(k)
        elif st == "shop":
            self.shop_key(k)
        elif st == "play":
            if k == "p":
                self.state = "paused"
            elif k == "b":
                self.use_bomb()
            elif k == "f":
                self.d["auto"] = not self.d["auto"]
            elif k == "escape":
                self.save()
                self.state = "map"
        elif st == "paused":
            if k == "p":
                self.state = "play"
            elif k == "escape":
                self.save()
                self.state = "map"
        elif st in ("over", "clear") and k in ("return", "space", "escape"):
            self.state = "map"

    def map_key(self, k):
        mx = min(self.d["unlocked"], FINAL_LEVEL)
        if k == "left":
            self.sel = max(1, self.sel - 1)
        elif k == "right":
            self.sel = min(mx, self.sel + 1)
        elif k == "up":
            self.sel = max(1, self.sel - 5)
        elif k == "down":
            self.sel = min(mx, self.sel + 5)
        elif k == "prior":
            self.sel = max(1, self.sel - 10)
        elif k == "next":
            self.sel = min(mx, self.sel + 10)
        elif k in ("return", "space"):
            self.start_level(self.sel)
        elif k == "s":
            self.state = "shop"
        elif k == "escape":
            self.quit_game()

    # ---------- shop ----------
    def shop_items(self):
        tab = self.shop_tab
        if tab == 0:
            return [("ship", s) for s in SHIPS]
        if tab == 1:
            return [("weapon", w) for w in WEAPONS]
        if tab == 2:
            return [("upg", u) for u in UPGRADES]
        if tab == 3:
            return [("drone", dr) for dr in DRONES]
        return [("bomb", dict(id="bomb", name="Βόμβα (πλήκτρο B)", desc="Καθαρίζει τα πυρά και χτυπά όλους"))]

    SHOP_TABS = ["Σκάφη", "Όπλα", "Αναβαθμίσεις", "Drones", "Εφόδια"]

    def shop_key(self, k):
        items = self.shop_items()
        if k == "left":
            self.shop_tab = (self.shop_tab - 1) % len(self.SHOP_TABS)
            self.shop_sel = 0
        elif k in ("right", "tab"):
            self.shop_tab = (self.shop_tab + 1) % len(self.SHOP_TABS)
            self.shop_sel = 0
        elif k == "up":
            self.shop_sel = (self.shop_sel - 1) % len(items)
        elif k == "down":
            self.shop_sel = (self.shop_sel + 1) % len(items)
        elif k == "return":
            self.buy(items[self.shop_sel])
        elif k in ("escape", "s"):
            self.save()
            self.state = "map"

    def upg_cost(self, u):
        return int(u["base"] * u["growth"] ** self.up(u["id"]))

    def buy(self, item):
        kind, o = item
        d = self.d
        if kind in ("ship", "weapon"):
            if o["id"] in d["owned"]:
                d[kind] = o["id"]
                self.notify("Εξοπλίστηκε: " + o["name"], GREEN)
            elif d["coins"] >= o["price"]:
                d["coins"] -= o["price"]
                d["owned"].append(o["id"])
                d[kind] = o["id"]
                self.notify("Αγοράστηκε: " + o["name"], GREEN)
            else:
                self.notify("Δεν έχεις αρκετά νομίσματα!", RED)
        elif kind == "upg":
            lv, cost = self.up(o["id"]), self.upg_cost(o)
            if lv >= UPG_MAX:
                self.notify("Μέγιστο επίπεδο!")
            elif d["coins"] >= cost:
                d["coins"] -= cost
                d["up"][o["id"]] = lv + 1
                self.notify(f"{o['name']} → επίπεδο {lv + 1}", GREEN)
            else:
                self.notify("Δεν έχεις αρκετά νομίσματα!", RED)
        elif kind == "drone":
            if o["id"] in d["drones_owned"]:
                if o["id"] in d["drones"]:
                    d["drones"].remove(o["id"])
                    self.notify("Αφαιρέθηκε: " + o["name"])
                elif len(d["drones"]) >= 2:
                    self.notify("Μόνο 2 drones μαζί! Αφαίρεσε ένα πρώτα.", RED)
                else:
                    d["drones"].append(o["id"])
                    self.notify("Εξοπλίστηκε: " + o["name"], GREEN)
            elif d["coins"] >= o["price"]:
                d["coins"] -= o["price"]
                d["drones_owned"].append(o["id"])
                if len(d["drones"]) < 2:
                    d["drones"].append(o["id"])
                self.notify("Αγοράστηκε: " + o["name"], GREEN)
            else:
                self.notify("Δεν έχεις αρκετά νομίσματα!", RED)
        elif kind == "bomb":
            if d["bombs"] >= BOMB_MAX:
                self.notify(f"Μέγιστο {BOMB_MAX} βόμβες!")
            elif d["coins"] >= BOMB_PRICE:
                d["coins"] -= BOMB_PRICE
                d["bombs"] += 1
                self.notify("Αγόρασες βόμβα!", GREEN)
            else:
                self.notify("Δεν έχεις αρκετά νομίσματα!", RED)
        self.save()

    # ---------- εφέ ----------
    def explode(self, x, y, color, n=16):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(1, 5)
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s, random.randint(15, 35), color])

    # ---------- όπλα παίκτη ----------
    def roll(self, base):
        d = base * self.dmg_mult()
        if random.random() < 0.02 * self.up("crit"):
            d *= 2
        return d

    def fire(self):
        w = self.weapon()
        k, x, y, B = w["kind"], self.px, self.py - 22, self.bullets
        d = w["dmg"]
        if k == "pulse":
            B.append(mk_bullet(x, y, 0, -12, self.roll(d)))
        elif k == "twin":
            for ox in (-9, 9):
                B.append(mk_bullet(x + ox, y, 0, -12, self.roll(d)))
        elif k == "spread":
            for vx in (-2.5, 0, 2.5):
                B.append(mk_bullet(x, y, vx, -11.5, self.roll(d)))
        elif k == "plasma":
            for vx in (-4, -2, 0, 2, 4):
                B.append(mk_bullet(x, y, vx, -11, self.roll(d), color="#c084fc"))
        elif k == "laser":
            B.append(mk_bullet(x, y, 0, -18, self.roll(d), pierce=True, r=2, color="#22d3ee"))
        elif k == "trilaser":
            for ox in (-12, 0, 12):
                B.append(mk_bullet(x + ox, y, 0, -18, self.roll(d), pierce=True, r=2, color="#22d3ee"))
        elif k == "missile":
            for ox, vx in ((-12, -1.5), (12, 1.5)):
                B.append(mk_bullet(x + ox, y, vx, -6, self.roll(d), homing=True, r=4, color="#fb923c"))
        elif k == "wave":
            B.append(mk_bullet(x, y, 0, -9, self.roll(d), pierce=True, r=16, color="#38bdf8"))
        elif k == "comet":
            B.append(mk_bullet(x, y, 0, -8, self.roll(d), pierce=True, r=13, color="#fde047"))
        elif k == "divine":
            for vx in (-5, -3.3, -1.6, 0, 1.6, 3.3, 5):
                B.append(mk_bullet(x, y, vx, -12, self.roll(d), color="#ffd166"))
            if self.frame % 3 == 0:
                for ox, vx in ((-14, -1.5), (14, 1.5)):
                    B.append(mk_bullet(x + ox, y, vx, -6, self.roll(d * 1.4), homing=True, r=4, color="#fb923c"))

    def use_bomb(self):
        if self.d["bombs"] <= 0 or self.bomb_ring > 0:
            return
        self.d["bombs"] -= 1
        self.ebullets = []
        self.bomb_ring = 30
        self.shake = 14
        for en in self.enemies[:]:
            self.damage_enemy(en, 6 + self.level * 0.6)
        if self.boss:
            self.boss["hp"] -= 25 + self.level * 4

    # ---------- εχθροί ----------
    def scaled_hp(self, base):
        return base * (1 + 0.09 * (self.level - 1))

    def spawn_enemy(self, kind=None, x=None, y=-30):
        if kind is None:
            allowed = ENEMY_ORDER[:min(len(ENEMY_ORDER), 1 + self.sector)]
            kind = random.choices(allowed, [ENEMY_WEIGHT[a] for a in allowed])[0]
        spec = ETYPES[kind]
        hp = self.scaled_hp(spec["hp"])
        self.enemies.append(dict(
            kind=kind, x=x if x is not None else random.uniform(30, W - 30), y=y,
            vx=random.choice([-2.4, 2.4]), hp=hp, maxhp=hp, r=spec["r"], t=0,
            phase=random.uniform(0, math.tau), cd=random.randint(40, 120), hurt=0))

    def spawn_boss(self):
        L = self.level
        _, _, name, color, pats = SECTORS[self.sector]
        hp = 150 + L * L * 0.9
        self.boss = dict(x=W / 2, y=-90, hp=hp, maxhp=hp, t=0, name=name, color=color, pats=pats,
                         pi=0, cd=100, ang=0.0, r=50, hurt=0)
        self.boss_spawned = True
        self.banner, self.banner_text = 180, f"ΑΡΧΗΓΟΣ: {name}"

    def ebullet(self, x, y, vx, vy, r=5, color="#ff9f43"):
        self.ebullets.append([x, y, vx, vy, r, color])

    def aim(self, x, y, speed, spread=0.0):
        dx, dy = self.px - x, self.py - y
        a = math.atan2(dy, dx) + spread
        return math.cos(a) * speed, math.sin(a) * speed

    def damage_enemy(self, en, dmg):
        if en["kind"] == "armored":
            dmg *= 0.5
        en["hp"] -= dmg
        en["hurt"] = 4
        if en["hp"] <= 0 and en in self.enemies:
            self.kill_enemy(en)

    def coin_value(self, base):
        return max(1, int(round(base * (1 + 0.06 * self.level) * (1 + 0.05 * self.up("coins")))))

    def drop_coin(self, x, y, base):
        self.coins.append([x, y, self.coin_value(base)])

    def kill_enemy(self, en, reward=True):
        if en in self.enemies:
            self.enemies.remove(en)
        self.killed += 1
        self.explode(en["x"], en["y"], ETYPES[en["kind"]]["color"])
        if not reward:
            return
        if random.random() < 0.8:
            self.drop_coin(en["x"], en["y"], ETYPES[en["kind"]]["val"])
        if en["kind"] == "splitter":
            for ox in (-14, 14):
                self.spawn_enemy("mini", en["x"] + ox, en["y"])
        if random.random() < 0.06:
            kind = random.choice(["heart", "shield", "rapid", "power", "bomb"])
            self.pickups.append([en["x"], en["y"], kind])

    def update_enemy(self, en):
        L, spec = self.level, ETYPES[en["kind"]]
        en["t"] += 1
        en["hurt"] = max(0, en["hurt"] - 1)
        k = en["kind"]
        speed = spec["speed"] * (1 + L * 0.004)
        if k in ("grunt", "splitter"):
            en["y"] += speed
            en["x"] += math.sin(en["t"] / 25 + en["phase"]) * 1.2
            if k == "grunt" and en["y"] > 0 and random.random() < 0.004 + L * 0.00015:
                self.ebullet(en["x"], en["y"] + 16, 0, 4 + L * 0.01)
        elif k in ("zig", "mini"):
            en["y"] += speed
            en["x"] += en["vx"]
            if en["t"] % 45 == 0:
                en["vx"] *= -1
            if en["x"] < 20 or en["x"] > W - 20:
                en["vx"] *= -1
                en["x"] = max(20, min(W - 20, en["x"]))
        elif k == "tank":
            en["y"] += speed
            en["x"] += math.sin(en["t"] / 50 + en["phase"]) * 0.6
            en["cd"] -= 1
            if en["cd"] <= 0 and en["y"] > 0:
                en["cd"] = max(50, 110 - L)
                for s in (-0.3, 0, 0.3):
                    vx, vy = self.aim(en["x"], en["y"], 3.8, s)
                    self.ebullet(en["x"], en["y"] + 20, vx, vy)
        elif k == "kami":
            en["y"] += speed
            if en["y"] < H * 0.6:
                en["x"] += (self.px - en["x"]) * 0.025
        elif k == "sniper":
            if en["y"] < 110:
                en["y"] += 1.6
            else:
                en["x"] += max(-1.3, min(1.3, (self.px - en["x"]) * 0.05))
            en["cd"] -= 1
            if en["cd"] <= 0 and en["y"] > 20:
                en["cd"] = max(55, 120 - L)
                vx, vy = self.aim(en["x"], en["y"], 6)
                self.ebullet(en["x"], en["y"] + 14, vx, vy, 4, "#38bdf8")
        elif k == "armored":
            en["y"] += speed
            en["x"] += math.sin(en["t"] / 40 + en["phase"]) * 0.8
            en["cd"] -= 1
            if en["cd"] <= 0 and en["y"] > 0:
                en["cd"] = max(60, 120 - L)
                for ox in (-10, 10):
                    self.ebullet(en["x"] + ox, en["y"] + 18, 0, 4.2)
        elif k == "carrier":
            if en["y"] < 100:
                en["y"] += speed
            else:
                en["x"] += math.sin(en["t"] / 60 + en["phase"]) * 1.4
            en["cd"] -= 1
            if en["cd"] <= 0 and en["y"] > 20:
                en["cd"] = 180
                if len(self.enemies) < 14:
                    self.spawn_enemy("kami", en["x"], en["y"] + 20)

    # ---------- αρχηγός ----------
    def boss_attack(self, b):
        L, sec = self.level, self.sector
        pat = b["pats"][b["pi"] % len(b["pats"])]
        b["pi"] += 1
        x, y = b["x"], b["y"] + 30
        if pat == "fan":
            n = min(11, 5 + sec // 2 * 2)
            for i in range(n):
                a = math.pi / 2 + (i - (n - 1) / 2) * 0.22
                self.ebullet(x, y, math.cos(a) * 3.6, math.sin(a) * 3.6)
        elif pat == "aim":
            for s in (-0.18, 0, 0.18):
                vx, vy = self.aim(x, y, 5.2, s)
                self.ebullet(x, y, vx, vy, 5, "#ff5577")
        elif pat == "ring":
            n = 16 + sec
            b["ang"] += 0.3
            for i in range(n):
                a = b["ang"] + i * math.tau / n
                self.ebullet(x, y, math.cos(a) * 2.7, math.sin(a) * 2.7, 5, "#c084fc")
        elif pat == "spiral":
            for i in range(14):
                a = b["ang"] + i * 0.45
                self.ebullet(x, y, math.cos(a) * 3.0, math.sin(a) * 3.0 + 0.8, 4, "#fde047")
            b["ang"] += 0.9
        elif pat == "rain":
            for _ in range(9):
                self.ebullet(random.uniform(15, W - 15), 0, random.uniform(-0.4, 0.4), random.uniform(3.2, 5), 4, "#38bdf8")
        elif pat == "summon":
            if len(self.enemies) < 10:
                for ox in (-60, 60):
                    self.spawn_enemy(random.choice(["kami", "mini"]), x + ox, y)

    def update_boss(self):
        b = self.boss
        b["t"] += 1
        b["hurt"] = max(0, b["hurt"] - 1)
        phase2 = b["hp"] < b["maxhp"] * 0.5
        if b["y"] < 120:
            b["y"] += 1.6
            return
        spd = 1.5 if phase2 else 1.0
        b["x"] = W / 2 + math.sin(b["t"] / 70 * spd) * (W / 2 - 90)
        b["cd"] -= 1
        if b["cd"] <= 0:
            rate = max(34, 85 - self.sector * 4)
            b["cd"] = int(rate / (1.4 if phase2 else 1.0))
            self.boss_attack(b)

    def kill_boss(self):
        b = self.boss
        for _ in range(10):
            self.explode(b["x"] + random.uniform(-45, 45), b["y"] + random.uniform(-30, 30),
                         random.choice([GOLD, RED, WHITE]), 25)
        for _ in range(14):
            self.coins.append([b["x"] + random.uniform(-60, 60), b["y"] + random.uniform(-30, 30),
                               self.coin_value(40)])
        self.boss = None
        self.ebullets = []
        self.shake = 20
        self.victory_t = 170

    # ---------- τέλος επιπέδου ----------
    def level_clear(self):
        L = self.level
        stars = 3 if self.lost == 0 else (2 if self.lost <= 2 else 1)
        first = L >= self.d["unlocked"]
        bonus = int((100 + L * 45) * (1.0 if first else 0.5) * (1 + 0.05 * self.up("coins")))
        bonus *= 2 if self.is_boss_level else 1
        self.d["coins"] += bonus
        self.bonus = bonus
        self.last_stars = stars
        old = self.d["stars"].get(str(L), 0)
        self.d["stars"][str(L)] = max(old, stars)
        if first and L < FINAL_LEVEL:
            self.d["unlocked"] = L + 1
        if L == FINAL_LEVEL:
            self.d["won"] = True
        if self.sel == L and L < FINAL_LEVEL:
            self.sel = min(FINAL_LEVEL, max(self.sel, self.d["unlocked"]))
        self.state = "clear"
        self.save()

    def hit_player(self):
        if self.invuln > 0 or self.shield_t > 0 or self.state != "play":
            return
        if self.shield_pts > 0:
            self.shield_pts -= 1
            self.invuln = 50
            self.explode(self.px, self.py, "#38bdf8", 14)
            return
        self.hull -= 1
        self.lost += 1
        self.invuln = 110
        self.shake = 10
        self.explode(self.px, self.py, "#ffb347", 28)
        if self.hull <= 0:
            self.state = "over"
            self.save()

    # ---------- κύριο update ----------
    def step(self):
        self.frame += 1
        L = self.level
        self.d["played"] += FRAME
        k = self.keys
        sp = self.move_speed()
        dx = (1 if k & {"right", "d"} else 0) - (1 if k & {"left", "a"} else 0)
        dy = (1 if k & {"down", "s"} else 0) - (1 if k & {"up", "w"} else 0)
        if dx and dy:
            dx, dy = dx * 0.72, dy * 0.72
        self.px = max(20, min(W - 20, self.px + dx * sp))
        self.py = max(H * 0.35, min(H - 36, self.py + dy * sp * 0.9))

        self.cooldown -= 1
        if (("space" in k) or self.d["auto"]) and self.cooldown <= 0:
            self.fire()
            self.cooldown = self.fire_delay()
        for name in ("invuln", "shield_t", "rapid_t", "power_t", "banner", "flash", "bomb_ring", "shake"):
            setattr(self, name, max(0, getattr(self, name) - 1))

        # ροή επιπέδου
        if self.spawned < self.n_total:
            self.spawn_cd -= 1
            if self.spawn_cd <= 0:
                self.spawn_enemy()
                self.spawned += 1
                self.spawn_cd = self.spawn_gap
        elif not self.enemies:
            if self.is_boss_level and not self.boss_spawned:
                self.spawn_boss()
            elif not self.boss and self.victory_t == 0:
                self.victory_t = 120

        for en in self.enemies[:]:
            self.update_enemy(en)
            if en["y"] > H + 40:
                self.enemies.remove(en)
        if self.boss:
            self.update_boss()

        self.update_drones()

        # βολές παίκτη
        targets = self.enemies + ([self.boss] if self.boss else [])
        for b in self.bullets:
            if b["homing"] and targets:
                t = min(targets, key=lambda e: (e["x"] - b["x"]) ** 2 + (e["y"] - b["y"]) ** 2)
                ang = math.atan2(t["y"] - b["y"], t["x"] - b["x"])
                sp_b = 9
                cur = math.atan2(b["vy"], b["vx"])
                diff = (ang - cur + math.pi) % math.tau - math.pi
                cur += max(-0.12, min(0.12, diff))
                b["vx"], b["vy"] = math.cos(cur) * sp_b, math.sin(cur) * sp_b
            b["x"] += b["vx"]
            b["y"] += b["vy"]
            if b["y"] < -20 or b["y"] > H + 20 or b["x"] < -20 or b["x"] > W + 20:
                b["dead"] = True
                continue
            for en in self.enemies:
                if id(en) in b["hits"]:
                    continue
                if abs(b["x"] - en["x"]) < en["r"] + b["r"] and abs(b["y"] - en["y"]) < en["r"] + 8:
                    b["hits"].add(id(en))
                    self.explode(b["x"], b["y"], WHITE, 2)
                    self.damage_enemy(en, b["dmg"])
                    if not b["pierce"]:
                        b["dead"] = True
                        break
            if not b["dead"] and self.boss and id(self.boss) not in b["hits"]:
                bo = self.boss
                if abs(b["x"] - bo["x"]) < bo["r"] + b["r"] and abs(b["y"] - bo["y"]) < bo["r"] * 0.7:
                    bo["hp"] -= b["dmg"]
                    bo["hurt"] = 4
                    self.explode(b["x"], b["y"], WHITE, 2)
                    if b["pierce"]:
                        b["hits"].add(id(bo))
                        if b["r"] < 10:
                            b["dead"] = True
                    else:
                        b["dead"] = True
        self.bullets = [b for b in self.bullets if not b["dead"]]
        if self.boss and self.boss["hp"] <= 0:
            self.kill_boss()

        # εχθρικά πυρά
        kept = []
        shield_drone = self.drone_pos("d1")
        for eb in self.ebullets:
            eb[0] += eb[2]
            eb[1] += eb[3]
            if not (-30 < eb[0] < W + 30 and -30 < eb[1] < H + 30):
                continue
            if shield_drone and abs(eb[0] - shield_drone[0]) < 22 and abs(eb[1] - shield_drone[1]) < 22:
                self.explode(eb[0], eb[1], "#38bdf8", 3)
                continue
            if abs(eb[0] - self.px) < eb[4] + 8 and abs(eb[1] - self.py) < eb[4] + 12:
                self.hit_player()
                continue
            kept.append(eb)
        self.ebullets = kept

        # σύγκρουση εχθρών με παίκτη
        for en in self.enemies[:]:
            if abs(en["x"] - self.px) < en["r"] + 12 and abs(en["y"] - self.py) < en["r"] + 12:
                if en["kind"] in ("kami", "mini", "grunt", "zig"):
                    self.kill_enemy(en, reward=False)
                else:
                    en["hp"] -= 3
                    en["y"] -= 20
                self.hit_player()

        # νομίσματα
        kept, rad = [], self.magnet_radius()
        for c in self.coins:
            ddx, ddy = self.px - c[0], self.py - c[1]
            dist = math.hypot(ddx, ddy)
            if 0 < dist < rad:
                c[0] += ddx / dist * 8
                c[1] += ddy / dist * 8
            else:
                c[1] += 2
            if dist < 24:
                self.d["coins"] += c[2]
                self.earned += c[2]
            elif c[1] < H + 20:
                kept.append(c)
        self.coins = kept

        # power-ups
        kept = []
        for p in self.pickups:
            p[1] += 1.6
            if abs(p[0] - self.px) < 24 and abs(p[1] - self.py) < 24:
                self.collect(p[2])
            elif p[1] < H + 20:
                kept.append(p)
        self.pickups = kept

        for p in self.particles:
            p[0] += p[2]
            p[1] += p[3]
            p[4] -= 1
        self.particles = [p for p in self.particles if p[4] > 0]

        if self.victory_t > 0:
            self.victory_t -= 1
            if self.victory_t == 0 and self.state == "play":
                self.level_clear()

    def collect(self, kind):
        if kind == "heart":
            self.hull = min(self.max_hull(), self.hull + 1)
        elif kind == "shield":
            self.shield_t = 360
        elif kind == "rapid":
            self.rapid_t = 480
        elif kind == "power":
            self.power_t = 480
        elif kind == "bomb":
            self.d["bombs"] = min(BOMB_MAX, self.d["bombs"] + 1)

    # ---------- drones ----------
    def drone_pos(self, did):
        if did not in self.d["drones"]:
            return None
        slot = self.d["drones"].index(did)
        return (self.px + (-42 if slot == 0 else 42), self.py + 8 + math.sin(self.frame / 15 + slot) * 4)

    def update_drones(self):
        self.drone_t += 1
        for did in self.d["drones"]:
            pos = self.drone_pos(did)
            if did == "d0" and self.drone_t % 18 == 0:
                self.bullets.append(mk_bullet(pos[0], pos[1] - 8, 0, -11, self.roll(0.7), color="#4ade80"))
            elif did == "d4" and self.drone_t % 80 == 0:
                self.bullets.append(mk_bullet(pos[0], pos[1] - 8, 0, -6, self.roll(3), homing=True, r=4, color="#fb923c"))
            elif did == "d3":
                self.medic_t += 1
                if self.medic_t >= 1500:
                    self.medic_t = 0
                    self.hull = min(self.max_hull(), self.hull + 1)

    # ======================================================================
    #  ΣΧΕΔΙΑΣΗ
    # ======================================================================
    def text(self, x, y, s, size=12, color=WHITE, anchor="center", bold=True):
        self.canvas.create_text(x, y, text=s, fill=color, anchor=anchor,
                                font=(FONT, size, "bold" if bold else "normal"))

    def bg_color(self):
        lv = self.level if self.state in ("play", "paused", "over", "clear") else max(1, self.sel)
        return SECTORS[min(9, (lv - 1) // 10)][1]

    def draw_stars(self, move=True):
        c = self.canvas
        for s in self.stars:
            if move:
                s[1] += s[2] * 1.2
                if s[1] > H:
                    s[0], s[1] = random.uniform(0, W), 0
            shade = {0.5: "#3a3f66", 1: "#7a82b8", 2: "#ffffff"}[s[2]]
            c.create_rectangle(s[0], s[1], s[0] + s[2] + 0.5, s[1] + s[2] + 0.5, fill=shade, outline="")

    def draw_player(self):
        if self.invuln > 0 and (self.frame // 4) % 2:
            return
        c, x, y, s = self.canvas, self.px, self.py, self.ship()
        col = s["color"]
        sid = s["id"]
        wing = 16 + (6 if sid in ("s1", "s6", "s9", "s10", "s11") else 0) + (4 if sid in ("s5", "s8") else 0)
        c.create_polygon(x, y - 26, x + wing, y + 16, x + 5, y + 8, x - 5, y + 8, x - wing, y + 16,
                         fill=col, outline=WHITE)
        c.create_polygon(x, y - 14, x + 5, y + 4, x - 5, y + 4, fill="#05060f", outline="")
        fl = 6 + (self.frame % 6)
        c.create_polygon(x - 6, y + 10, x + 6, y + 10, x, y + 10 + fl, fill="#ffb347", outline="")
        if self.shield_t > 0:
            c.create_oval(x - 30, y - 30, x + 30, y + 30, outline="#38bdf8", width=3)
        elif self.shield_pts > 0:
            c.create_oval(x - 28, y - 28, x + 28, y + 28, outline="#38bdf8")
        for did in self.d["drones"]:
            px, py = self.drone_pos(did)
            col = {"d0": "#4ade80", "d1": "#38bdf8", "d2": GOLD, "d3": RED, "d4": "#fb923c", "d5": "#c084fc"}[did]
            c.create_oval(px - 8, py - 8, px + 8, py + 8, fill=col, outline=WHITE)
            if did == "d1":
                c.create_oval(px - 22, py - 22, px + 22, py + 22, outline="#38bdf8")

    def draw_enemy(self, en):
        c, x, y, k = self.canvas, en["x"], en["y"], en["kind"]
        col = "#ffffff" if (en["hurt"] and self.frame % 2) else ETYPES[k]["color"]
        if k in ("grunt", "zig"):
            c.create_polygon(x - 18, y - 12, x + 18, y - 12, x, y + 16, fill=col, outline=WHITE)
            c.create_oval(x - 4, y - 8, x + 4, y, fill=WHITE, outline="")
        elif k == "tank":
            c.create_polygon(x - 24, y - 6, x - 12, y - 18, x + 12, y - 18, x + 24, y - 6, x + 12, y + 18,
                             x - 12, y + 18, fill=col, outline=WHITE, width=2)
            c.create_oval(x - 6, y - 8, x + 6, y + 4, fill=WHITE, outline="")
        elif k == "kami":
            c.create_polygon(x, y + 18, x - 10, y - 14, x, y - 6, x + 10, y - 14, fill=col, outline=WHITE)
        elif k == "sniper":
            c.create_polygon(x, y - 16, x + 16, y + 10, x, y + 4, x - 16, y + 10, fill=col, outline=WHITE)
            c.create_line(x, y + 4, x, y + 22, fill=WHITE, width=2)
        elif k == "splitter":
            c.create_oval(x - 20, y - 20, x + 20, y + 20, fill=col, outline=WHITE, width=2)
            c.create_line(x - 20, y, x + 20, y, fill="#05060f", width=2)
        elif k == "armored":
            c.create_rectangle(x - 20, y - 16, x + 20, y + 16, fill=col, outline=WHITE, width=3)
            c.create_rectangle(x - 10, y - 8, x + 10, y + 8, fill="#05060f", outline="")
        elif k == "carrier":
            c.create_polygon(x - 28, y, x - 14, y - 20, x + 14, y - 20, x + 28, y, x + 14, y + 20, x - 14, y + 20,
                             fill=col, outline=WHITE, width=2)
            c.create_oval(x - 8, y - 8, x + 8, y + 8, fill="#05060f", outline=WHITE)
        else:
            c.create_oval(x - 10, y - 10, x + 10, y + 10, fill=col, outline=WHITE)
        if en["maxhp"] > 12 and en["hp"] < en["maxhp"]:
            w = 36 * max(0, en["hp"] / en["maxhp"])
            c.create_rectangle(x - 18, y - en["r"] - 8, x - 18 + w, y - en["r"] - 5, fill=GREEN, outline="")

    def draw_boss(self):
        c, b = self.canvas, self.boss
        x, y, col = b["x"], b["y"], "#ffffff" if (b["hurt"] and self.frame % 2) else b["color"]
        c.create_polygon(x - 70, y - 10, x - 40, y - 40, x + 40, y - 40, x + 70, y - 10, x + 45, y + 40,
                         x - 45, y + 40, fill=col, outline=WHITE, width=3)
        c.create_polygon(x - 20, y + 40, x + 20, y + 40, x, y + 62, fill=col, outline=WHITE, width=2)
        c.create_oval(x - 16, y - 16, x + 16, y + 16, fill="#05060f", outline=WHITE, width=2)
        c.create_oval(x - 7, y - 7, x + 7, y + 7, fill=RED if b["hp"] < b["maxhp"] * 0.5 else GOLD, outline="")
        c.create_rectangle(120, 58, W - 120, 70, outline=WHITE)
        frac = max(0, b["hp"] / b["maxhp"])
        c.create_rectangle(121, 59, 121 + (W - 242) * frac, 69, fill=RED, outline="")
        self.text(W / 2, 44, b["name"], 10, WHITE)

    def draw_play(self):
        c = self.canvas
        ox = random.randint(-self.shake, self.shake) if self.shake else 0
        for cx, cy, v in self.coins:
            r = 6 if v < 30 else 9
            c.create_oval(cx - r + ox, cy - r, cx + r + ox, cy + r, fill=GOLD, outline="#b8860b", width=2)
        for p in self.pickups:
            col = {"heart": RED, "shield": "#38bdf8", "rapid": "#fde047", "power": "#fb923c", "bomb": WHITE}[p[2]]
            sym = {"heart": "♥", "shield": "◈", "rapid": "»", "power": "★", "bomb": "B"}[p[2]]
            c.create_oval(p[0] - 12, p[1] - 12, p[0] + 12, p[1] + 12, fill="#05060f", outline=col, width=2)
            self.text(p[0], p[1], sym, 11, col)
        for b in self.bullets:
            if b["r"] >= 10:
                c.create_oval(b["x"] - b["r"], b["y"] - 10, b["x"] + b["r"], b["y"] + 10, fill=b["color"], outline="")
            else:
                c.create_rectangle(b["x"] - b["r"], b["y"] - 8, b["x"] + b["r"], b["y"] + 8, fill=b["color"], outline="")
        for eb in self.ebullets:
            c.create_oval(eb[0] - eb[4], eb[1] - eb[4], eb[0] + eb[4], eb[1] + eb[4], fill=eb[5], outline="#ffffff")
        for en in self.enemies:
            self.draw_enemy(en)
        if self.boss:
            self.draw_boss()
        if self.state != "over":
            self.draw_player()
        for x, y, _, _, life, col in self.particles:
            r = max(1, life / 10)
            c.create_oval(x - r, y - r, x + r, y + r, fill=col, outline="")
        if self.bomb_ring > 0:
            r = (30 - self.bomb_ring) * 26
            c.create_oval(self.px - r, self.py - r, self.px + r, self.py + r, outline=WHITE, width=4)

        # HUD
        self.text(10, 8, f"ΕΠΙΠΕΔΟ {self.level}", 12, WHITE, "nw")
        self.text(10, 28, f"● {fmt(self.d['coins'])}", 12, GOLD, "nw")
        self.text(W - 10, 8, "♥" * self.hull + "·" * (self.max_hull() - self.hull), 12, RED, "ne")
        if self.shield_pts:
            self.text(W - 10, 28, "◈" * self.shield_pts, 11, "#38bdf8", "ne")
        self.text(W - 10, 46, f"Βόμβες B: {self.d['bombs']}", 10, MUTED, "ne")
        if not self.boss and not self.boss_spawned:
            frac = min(1, self.killed / max(1, self.n_total))
            c.create_rectangle(W / 2 - 60, 12, W / 2 + 60, 20, outline=MUTED)
            c.create_rectangle(W / 2 - 60, 12, W / 2 - 60 + 120 * frac, 20, fill=GREEN, outline="")
        buffs = []
        if self.shield_t:
            buffs.append(("ΑΣΠΙΔΑ", "#38bdf8"))
        if self.rapid_t:
            buffs.append(("ΤΑΧΥΒΟΛΙΑ", "#fde047"))
        if self.power_t:
            buffs.append(("ΙΣΧΥΣ ×2", "#fb923c"))
        for i, (t, col) in enumerate(buffs):
            self.text(10, 50 + i * 16, t, 10, col, "nw")
        if self.banner > 0 and self.state == "play":
            self.text(W / 2, H / 2 - 80, self.banner_text, 26, GOLD if (self.frame // 8) % 2 else WHITE)
            self.text(W / 2, H / 2 - 48, SECTORS[self.sector][0], 12, MUTED)
        if self.victory_t > 0 and self.state == "play":
            self.text(W / 2, H / 2 - 60, "ΝΙΚΗ! Μάζεψε τα νομίσματα!", 18, GREEN)
        if self.frame < 300 and self.state == "play":
            self.text(W / 2, H - 12, "βέλη/WASD κίνηση · SPACE πυρ · B βόμβα · F αυτόματο πυρ · P παύση",
                      9, MUTED)

    def overlay(self, title, lines, col=WHITE):
        c = self.canvas
        c.create_rectangle(30, H / 2 - 120, W - 30, H / 2 + 120, fill="#05060f", outline="#7c5cff", width=2)
        self.text(W / 2, H / 2 - 80, title, 22, col)
        for i, line in enumerate(lines):
            self.text(W / 2, H / 2 - 30 + i * 28, line, 12, WHITE if i < len(lines) - 1 else MUTED)

    def draw_title(self):
        self.text(W / 2, 200, "ΔΙΑΣΤΗΜΙΚΗ", 40, WHITE)
        self.text(W / 2, 252, "ΟΔΥΣΣΕΙΑ", 40, GOLD)
        self.text(W / 2, 340, "100 επίπεδα · 10 αρχηγοί · τεράστιο shop", 13, WHITE)
        self.text(W / 2, 366, "Νίκησε τον Δημιουργό και τερμάτισε το παιχνίδι!", 12, MUTED)
        if (self.frame // 30) % 2 == 0:
            self.text(W / 2, 480, "ENTER για έναρξη", 16, GREEN)
        done = sum(1 for v in self.d["stars"].values() if v)
        if done:
            self.text(W / 2, 560, f"Πρόοδος: {done}/100 επίπεδα · ● {fmt(self.d['coins'])}", 11, MUTED)

    def draw_map(self):
        c = self.canvas
        mx = min(self.d["unlocked"], FINAL_LEVEL)
        sec = (self.sel - 1) // 10
        name, _, bname, bcol, _ = SECTORS[sec]
        self.text(W / 2, 30, f"ΤΟΜΕΑΣ {sec + 1}: {name.upper()}", 16, WHITE)
        self.text(W / 2, 56, f"Αρχηγός: {bname}", 11, bcol)
        self.text(W - 14, 14, f"● {fmt(self.d['coins'])}", 13, GOLD, "ne")
        for i in range(10):
            L = sec * 10 + i + 1
            col, row = i % 5, i // 5
            x, y = 50 + col * 98, 130 + row * 130
            unlocked = L <= self.d["unlocked"]
            selected = L == self.sel
            fill = "#2a2a3d" if unlocked else "#12131f"
            outline = GOLD if selected else (bcol if L % 10 == 0 else "#3a3f66")
            c.create_rectangle(x, y, x + 84, y + 100, fill=fill, outline=outline, width=4 if selected else 2)
            self.text(x + 42, y + 34, "ΑΡΧΗΓΟΣ" if L % 10 == 0 else "", 8, bcol)
            self.text(x + 42, y + 52, str(L) if unlocked else "🔒", 22, WHITE if unlocked else MUTED)
            st = self.d["stars"].get(str(L), 0)
            self.text(x + 42, y + 84, "★" * st + "☆" * (3 - st), 12, GOLD)
        self.text(W / 2, 430, f"Επίπεδο {self.sel}: {self.level_info(self.sel)}", 12, WHITE)
        w, s_ = self.weapon(), self.ship()
        self.text(W / 2, 480, f"Σκάφος: {s_['name']} · Όπλο: {w['name']} · Ζωές: {self.max_hull()}", 11, MUTED)
        dr = ", ".join(next(x["name"] for x in DRONES if x["id"] == i) for i in self.d["drones"]) or "—"
        self.text(W / 2, 502, f"Drones: {dr} · Βόμβες: {self.d['bombs']}", 11, MUTED)
        done = sum(1 for v in self.d["stars"].values() if v)
        self.text(W / 2, 540, f"Ολοκληρωμένα: {done}/100 · Μέγιστο επίπεδο: {mx}", 11, MUTED)
        if self.msg_t > 0:
            self.msg_t -= 1
            self.text(W / 2, 580, self.msg, 12, self.msg_col)
        self.text(W / 2, H - 70, "←→↑↓ επιλογή · PgUp/PgDn τομέας", 11, MUTED)
        self.text(W / 2, H - 48, "ENTER παίξε επίπεδο · S κατάστημα", 13, GREEN)
        self.text(W / 2, H - 24, "ESC έξοδος", 10, MUTED)
        if self.d["won"]:
            self.text(W / 2, 600, "★ ΤΕΡΜΑΤΙΣΕΣ ΤΟ ΠΑΙΧΝΙΔΙ! ★", 14, GOLD)

    def level_info(self, L):
        n = 12 + int(L * 0.5)
        if L % 10 == 0:
            return f"αρχηγός · HP {fmt(150 + L * L * 0.9)}"
        return f"{n} εχθροί"

    def draw_shop(self):
        c = self.canvas
        self.text(W / 2, 22, "ΚΑΤΑΣΤΗΜΑ", 20, WHITE)
        self.text(W - 12, 12, f"● {fmt(self.d['coins'])}", 13, GOLD, "ne")
        tw = (W - 20) / len(self.SHOP_TABS)
        for i, name in enumerate(self.SHOP_TABS):
            x0 = 10 + i * tw
            sel = i == self.shop_tab
            c.create_rectangle(x0, 44, x0 + tw - 4, 70, fill="#7c5cff" if sel else "#1e1f33", outline="")
            self.text(x0 + tw / 2 - 2, 57, name, 10, WHITE)
        items = self.shop_items()
        y = 84
        for i, (kind, o) in enumerate(items):
            sel = i == self.shop_sel
            c.create_rectangle(10, y, W - 10, y + 44, fill="#2a2a3d" if sel else "#12131f",
                               outline="#7c5cff" if sel else "#12131f", width=2)
            if kind == "ship":
                c.create_polygon(32, y + 8, 46, y + 36, 32, y + 30, 18, y + 36, fill=o["color"], outline="")
            self.text(60, y + 14, o["name"], 12, WHITE, "w")
            self.text(60, y + 32, self.item_desc(kind, o), 9, MUTED, "w", False)
            status, col = self.item_status(kind, o)
            self.text(W - 20, y + 22, status, 11, col, "e")
            y += 48
        if self.msg_t > 0:
            self.msg_t -= 1
            self.text(W / 2, H - 50, self.msg, 12, self.msg_col)
        self.text(W / 2, H - 22, "←→ καρτέλα · ↑↓ επιλογή · ENTER αγορά/εξοπλισμός · ESC πίσω", 10, MUTED)

    def item_desc(self, kind, o):
        if kind == "ship":
            return f"{o['desc']}  (ζωές +{o['hull']}, ταχύτητα {o['speed']:+g}, ζημιά ×{o['dmg']:g})"
        if kind == "weapon":
            return f"{o['desc']}  (ζημιά {o['dmg']:g}, ρυθμός {60 / o['delay']:.1f}/δλ)"
        if kind == "upg":
            return o["desc"]
        return o["desc"]

    def item_status(self, kind, o):
        d = self.d
        if kind in ("ship", "weapon"):
            if d[kind] == o["id"]:
                return "ΕΝΕΡΓΟ", GREEN
            if o["id"] in d["owned"]:
                return "ΚΑΤΕΧΕΙΣ", MUTED
            return f"● {fmt(o['price'])}", GOLD if d["coins"] >= o["price"] else RED
        if kind == "upg":
            lv = self.up(o["id"])
            if lv >= UPG_MAX:
                return f"{lv}/{UPG_MAX} ΜΕΓΙΣΤΟ", GREEN
            cost = self.upg_cost(o)
            return f"{lv}/{UPG_MAX}  ● {fmt(cost)}", GOLD if d["coins"] >= cost else RED
        if kind == "drone":
            if o["id"] in d["drones"]:
                return "ΕΝΕΡΓΟ", GREEN
            if o["id"] in d["drones_owned"]:
                return "ΚΑΤΕΧΕΙΣ", MUTED
            return f"● {fmt(o['price'])}", GOLD if d["coins"] >= o["price"] else RED
        return f"x{d['bombs']}  ● {BOMB_PRICE}", GOLD if d["coins"] >= BOMB_PRICE else RED

    def draw(self):
        c = self.canvas
        c.delete("all")
        c.configure(bg=self.bg_color())
        self.draw_stars(self.state in ("play", "title", "map", "shop"))
        st = self.state
        if st == "title":
            self.draw_title()
        elif st == "map":
            self.draw_map()
        elif st == "shop":
            self.draw_shop()
        else:
            self.draw_play()
            if st == "paused":
                self.overlay("ΠΑΥΣΗ", ["P για συνέχεια", "ESC για έξοδο στον χάρτη"])
            elif st == "over":
                self.overlay("ΧΑΘΗΚΕΣ", [f"Κέρδισες ● {fmt(self.earned)} νομίσματα",
                                         "Ξόδεψέ τα στο κατάστημα και ξαναδοκίμασε!", "ENTER για τον χάρτη"], RED)
            elif st == "clear":
                final = self.level == FINAL_LEVEL
                self.overlay("ΜΠΡΑΒΟ ΑΝΔΡΕΑ! ΤΕΡΜΑΤΙΣΕΣ ΤΟ ΠΑΙΧΝΙΔΙ!" if final else f"ΕΠΙΠΕΔΟ {self.level} ΟΛΟΚΛΗΡΩΘΗΚΕ!", [
                    "★" * self.last_stars + "☆" * (3 - self.last_stars),
                    f"Συνέλεξες ● {fmt(self.earned)} + μπόνους ● {fmt(self.bonus)}",
                    "ENTER για τον χάρτη"], GOLD if final else GREEN)

    def tick(self):
        now = time.time()
        self.acc += min(0.1, now - self.last_time)
        self.last_time = now
        steps = 0
        while self.acc >= FRAME and steps < 3:
            self.acc -= FRAME
            steps += 1
            if self.state == "play":
                self.step()
            else:
                self.frame += 1
        self.draw()
        self.after(12, self.tick)


if __name__ == "__main__":
    Game().mainloop()