"""
ΓΑΛΑΞΙΑΚΗ ΑΥΤΟΚΡΑΤΟΡΙΑ  –  ένα τεράστιο idle/tycoon παιχνίδι (tkinter, μόνο standard library)

* 16 γεννήτριες, ~100 αναβαθμίσεις, 24 πλανήτες, ~150 τρόπαια
* 2 επίπεδα prestige: Αναρρίχηση (Σκοτεινή Ύλη) και Αναγέννηση (Αστρόσκονη)
* 12 Μεγα-έργα με χρονόμετρα σε ΠΡΑΓΜΑΤΙΚΟ χρόνο (1 ώρα ... 45 ημέρες)
* Αυτόματη αποθήκευση και πρόοδος ενώ το παιχνίδι είναι κλειστό
"""
import json
import math
import random
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

SAVE_PATH = Path.home() / ".galactic_empire_save.json"

# ======================================================================
#  ΔΕΔΟΜΕΝΑ
# ======================================================================
GENS = [  # (όνομα, βασικό κόστος, παραγωγή/δλ)
    ("Ρομπότ Εξόρυξης", 15, 0.1),
    ("Μηχανή Διύλισης", 100, 1),
    ("Ορυχείο Αστεροειδών", 1.1e3, 8),
    ("Σταθμός Τροχιάς", 1.2e4, 47),
    ("Φάρμα Ενέργειας", 1.3e5, 260),
    ("Αποικία Σελήνης", 1.4e6, 1.4e3),
    ("Πλανητική Βάση", 2e7, 7.8e3),
    ("Αστρικό Λιμάνι", 3.3e8, 4.4e4),
    ("Σφαίρα Dyson", 5.1e9, 2.6e5),
    ("Κβαντικός Αντιδραστήρας", 7.5e10, 1.6e6),
    ("Γαλαξιακή Αυτοκρατορία", 1e12, 1e7),
    ("Μηχανή Πολυσύμπαντος", 1.7e13, 6.5e7),
    ("Κοσμικό Δίκτυο", 2.6e14, 4.3e8),
    ("Χρονοδίνη", 4e15, 2.9e9),
    ("Αιώνιος Πυρήνας", 6e16, 2e10),
    ("Δημιουργός Κόσμων", 1e18, 1.4e11),
]
NG = len(GENS)
GROWTH = 1.15
MILESTONES = [25, 50, 100, 150, 200, 250, 300, 400, 500, 600, 800, 1000]  # κάθε ένα ×2

GEN_UP_REQ = [1, 10, 25, 50, 100]
GEN_UP_COST = [10, 100, 2e3, 5e4, 1e6]  # × βασικό κόστος γεννήτριας
GEN_UP_MULT = [2, 2, 3, 3, 5]

CLICK_UPS = [  # (όνομα, κόστος, είδος, τιμή)
    ("Καλύτερο Τσιμπίδι", 100, "mult", 2),
    ("Ενισχυμένα Γάντια", 1e3, "mult", 2),
    ("Υδραυλικός Βραχίονας", 1e4, "mult", 2),
    ("Λέιζερ Εξόρυξης", 1e5, "mult", 2),
    ("Νανο-Εργαλεία", 1e6, "mult", 2),
    ("Συντονισμός Αυτοκρατορίας I", 1e8, "pct", 0.01),
    ("Συντονισμός Αυτοκρατορίας II", 1e10, "pct", 0.01),
    ("Συντονισμός Αυτοκρατορίας III", 1e13, "pct", 0.01),
    ("Συντονισμός Αυτοκρατορίας IV", 1e16, "pct", 0.01),
    ("Συντονισμός Αυτοκρατορίας V", 1e20, "pct", 0.01),
]
GLOBAL_UPS = [  # (όνομα, κόστος, πολλαπλασιαστής)
    ("Αποδοτική Διαχείριση", 5e3, 1.1),
    ("Αυτοματισμός Γραμμών", 1e5, 1.15),
    ("Τεχνητή Νοημοσύνη", 5e6, 1.2),
    ("Κβαντικοί Υπολογιστές", 1e8, 1.25),
    ("Δίκτυο Νευρώνων", 5e9, 1.3),
    ("Συντήρηση Πλάσματος", 1e11, 1.4),
    ("Ενεργειακή Σύντηξη", 5e12, 1.5),
    ("Αντιύλη", 1e14, 1.75),
    ("Βαρυτικοί Κινητήρες", 1e16, 2.0),
    ("Ρήγμα Χωροχρόνου", 1e19, 2.5),
    ("Μηχανή Απείρου", 1e22, 3.0),
    ("Καθολική Θεωρία", 1e26, 5.0),
]
PLANETS = [
    "Αρκάδια", "Νέμεσις", "Κρόνος Β", "Ωρίων Πρίμα", "Τιτάνια", "Ηλύσιον", "Ζεφύρα", "Βορέας",
    "Ατλαντίς", "Κασσιόπη", "Ανδρομέδα Ι", "Περσέας", "Λύρα", "Δράκων", "Πήγασος", "Κύκνος",
    "Φοίνιξ", "Αργώ", "Ηρακλής", "Ωκεανός", "Χρυσάλλιδα", "Αιθέρας", "Υπερίων", "Ωμέγα Κόσμος",
]


def planet_cost(i):
    return 1e5 * 10 ** (1.2 * i)


PROJ_MULT = 2.5
H, D = 3600, 86400
PROJECTS = [  # (όνομα, κόστος, δευτερόλεπτα, αναρριχήσεις, αναγεννήσεις, περιγραφή)
    ("Τηλεσκόπιο Βαθέος Διαστήματος", 1e7, 1 * H, 0, 0, "Βλέπεις πέρα από τον γαλαξία σου."),
    ("Διαστημικός Ανελκυστήρας", 1e10, 6 * H, 0, 0, "Ένα νήμα από τη Γη ως τον ουρανό."),
    ("Δίκτυο Δορυφόρων Ενέργειας", 1e13, 12 * H, 1, 0, "Ο ήλιος δουλεύει πια για σένα."),
    ("Πύλη Υπερδιαστήματος", 1e16, 1 * D, 2, 0, "Η πρώτη πόρτα προς άλλα αστέρια."),
    ("Αστρικός Σφυρηλάτης", 1e20, 2 * D, 3, 0, "Φτιάχνεις υλικά από καρδιές άστρων."),
    ("Πόλη Εκατό Κόσμων", 1e24, 4 * D, 5, 1, "Δισεκατομμύρια πολίτες σε σένα πιστεύουν."),
    ("Συλλέκτης Μαύρης Τρύπας", 1e28, 7 * D, 8, 1, "Ενέργεια από το ίδιο το τίποτα."),
    ("Μηχανή Χρόνου", 1e32, 10 * D, 12, 2, "Το αύριο ήδη σου ανήκει."),
    ("Αρχείο Όλων των Γνώσεων", 1e36, 14 * D, 18, 2, "Κάθε σκέψη, κάθε εποχή."),
    ("Σφαίρα Πολυσύμπαντος", 1e40, 21 * D, 25, 3, "Χίλια σύμπαντα σε μια παλάμη."),
    ("Πυρήνας Δημιουργίας", 1e44, 30 * D, 35, 3, "Το σπινθήρα που ανάβει κόσμους."),
    ("Η Μεγάλη Έκρηξη 2.0", 1e48, 45 * D, 50, 4, "Ξαναγράφεις το ίδιο το Σύμπαν."),
]

ASC_ITEMS = [  # id, όνομα, βάση κόστους (ΣΥ), αύξηση, μέγιστο, περιγραφή, τρέχον αποτέλεσμα
    ("prod", "Αστρική Ενέργεια", 5, 2.2, 20, "+25% παραγωγή ανά επίπεδο", lambda v: f"+{25 * v}% παραγωγή"),
    ("click", "Κβαντικό Χέρι", 3, 2.0, 15, "×2 ισχύς κλικ ανά επίπεδο", lambda v: f"×{2 ** v} κλικ"),
    ("cost", "Φθηνά Υλικά", 10, 2.5, 15, "-3% κόστος γεννητριών ανά επίπεδο",
     lambda v: f"-{100 - int(0.97 ** v * 100)}% κόστος"),
    ("start", "Κεφάλαιο Εκκίνησης", 4, 3.0, 10, "Ξεκινάς κάθε αναρρίχηση με μετρητά",
     lambda v: "—" if v == 0 else f"{fmt(1000 * 10 ** (v - 1))} στην αρχή"),
    ("offcap", "Ανάπαυλα", 8, 2.0, 11, "+2 ώρες πρόοδο ενώ λείπεις",
     lambda v: f"{2 + 2 * v} ώρες offline"),
    ("offeff", "Αποδοτικότητα Offline", 12, 2.2, 10, "+5% απόδοση όταν λείπεις",
     lambda v: f"{50 + 5 * v}% απόδοση"),
    ("auto", "Αυτόματος Αγοραστής", 25, 4.0, 5, "Αγοράζει γεννήτριες μόνος του",
     lambda v: f"{v} αγορές/δλ"),
    ("pspeed", "Επιτάχυνση Έργων", 40, 2.5, 10, "-2% χρόνος κατασκευής έργων",
     lambda v: f"-{2 * v}% χρόνος"),
    ("event", "Κομήτες", 6, 2.0, 10, "Συχνότεροι κομήτες, μεγαλύτερη ανταμοιβή",
     lambda v: f"×{1 + 0.5 * v:g} ανταμοιβή"),
    ("dm", "Σκοτεινή Ενέργεια", 20, 3.0, 10, "Κάθε Σκοτεινή Ύλη δίνει περισσότερο",
     lambda v: f"{2 + 0.5 * v:g}% ανά ΣΥ"),
]
STAR_ITEMS = [
    ("s_prod", "Δύναμη Άστρων", 1, 2.5, 30, "×2 παραγωγή ανά επίπεδο", lambda v: f"×{2 ** v} παραγωγή"),
    ("s_dm", "Σκοτεινή Σοδειά", 2, 2.5, 20, "+25% Σκοτεινή Ύλη από αναρριχήσεις",
     lambda v: f"+{25 * v}% ΣΥ"),
    ("s_start", "Μνήμη Αναγέννησης", 3, 2.5, 15, "Ξεκινάς κάθε αναγέννηση με Σκοτεινή Ύλη",
     lambda v: f"{10 * v * v} ΣΥ στην αρχή"),
    ("s_proj", "Χρονοκυβερνήτης", 15, 3.0, 5, "-3% χρόνος κατασκευής έργων",
     lambda v: f"-{3 * v}% χρόνος"),
    ("s_plan", "Ενισχυτής Πλανητών", 5, 3.0, 10, "Οι πλανήτες δίνουν +20% περισσότερο",
     lambda v: f"+{20 * v}% πλανήτες"),
]
THEMES = [  # όνομα, κόστος, bg, panel, accent, planet
    ("Κλασικό", 0, "#12131f", "#1e1f33", "#7c5cff", "#4a7bd8"),
    ("Κόκκινος Άρης", 1e6, "#1f1210", "#33201e", "#ff6b4a", "#c8553d"),
    ("Σμαραγδένιο", 1e12, "#0f1f19", "#1c3329", "#2ecc71", "#27ae60"),
    ("Χρυσή Εποχή", 1e24, "#1f1b0f", "#33301c", "#ffd166", "#e0a800"),
    ("Νέον Νύχτα", 1e40, "#14001f", "#25093a", "#ff2bd6", "#9b30ff"),
    ("Αιώνιο Λευκό", 1e60, "#1b1d22", "#2b2f38", "#e8eaf0", "#cfd8e6"),
]

# ======================================================================
#  ΒΟΗΘΗΤΙΚΑ
# ======================================================================
SUFFIX = ["", "K", "M", "B", "T", "Qa", "Qi", "Sx", "Sp", "Oc", "No", "Dc"]


def fmt(n):
    if n != n:
        return "0"
    if n < 1000:
        if n < 10:
            txt = f"{n:.2f}"
        else:
            txt = f"{n:.1f}"
        return txt.rstrip("0").rstrip(".") if "." in txt else txt
    if n >= 1e36:
        return f"{n:.2e}".replace("e+", "e")
    idx = int(math.log10(n) // 3)
    return f"{n / 1000 ** idx:.2f}{SUFFIX[idx]}"


def fmt_time(sec):
    sec = max(0, int(sec))
    d, r = divmod(sec, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    if d:
        return f"{d}μ {h}ω {m}λ"
    if h:
        return f"{h}ω {m}λ {s}δ"
    return f"{m}λ {s}δ"


def build_achievements():
    out = []
    for i, (name, _, _) in enumerate(GENS):
        for cnt in (1, 25, 50, 100, 200, 300):
            out.append((f"g{i}_{cnt}", f"{name} ×{cnt}", f"Έχε {cnt} × {name}", ("gen", i, cnt)))
    for e in range(3, 64, 3):
        out.append((f"earn{e}", f"Κέρδη 1e{e}", f"Κέρδισε συνολικά 1e{e} νομίσματα", ("earn", 10.0 ** e)))
    for c in (100, 1000, 10000, 100000, 1000000):
        out.append((f"click{c}", f"{c} κλικ", f"Κάνε {c} κλικ", ("clicks", c)))
    for a in (1, 3, 5, 10, 25, 50, 100):
        out.append((f"asc{a}", f"Αναρρίχηση ×{a}", f"Κάνε {a} αναρριχήσεις", ("asc", a)))
    for r in (1, 2, 3, 5, 10):
        out.append((f"reb{r}", f"Αναγέννηση ×{r}", f"Κάνε {r} αναγεννήσεις", ("reb", r)))
    for p in range(1, len(PROJECTS) + 1):
        out.append((f"proj{p}", f"Έργο {p}: {PROJECTS[p - 1][0]}", "Ολοκλήρωσε το έργο", ("proj", p)))
    for n in (5, 10, 15, 20, 24):
        out.append((f"pl{n}", f"{n} πλανήτες", f"Κατάκτησε {n} πλανήτες", ("planets", n)))
    return out


ACH = build_achievements()


# ======================================================================
#  ΜΗΧΑΝΗ ΠΑΙΧΝΙΔΙΟΥ (χωρίς γραφικά)
# ======================================================================
def fresh_state():
    now = time.time()
    return dict(
        cash=0.0, run_earned=0.0, total_earned=0.0, clicks=0, gens=[0] * NG,
        gen_ups=[], click_ups=[], glob_ups=[], planets=[],
        dm=0, dm_total=0, dm_run=0, asc=0, asc_lv={},
        stardust=0, star_total=0, rebirths=0, star_lv={},
        ach=[], proj_done=0, proj_active=None, theme=0, themes=[0],
        last_ts=now, play=0.0, created=now, won=False,
    )


class Engine:
    def __init__(self, state=None):
        self.s = state or fresh_state()
        self.msgs = []
        self.changed = True
        self.event_left = 0.0
        self.event_cd = random.uniform(60, 150)
        self.acc = 0.0
        self.auto_acc = 0.0
        self.recalc()

    # ---- επίπεδα αναβαθμίσεων ----
    def al(self, k):
        return self.s["asc_lv"].get(k, 0)

    def sl(self, k):
        return self.s["star_lv"].get(k, 0)

    # ---- υπολογισμός στατιστικών ----
    def recalc(self):
        s = self.s
        self.cost_red = 0.97 ** self.al("cost")
        self.gen_mult = []
        for i in range(NG):
            n, m = s["gens"][i], 1.0
            for ms in MILESTONES:
                if n >= ms:
                    m *= 2
            for k in range(5):
                if f"g{i}_{k}" in s["gen_ups"]:
                    m *= GEN_UP_MULT[k]
            self.gen_mult.append(m)

        dm_eff = 0.02 + 0.005 * self.al("dm")
        ach_mult = 1 + 0.01 * len(s["ach"])
        glob = (1 + dm_eff * s["dm_total"]) * ach_mult
        glob *= 1 + 0.25 * self.al("prod")
        glob *= 2.0 ** self.sl("s_prod")
        glob *= 1 + 0.05 * s["star_total"]
        glob *= PROJ_MULT ** s["proj_done"]
        glob *= (1 + 0.25 * (1 + 0.2 * self.sl("s_plan"))) ** len(s["planets"])
        for gi, (_, _, mult) in enumerate(GLOBAL_UPS):
            if f"gl{gi}" in s["glob_ups"]:
                glob *= mult
        self.glob = glob
        self.cps = sum(n * GENS[i][2] * self.gen_mult[i] for i, n in enumerate(s["gens"])) * glob

        cm, pct = 1.0, 0.0
        for ci, (_, _, kind, val) in enumerate(CLICK_UPS):
            if f"ck{ci}" in s["click_ups"]:
                if kind == "mult":
                    cm *= val
                else:
                    pct += val
        cm *= 2 ** self.al("click")
        self.click_val = cm * (1 + dm_eff * s["dm_total"]) * ach_mult + self.cps * pct
        self.proj_factor = 1 - min(0.5, 0.02 * self.al("pspeed") + 0.03 * self.sl("s_proj"))

    def gen_unit(self, i):
        return GENS[i][2] * self.gen_mult[i] * self.glob

    def next_milestone(self, i):
        n = self.s["gens"][i]
        for ms in MILESTONES:
            if n < ms:
                return ms
        return None

    # ---- χρήματα ----
    def add_cash(self, x):
        s = self.s
        s["cash"] = min(1e300, s["cash"] + x)
        s["run_earned"] = min(1e300, s["run_earned"] + x)
        s["total_earned"] = min(1e300, s["total_earned"] + x)

    def click(self):
        self.s["clicks"] += 1
        self.add_cash(self.click_val)
        return self.click_val

    # ---- γεννήτριες ----
    def gen_quote(self, i, amt):
        s, r = self.s, GROWTH
        first = GENS[i][1] * self.cost_red * r ** s["gens"][i]
        if amt == "max":
            k = 1
            if s["cash"] >= first:
                k = max(1, int(math.log(1 + s["cash"] * (r - 1) / first) / math.log(r)))
                while k > 1 and first * (r ** k - 1) / (r - 1) > s["cash"]:
                    k -= 1
        else:
            k = amt
        return k, first * (r ** k - 1) / (r - 1)

    def buy_gen(self, i, amt):
        k, cost = self.gen_quote(i, amt)
        if self.s["cash"] < cost:
            return False
        self.s["cash"] -= cost
        self.s["gens"][i] += k
        self.recalc()
        self.changed = True
        return True

    # ---- αναβαθμίσεις ----
    def available_upgrades(self):
        s, out = self.s, []
        for i in range(NG):
            for k in range(5):
                uid = f"g{i}_{k}"
                if uid not in s["gen_ups"] and s["gens"][i] >= GEN_UP_REQ[k]:
                    out.append(dict(
                        id=uid, key="gen_ups", cost=GENS[i][1] * GEN_UP_COST[k],
                        name=f"{GENS[i][0]} Mk{k + 2}", desc=f"×{GEN_UP_MULT[k]} παραγωγή από {GENS[i][0]}"))
        for ci, (name, cost, kind, val) in enumerate(CLICK_UPS):
            uid = f"ck{ci}"
            if uid not in s["click_ups"]:
                desc = f"×{val} ισχύς κλικ" if kind == "mult" else f"Κάθε κλικ δίνει +{val * 100:g}% της παραγωγής/δλ"
                out.append(dict(id=uid, key="click_ups", cost=cost, name=name, desc=desc))
        for gi, (name, cost, mult) in enumerate(GLOBAL_UPS):
            uid = f"gl{gi}"
            if uid not in s["glob_ups"]:
                out.append(dict(id=uid, key="glob_ups", cost=cost, name=name,
                                desc=f"×{mult} σε όλη την παραγωγή"))
        out.sort(key=lambda u: u["cost"])
        return out

    def buy_upgrade(self, up):
        s = self.s
        if up["id"] in s[up["key"]] or s["cash"] < up["cost"]:
            return False
        s["cash"] -= up["cost"]
        s[up["key"]].append(up["id"])
        self.recalc()
        self.changed = True
        return True

    # ---- πλανήτες ----
    def buy_planet(self, i):
        s = self.s
        if i in s["planets"] or s["cash"] < planet_cost(i):
            return False
        s["cash"] -= planet_cost(i)
        s["planets"].append(i)
        self.recalc()
        self.changed = True
        return True

    # ---- έργα ----
    def project_blocker(self, i):
        s = self.s
        _, cost, _, asc, reb, _ = PROJECTS[i]
        if i < s["proj_done"]:
            return "done"
        if i > s["proj_done"]:
            return "Πρώτα ολοκλήρωσε το προηγούμενο έργο"
        if s["proj_active"]:
            return "active"
        if s["asc"] < asc:
            return f"Χρειάζονται {asc} αναρριχήσεις"
        if s["rebirths"] < reb:
            return f"Χρειάζονται {reb} αναγεννήσεις"
        return None

    def start_project(self, i):
        s = self.s
        if self.project_blocker(i) is not None or s["cash"] < PROJECTS[i][1]:
            return False
        s["cash"] -= PROJECTS[i][1]
        now = time.time()
        s["proj_active"] = dict(idx=i, start=now, end=now + PROJECTS[i][2] * self.proj_factor)
        self.msgs.append(f"🚀 Ξεκίνησε το έργο: {PROJECTS[i][0]}")
        self.changed = True
        return True

    def finish_project(self):
        s = self.s
        idx = s["proj_active"]["idx"]
        s["proj_active"] = None
        s["proj_done"] = idx + 1
        self.recalc()
        self.msgs.append(f"✅ Ολοκληρώθηκε: {PROJECTS[idx][0]}  (×{PROJ_MULT} παραγωγή!)")
        if s["proj_done"] == len(PROJECTS) and not s["won"]:
            s["won"] = True
            self.msgs.append("__WIN__")
        self.changed = True

    # ---- prestige ----
    def asc_gain(self):
        r = self.s["run_earned"] / 1e9
        if r < 1:
            return 0
        return int(int(math.sqrt(r)) * (1 + 0.25 * self.sl("s_dm")))

    def star_gain(self):
        r = self.s["dm_run"] / 50
        return int(r ** 0.6) if r >= 1 else 0

    def start_cash(self):
        lv = self.al("start")
        return 0.0 if lv == 0 else 1000.0 * 10 ** (lv - 1)

    def reset_run(self):
        s = self.s
        s["cash"] = self.start_cash()
        s["run_earned"] = 0.0
        s["gens"] = [0] * NG
        s["gen_ups"], s["click_ups"], s["glob_ups"] = [], [], []

    def ascend(self):
        g = self.asc_gain()
        if g < 1:
            return False
        s = self.s
        s["dm"] += g
        s["dm_total"] += g
        s["dm_run"] += g
        s["asc"] += 1
        self.reset_run()
        self.recalc()
        self.msgs.append(f"🌌 Αναρρίχηση! +{g} Σκοτεινή Ύλη")
        self.changed = True
        return True

    def rebirth(self):
        g = self.star_gain()
        if g < 1:
            return False
        s = self.s
        s["stardust"] += g
        s["star_total"] += g
        s["rebirths"] += 1
        s["dm"] = 10 * self.sl("s_start") ** 2
        s["dm_total"] = 0
        s["dm_run"] = 0
        s["asc_lv"] = {}
        s["planets"] = []
        self.reset_run()
        self.recalc()
        self.msgs.append(f"✨ Αναγέννηση! +{g} Αστρόσκονη")
        self.changed = True
        return True

    def shop_cost(self, item, lv):
        return int(math.ceil(item[2] * item[3] ** lv))

    def buy_shop(self, item, key_level, currency):
        s = self.s
        lv = s[key_level].get(item[0], 0)
        cost = self.shop_cost(item, lv)
        if lv >= item[4] or s[currency] < cost:
            return False
        s[currency] -= cost
        s[key_level][item[0]] = lv + 1
        self.recalc()
        self.changed = True
        return True

    # ---- θέματα ----
    def buy_theme(self, i):
        s = self.s
        if i in s["themes"]:
            s["theme"] = i
            return True
        if s["cash"] < THEMES[i][1]:
            return False
        s["cash"] -= THEMES[i][1]
        s["themes"].append(i)
        s["theme"] = i
        return True

    # ---- κομήτες ----
    def next_event_cd(self):
        return random.uniform(90, 240) * 0.9 ** self.al("event")

    def claim_event(self):
        if self.event_left <= 0:
            return 0
        reward = max(self.cps * 300, self.click_val * 50) * (1 + 0.5 * self.al("event"))
        self.add_cash(reward)
        self.event_left = 0
        self.event_cd = self.next_event_cd()
        self.msgs.append(f"☄ Κομήτης! +{fmt(reward)}")
        return reward

    # ---- τρόπαια ----
    def ach_ok(self, spec):
        s, kind = self.s, spec[0]
        if kind == "gen":
            return s["gens"][spec[1]] >= spec[2]
        if kind == "earn":
            return s["total_earned"] >= spec[1]
        if kind == "clicks":
            return s["clicks"] >= spec[1]
        if kind == "asc":
            return s["asc"] >= spec[1]
        if kind == "reb":
            return s["rebirths"] >= spec[1]
        if kind == "proj":
            return s["proj_done"] >= spec[1]
        return len(s["planets"]) >= spec[1]

    def check_achievements(self):
        s, new = self.s, False
        for aid, name, _, spec in ACH:
            if aid not in s["ach"] and self.ach_ok(spec):
                s["ach"].append(aid)
                self.msgs.append(f"🏆 Τρόπαιο: {name}")
                new = True
        if new:
            self.recalc()
            self.changed = True

    # ---- ρολόι ----
    def auto_buy(self):
        s = self.s
        best, best_score = None, 0
        for i in range(NG):
            k, cost = self.gen_quote(i, 1)
            if cost <= s["cash"]:
                score = self.gen_unit(i) / cost
                if score > best_score:
                    best, best_score = i, score
        if best is not None:
            self.buy_gen(best, 1)

    def tick(self, dt):
        s = self.s
        self.add_cash(self.cps * dt)
        s["play"] += dt

        if self.event_left > 0:
            self.event_left -= dt
            if self.event_left <= 0:
                self.event_left = 0
                self.event_cd = self.next_event_cd()
        else:
            self.event_cd -= dt
            if self.event_cd <= 0:
                self.event_left = 15.0

        lv = self.al("auto")
        if lv:
            self.auto_acc += dt
            while self.auto_acc >= 1:
                self.auto_acc -= 1
                for _ in range(lv):
                    self.auto_buy()

        pa = s["proj_active"]
        if pa and time.time() >= pa["end"]:
            self.finish_project()

        self.acc += dt
        if self.acc >= 1:
            self.acc = 0
            self.check_achievements()

    def apply_offline(self, dt):
        cap = (2 + 2 * self.al("offcap")) * 3600
        eff = 0.5 + 0.05 * self.al("offeff")
        sec = min(dt, cap)
        gain = self.cps * sec * eff
        self.add_cash(gain)
        self.s["play"] += sec
        pa = self.s["proj_active"]
        if pa and time.time() >= pa["end"]:
            self.finish_project()
        self.check_achievements()
        return gain, sec

    # ---- αποθήκευση ----
    def save(self):
        self.s["last_ts"] = time.time()
        try:
            SAVE_PATH.write_text(json.dumps(self.s, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    @staticmethod
    def load():
        base = fresh_state()
        try:
            data = json.loads(SAVE_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        for k in base:
            if k in data:
                base[k] = data[k]
        if len(base["gens"]) != NG:
            base["gens"] = (list(base["gens"]) + [0] * NG)[:NG]
        return Engine(base)


# ======================================================================
#  ΔΙΕΠΑΦΗ
# ======================================================================
TABS = [("gens", "Παραγωγή"), ("ups", "Αναβαθμίσεις"), ("planets", "Πλανήτες"), ("proj", "Μεγα-Έργα"),
        ("asc", "Αναρρίχηση"), ("star", "Αναγέννηση"), ("ach", "Τρόπαια"), ("misc", "Θέματα / Ρυθμίσεις")]
GOLD, GREEN, MUTED, RED = "#ffd166", "#4ade80", "#9a9ab5", "#ff6b81"


class App:
    def __init__(self, root):
        self.root = root
        root.title("Γαλαξιακή Αυτοκρατορία")
        root.geometry("1040x700")
        root.minsize(900, 600)
        root.protocol("WM_DELETE_WINDOW", self.quit)

        self.e = Engine.load() or Engine()
        self.tab = "gens"
        self.amount = 1
        self.rows = []
        self.float_texts = []
        self.pulse = 0.0
        self.msg_text, self.msg_until = "", 0
        self.frame = 0
        self.last = time.time()
        self.last_save = time.time()
        self.stars = [(random.random(), random.random(), random.choice([1, 1, 2])) for _ in range(60)]

        self.build_ui()
        self.handle_offline()
        root.after(50, self.loop)

    # ---------- χρώματα ----------
    def th(self):
        return THEMES[self.e.s["theme"]]

    def handle_offline(self):
        away = time.time() - self.e.s["last_ts"]
        if away > 60 and self.e.s["play"] > 0:
            gain, sec = self.e.apply_offline(away)
            if gain > 0:
                messagebox.showinfo(
                    "Καλώς ήρθες πίσω!",
                    f"Έλειπες {fmt_time(away)}.\nΟι εργάτες σου δούλεψαν {fmt_time(sec)} και κέρδισες {fmt(gain)} νομίσματα!")
        self.e.s["last_ts"] = time.time()

    # ---------- κατασκευή UI ----------
    def build_ui(self):
        for w in self.root.winfo_children():
            w.destroy()
        _, _, bg, panel, accent, planet = self.th()
        self.bg, self.panel, self.accent, self.planet_col = bg, panel, accent, planet
        self.root.configure(bg=bg)

        left = tk.Frame(self.root, bg=bg, width=330)
        left.pack(side="left", fill="y", padx=(10, 5), pady=10)
        left.pack_propagate(False)

        tk.Label(left, text="ΓΑΛΑΞΙΑΚΗ ΑΥΤΟΚΡΑΤΟΡΙΑ", bg=bg, fg=accent, font=("Segoe UI", 12, "bold")).pack()
        self.lbl_cash = tk.Label(left, bg=bg, fg=GOLD, font=("Segoe UI", 22, "bold"))
        self.lbl_cash.pack(pady=(6, 0))
        self.lbl_cps = tk.Label(left, bg=bg, fg="#e6e6f0", font=("Segoe UI", 11))
        self.lbl_cps.pack()

        self.canvas = tk.Canvas(left, width=310, height=270, bg=bg, highlightthickness=0, cursor="hand2")
        self.canvas.pack(pady=6)
        self.canvas.bind("<Button-1>", self.on_canvas_click)
        self.root.bind("<space>", lambda e: self.do_click(155, 135))

        self.lbl_click = tk.Label(left, bg=bg, fg="#e6e6f0", font=("Segoe UI", 10))
        self.lbl_click.pack()
        self.lbl_prestige = tk.Label(left, bg=bg, fg=MUTED, font=("Segoe UI", 10))
        self.lbl_prestige.pack()
        self.lbl_proj = tk.Label(left, bg=bg, fg=GREEN, font=("Segoe UI", 10), wraplength=310, justify="center")
        self.lbl_proj.pack(pady=(4, 0))

        amt = tk.Frame(left, bg=bg)
        amt.pack(pady=8)
        tk.Label(amt, text="Αγορά:", bg=bg, fg=MUTED).pack(side="left", padx=4)
        self.amt_btns = {}
        for a, txt in ((1, "×1"), (10, "×10"), (100, "×100"), ("max", "MAX")):
            b = tk.Button(amt, text=txt, width=5, relief="flat", cursor="hand2",
                          command=lambda a=a: self.set_amount(a))
            b.pack(side="left", padx=2)
            self.amt_btns[a] = b
        self.set_amount(self.amount)

        self.btn_event = tk.Button(left, text="☄ ΚΟΜΗΤΗΣ! Πάτα τον!", bg="#ff9f1c", fg="black",
                                   font=("Segoe UI", 11, "bold"), relief="flat", cursor="hand2",
                                   command=self.claim_event)
        self.lbl_msg = tk.Label(left, bg=bg, fg=GOLD, font=("Segoe UI", 10), wraplength=310, justify="center")
        self.lbl_msg.pack(side="bottom", pady=4)

        right = tk.Frame(self.root, bg=bg)
        right.pack(side="right", fill="both", expand=True, padx=(5, 10), pady=10)
        bar = tk.Frame(right, bg=bg)
        bar.pack(fill="x")
        self.tab_btns = {}
        for idx, (key, name) in enumerate(TABS):
            b = tk.Button(bar, text=name, relief="flat", cursor="hand2", font=("Segoe UI", 9, "bold"),
                          command=lambda k=key: self.set_tab(k))
            b.grid(row=idx // 4, column=idx % 4, sticky="ew", padx=2, pady=2)
            bar.columnconfigure(idx % 4, weight=1)
            self.tab_btns[key] = b

        holder = tk.Frame(right, bg=bg)
        holder.pack(fill="both", expand=True, pady=(6, 0))
        self.scroll_canvas = tk.Canvas(holder, bg=bg, highlightthickness=0)
        sb = tk.Scrollbar(holder, command=self.scroll_canvas.yview)
        self.inner = tk.Frame(self.scroll_canvas, bg=bg)
        self.win = self.scroll_canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.scroll_canvas.configure(
            scrollregion=self.scroll_canvas.bbox("all")))
        self.scroll_canvas.bind("<Configure>", lambda e: self.scroll_canvas.itemconfig(self.win, width=e.width))
        self.scroll_canvas.configure(yscrollcommand=sb.set)
        self.scroll_canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.root.bind_all("<MouseWheel>", self.on_wheel)
        self.root.bind_all("<Button-4>", lambda e: self.scroll_canvas.yview_scroll(-2, "units"))
        self.root.bind_all("<Button-5>", lambda e: self.scroll_canvas.yview_scroll(2, "units"))

        self.set_tab(self.tab)

    def on_wheel(self, e):
        self.scroll_canvas.yview_scroll(-2 if e.delta > 0 else 2, "units")

    def set_amount(self, a):
        self.amount = a
        for key, b in self.amt_btns.items():
            b.config(bg=self.accent if key == a else self.panel, fg="white")

    # ---------- καρτέλες ----------
    def set_tab(self, name, keep_scroll=False):
        fy = self.scroll_canvas.yview()[0] if keep_scroll else 0
        self.tab = name
        for k, b in self.tab_btns.items():
            b.config(bg=self.accent if k == name else self.panel, fg="white")
        for w in self.inner.winfo_children():
            w.destroy()
        self.rows = []
        getattr(self, "rows_" + name)()
        self.update_rows()
        self.inner.update_idletasks()
        self.scroll_canvas.yview_moveto(fy)

    def add_row(self, title, desc, btn=None, cmd=None, color=None):
        f = tk.Frame(self.inner, bg=self.panel)
        f.pack(fill="x", pady=2, padx=2)
        text = tk.Frame(f, bg=self.panel)
        text.pack(side="left", fill="x", expand=True, padx=8, pady=5)
        t = tk.Label(text, bg=self.panel, fg=color or "#ffffff", font=("Segoe UI", 11, "bold"), anchor="w")
        t.pack(fill="x")
        d = tk.Label(text, bg=self.panel, fg=MUTED, font=("Segoe UI", 9), anchor="w", justify="left", wraplength=400)
        d.pack(fill="x")
        b = None
        if btn:
            b = tk.Button(f, width=17, relief="flat", font=("Segoe UI", 9, "bold"), cursor="hand2",
                          bg=self.accent, fg="white", disabledforeground="#777", command=cmd)
            b.pack(side="right", padx=8, pady=6)
        self.rows.append(dict(t=t, d=d, b=b, title=title, desc=desc, btn=btn, cache={}))

    def update_rows(self):
        for r in self.rows:
            title = r["title"]() if callable(r["title"]) else r["title"]
            desc = r["desc"]() if callable(r["desc"]) else r["desc"]
            c = r["cache"]
            if c.get("t") != title:
                r["t"].config(text=title)
                c["t"] = title
            if c.get("d") != desc:
                r["d"].config(text=desc)
                c["d"] = desc
            if r["btn"]:
                text, enabled = r["btn"]()
                if c.get("b") != (text, enabled):
                    r["b"].config(text=text, state="normal" if enabled else "disabled")
                    c["b"] = (text, enabled)

    # --- Παραγωγή ---
    def rows_gens(self):
        for i in range(NG):
            self.add_row(
                title=lambda i=i: f"{GENS[i][0]}   ×{self.e.s['gens'][i]}",
                desc=lambda i=i: self.gen_desc(i),
                btn=lambda i=i: self.gen_btn(i),
                cmd=lambda i=i: self.buy_gen(i))

    def gen_desc(self, i):
        e = self.e
        n = e.s["gens"][i]
        ms = e.next_milestone(i)
        extra = f" · επόμενο ορόσημο ×2 στα {ms}" if ms else ""
        return f"{fmt(e.gen_unit(i))}/δλ ανά μονάδα · σύνολο {fmt(e.gen_unit(i) * n)}/δλ{extra}"

    def gen_btn(self, i):
        k, cost = self.e.gen_quote(i, self.amount)
        return f"×{k}  ● {fmt(cost)}", self.e.s["cash"] >= cost

    def buy_gen(self, i):
        self.e.buy_gen(i, self.amount)
        self.update_rows()

    # --- Αναβαθμίσεις ---
    def rows_ups(self):
        ups = self.e.available_upgrades()[:40]
        owned = len(self.e.s["gen_ups"]) + len(self.e.s["click_ups"]) + len(self.e.s["glob_ups"])
        self.add_row(f"Διαθέσιμες αναβαθμίσεις (έχεις αγοράσει {owned} σε αυτή την αναρρίχηση)",
                     "Οι αναβαθμίσεις γεννητριών ξεκλειδώνουν όταν έχεις αρκετές μονάδες. Ταξινομημένες κατά κόστος.",
                     color=GOLD)
        for up in ups:
            self.add_row(up["name"], up["desc"],
                         btn=lambda up=up: (f"● {fmt(up['cost'])}", self.e.s["cash"] >= up["cost"]),
                         cmd=lambda up=up: self.buy_upgrade(up))

    def buy_upgrade(self, up):
        if self.e.buy_upgrade(up):
            self.set_tab("ups", keep_scroll=True)

    # --- Πλανήτες ---
    def rows_planets(self):
        self.add_row("Κατάκτηση Πλανητών",
                     lambda: f"Κάθε πλανήτης δίνει μόνιμο ×{1.25 + 0.05 * self.e.sl('s_plan'):.2f} παραγωγή "
                             f"(κρατούνται στις αναρριχήσεις, χάνονται στην αναγέννηση)", color=GOLD)
        for i, name in enumerate(PLANETS):
            self.add_row(
                title=lambda i=i: ("✔ " if i in self.e.s["planets"] else "") + PLANETS[i],
                desc=f"Κόστος: {fmt(planet_cost(i))}",
                btn=lambda i=i: (("Κατακτήθηκε", False) if i in self.e.s["planets"]
                                 else (f"● {fmt(planet_cost(i))}", self.e.s["cash"] >= planet_cost(i))),
                cmd=lambda i=i: self.act(self.e.buy_planet, i))

    # --- Έργα ---
    def rows_proj(self):
        self.add_row("Μεγα-Έργα",
                     f"Χτίζονται σε ΠΡΑΓΜΑΤΙΚΟ χρόνο, ακόμη κι αν το παιχνίδι είναι κλειστό. Κάθε ένα δίνει ×{PROJ_MULT} "
                     f"παραγωγή. Το τελευταίο ολοκληρώνει το παιχνίδι!", color=GOLD)
        for i, (name, cost, secs, asc, reb, lore) in enumerate(PROJECTS):
            self.add_row(
                title=lambda i=i: f"{i + 1}. {PROJECTS[i][0]}",
                desc=lambda i=i: self.proj_desc(i),
                btn=lambda i=i: self.proj_btn(i),
                cmd=lambda i=i: self.act(self.e.start_project, i))

    def proj_desc(self, i):
        name, cost, secs, asc, reb, lore = PROJECTS[i]
        s = self.e.s
        base = f"{lore}\nΚόστος ● {fmt(cost)} · Χρόνος {fmt_time(secs * self.e.proj_factor)}"
        if asc or reb:
            base += f" · Απαιτεί {asc} αναρριχήσεις, {reb} αναγεννήσεις"
        pa = s["proj_active"]
        if pa and pa["idx"] == i:
            left = pa["end"] - time.time()
            tot = pa["end"] - pa["start"]
            return base + f"\n⏳ Υπόλοιπο: {fmt_time(left)}  ({100 * (1 - left / tot):.1f}%)"
        return base

    def proj_btn(self, i):
        e = self.e
        blocker = e.project_blocker(i)
        if blocker == "done":
            return "Ολοκληρώθηκε ✔", False
        if blocker == "active":
            pa = e.s["proj_active"]
            return ("Σε εξέλιξη...", False) if pa and pa["idx"] == i else ("Κλειδωμένο", False)
        if blocker:
            return "Κλειδωμένο", False
        return f"Έναρξη ● {fmt(PROJECTS[i][1])}", e.s["cash"] >= PROJECTS[i][1]

    # --- Prestige ---
    def rows_asc(self):
        self.add_row("ΑΝΑΡΡΙΧΗΣΗ", lambda: (
            f"Ξαναρχίζεις από την αρχή (χάνεις γεννήτριες και αναβαθμίσεις) και κερδίζεις Σκοτεινή Ύλη. "
            f"Κάθε Σκοτεινή Ύλη δίνει +{2 + 0.5 * self.e.al('dm'):g}% παραγωγή για πάντα. "
            f"Απαιτούνται κέρδη 1e9 στην τρέχουσα αναρρίχηση."),
            btn=lambda: (f"Αναρρίχηση  +{self.e.asc_gain()} ΣΥ", self.e.asc_gain() >= 1),
            cmd=self.do_ascend, color=GOLD)
        self.add_row(lambda: f"Σκοτεινή Ύλη: {fmt(self.e.s['dm'])}  (συνολικά {fmt(self.e.s['dm_total'])})",
                     lambda: f"Αναρριχήσεις: {self.e.s['asc']}")
        for item in ASC_ITEMS:
            self.shop_row(item, "asc_lv", "dm", "ΣΥ")

    def rows_star(self):
        self.add_row("ΑΝΑΓΕΝΝΗΣΗ", lambda: (
            f"Σβήνει ΟΛΑ εκτός από τα Μεγα-Έργα (χάνεις και Σκοτεινή Ύλη, πλανήτες, αναβαθμίσεις Αναρρίχησης) και "
            f"δίνει Αστρόσκονη. Κάθε Αστρόσκονη δίνει +5% παραγωγή. Απαιτεί 50 Σκοτεινή Ύλη από τη τρέχουσα αναγέννηση."),
            btn=lambda: (f"Αναγέννηση  +{self.e.star_gain()} ✦", self.e.star_gain() >= 1),
            cmd=self.do_rebirth, color=GOLD)
        self.add_row(lambda: f"Αστρόσκονη: {fmt(self.e.s['stardust'])}  (συνολικά {fmt(self.e.s['star_total'])})",
                     lambda: f"Αναγεννήσεις: {self.e.s['rebirths']}")
        for item in STAR_ITEMS:
            self.shop_row(item, "star_lv", "stardust", "✦")

    def shop_row(self, item, key_level, currency, unit):
        iid, name, base, growth, mx, desc, eff = item

        def lv():
            return self.e.s[key_level].get(iid, 0)

        def btn():
            v = lv()
            if v >= mx:
                return "ΜΕΓΙΣΤΟ", False
            cost = self.e.shop_cost(item, v)
            return f"{fmt(cost)} {unit}", self.e.s[currency] >= cost

        self.add_row(
            title=lambda: f"{name}  [{lv()}/{mx}]",
            desc=lambda: f"{desc}  ·  Τώρα: {eff(lv())}",
            btn=btn,
            cmd=lambda: self.act(lambda: self.e.buy_shop(item, key_level, currency)))

    def do_ascend(self):
        g = self.e.asc_gain()
        if g >= 1 and messagebox.askyesno(
                "Αναρρίχηση", f"Θα χάσεις γεννήτριες και αναβαθμίσεις και θα κερδίσεις {g} Σκοτεινή Ύλη.\nΣυνέχεια;"):
            self.e.ascend()
            self.update_rows()

    def do_rebirth(self):
        g = self.e.star_gain()
        if g >= 1 and messagebox.askyesno(
                "Αναγέννηση", f"Θα χάσεις σχεδόν τα πάντα (εκτός από τα Μεγα-Έργα) και θα κερδίσεις {g} Αστρόσκονη.\n"
                              f"Συνέχεια;"):
            self.e.rebirth()
            self.update_rows()

    # --- Τρόπαια ---
    def rows_ach(self):
        self.add_row(lambda: f"Τρόπαια: {len(self.e.s['ach'])} / {len(ACH)}",
                     lambda: f"Κάθε τρόπαιο δίνει +1% παραγωγή (τώρα +{len(self.e.s['ach'])}%)", color=GOLD)
        for aid, name, desc, _ in ACH:
            self.add_row(lambda aid=aid, name=name: ("🏆 " if aid in self.e.s["ach"] else "🔒 ") + name, desc)

    # --- Θέματα / Ρυθμίσεις ---
    def rows_misc(self):
        for i, (name, cost, *_rest) in enumerate(THEMES):
            self.add_row(
                title=f"Θέμα: {name}", desc=f"Κόστος: {fmt(cost)}" if cost else "Δωρεάν",
                btn=lambda i=i: (("Ενεργό", False) if self.e.s["theme"] == i
                                 else (("Εξοπλισμός", True) if i in self.e.s["themes"]
                                       else (f"● {fmt(THEMES[i][1])}", self.e.s["cash"] >= THEMES[i][1]))),
                cmd=lambda i=i: self.pick_theme(i))
        self.add_row("Στατιστικά", self.stats_text, color=GOLD)
        self.add_row("Αποθήκευση", "Το παιχνίδι αποθηκεύεται αυτόματα κάθε 30 δευτερόλεπτα.",
                     btn=lambda: ("Αποθήκευση τώρα", True), cmd=self.save_now)
        self.add_row("Διαγραφή προόδου", "Σβήνει ΟΛΗ την πρόοδο (δεν γίνεται επαναφορά!).",
                     btn=lambda: ("Διαγραφή", True), cmd=self.wipe, color=RED)

    def stats_text(self):
        s = self.e.s
        return (f"Χρόνος παιχνιδιού: {fmt_time(s['play'])}\nΚλικ: {s['clicks']}\n"
                f"Συνολικά κέρδη: {fmt(s['total_earned'])}\nΈργα: {s['proj_done']}/{len(PROJECTS)}")

    def pick_theme(self, i):
        if self.e.buy_theme(i):
            self.tab = "misc"
            self.build_ui()

    def save_now(self):
        self.e.save()
        self.flash("Αποθηκεύτηκε!")

    def wipe(self):
        if messagebox.askyesno("Διαγραφή", "Σίγουρα θέλεις να διαγράψεις ΟΛΗ την πρόοδο;"):
            self.e = Engine()
            self.e.save()
            self.build_ui()

    def act(self, fn, *args):
        fn(*args)
        self.update_rows()

    # ---------- κλικ ----------
    def on_canvas_click(self, ev):
        if (ev.x - 155) ** 2 + (ev.y - 135) ** 2 <= 95 ** 2:
            self.do_click(ev.x, ev.y)

    def do_click(self, x, y):
        v = self.e.click()
        self.pulse = 1.0
        self.float_texts.append([x + random.uniform(-15, 15), y - 10, "+" + fmt(v), 30])

    def claim_event(self):
        self.e.claim_event()

    def flash(self, text):
        self.msg_text, self.msg_until = text, time.time() + 6

    # ---------- ζωγραφική πλανήτη ----------
    def draw_canvas(self):
        c = self.canvas
        c.delete("all")
        for fx, fy, sz in self.stars:
            y = (fy * 270 + self.frame * 0.3 * sz) % 270
            c.create_rectangle(fx * 310, y, fx * 310 + sz, y + sz, fill="#7a82b8", outline="")
        r = 85 + 8 * self.pulse
        c.create_oval(155 - r - 8, 135 - r - 8, 155 + r + 8, 135 + r + 8, outline=self.accent, width=2)
        c.create_oval(155 - r, 135 - r, 155 + r, 135 + r, fill=self.planet_col, outline="")
        for k in range(4):  # ζώνες
            yy = 135 - r * 0.6 + k * r * 0.4
            half = math.sqrt(max(0, r * r - (yy - 135) ** 2))
            c.create_line(155 - half + 4, yy, 155 + half - 4, yy, fill="#ffffff", width=1, stipple="gray25")
        c.create_text(155, 135, text="⛏", font=("Segoe UI", 34), fill="#ffffff")
        self.pulse = max(0.0, self.pulse - 0.12)
        alive = []
        for ft in self.float_texts:
            ft[1] -= 1.4
            ft[3] -= 1
            if ft[3] > 0:
                c.create_text(ft[0], ft[1], text=ft[2], fill=GOLD, font=("Segoe UI", 12, "bold"))
                alive.append(ft)
        self.float_texts = alive

    # ---------- κύριος βρόχος ----------
    def loop(self):
        now = time.time()
        dt = now - self.last
        self.last = now
        e = self.e
        if dt > 10:
            gain, sec = e.apply_offline(dt)
            self.flash(f"Ύπνος συστήματος: +{fmt(gain)} από {fmt_time(sec)}")
        else:
            e.tick(dt)
        self.frame += 1

        # μηνύματα
        while e.msgs:
            m = e.msgs.pop(0)
            if m == "__WIN__":
                self.show_win()
            else:
                self.flash(m)
        if now > self.msg_until:
            self.msg_text = ""
        self.lbl_msg.config(text=self.msg_text)

        # κεφαλίδα
        self.lbl_cash.config(text=f"● {fmt(e.s['cash'])}")
        self.lbl_cps.config(text=f"{fmt(e.cps)} / δευτερόλεπτο")
        self.lbl_click.config(text=f"Κλικ: +{fmt(e.click_val)}   ·   Πολλαπλασιαστής: ×{fmt(e.glob)}")
        self.lbl_prestige.config(text=f"Σκοτεινή Ύλη {fmt(e.s['dm'])}   ·   Αστρόσκονη {fmt(e.s['stardust'])}")
        pa = e.s["proj_active"]
        if pa:
            left = pa["end"] - now
            self.lbl_proj.config(text=f"🚀 {PROJECTS[pa['idx']][0]}\nυπόλοιπο {fmt_time(left)}")
        else:
            done = e.s["proj_done"]
            self.lbl_proj.config(text="Κανένα ενεργό έργο" if done < len(PROJECTS) else "★ ΟΛΑ ΤΑ ΕΡΓΑ ΟΛΟΚΛΗΡΩΘΗΚΑΝ ★")

        if e.event_left > 0:
            if not self.btn_event.winfo_ismapped():
                self.btn_event.pack(pady=4)
        elif self.btn_event.winfo_ismapped():
            self.btn_event.pack_forget()

        self.draw_canvas()

        if e.changed and self.tab == "ups":
            e.changed = False
            self.set_tab("ups", keep_scroll=True)
        elif self.frame % 4 == 0:
            e.changed = False
            self.update_rows()

        if now - self.last_save > 30:
            e.save()
            self.last_save = now
        self.root.after(50, self.loop)

    def show_win(self):
        messagebox.showinfo(
            "★ ΝΙΚΗ ★",
            "Ολοκλήρωσες τη Μεγάλη Έκρηξη 2.0!\n\nΞαναέγραψες το ίδιο το Σύμπαν και έγινες ο Δημιουργός του.\n"
            "ΜΠΡΑΒΟ ΑΝΔΡΕΑ! Τερμάτισες το παιχνίδι!\n\nΜπορείς να συνεχίσεις να παίζεις ελεύθερα.")

    def quit(self):
        self.e.save()
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
