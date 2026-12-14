"""Η "οικονομία" του παιχνιδιού: τρόπαια, coins, credits, gems, κουτιά, power levels, Δρόμος Τροπαίων.

Όλα τα νούμερα είναι εδώ, για να ρυθμίζονται εύκολα. Στόχος: ~2 χρόνια για να ξεκλειδώσεις
όλους τους χαρακτήρες, αν παίζεις ~10 αγώνες την ημέρα (έλεγχος: scratch προσομοίωση, δες PROGRESS.md).
"""
import random

from characters import CHARACTERS, RARITIES, rarity_index

START_CHARACTERS = ["ember_scout", "pebble", "rook"]
START_COINS = 100

# ---------- τρόπαια ----------
# ζώνες τροπαίων ενός χαρακτήρα: (από, νίκη, ήττα)
TROPHY_BRACKETS = [(0, 8, 0), (50, 8, -3), (300, 7, -4), (600, 6, -5), (1000, 5, -6)]
# Last Stand (8 παίκτες): τρόπαια ανά θέση (στη 1η ζώνη)· στις επόμενες ζώνες τα + μειώνονται, τα - αυξάνονται
LAST_STAND_TROPHIES = [10, 8, 6, 4, 1, -1, -3, -5]


def _bracket(trophies):
    idx = 0
    for i, (start, _, _) in enumerate(TROPHY_BRACKETS):
        if trophies >= start:
            idx = i
    return idx


def trophy_change(mode, outcome, place, trophies):
    """outcome: True νίκη / False ήττα / None ισοπαλία. place: θέση στο Last Stand (1..8)."""
    b = _bracket(trophies)
    if mode == "last_stand":
        base = LAST_STAND_TROPHIES[min(max(place, 1), 8) - 1]
        if base > 0:
            delta = max(1, base - (b - 1 if b > 1 else 0))
        else:
            delta = 0 if b == 0 else base - (b - 1)
    elif outcome is None:
        delta = 0
    else:
        delta = TROPHY_BRACKETS[b][1] if outcome else TROPHY_BRACKETS[b][2]
    return max(-trophies, delta)


# ---------- coins / credits ανά αγώνα ----------
MATCH_COINS = {True: 25, None: 15, False: 10}
MATCH_CREDITS = {True: 8, None: 6, False: 4}
LAST_STAND_COINS = [30, 25, 20, 16, 12, 10, 8, 6]
LAST_STAND_CREDITS = [10, 8, 7, 6, 5, 4, 3, 3]
FIRST_WIN_COINS = 40          # πρώτη νίκη της ημέρας
FIRST_WIN_CREDITS = 15


def is_win(mode, outcome, place):
    return place <= 4 if mode == "last_stand" else outcome is True


def match_rewards(mode, outcome, place):
    if mode == "last_stand":
        i = min(max(place, 1), 8) - 1
        return LAST_STAND_COINS[i], LAST_STAND_CREDITS[i]
    return MATCH_COINS[outcome], MATCH_CREDITS[outcome]


# ---------- ξεκλείδωμα με credits (Δρόμος Credits) ----------
CREDIT_COST = {"Common": 120, "Rare": 320, "Epic": 720, "Mythic": 1450,
               "Legendary": 2900, "Ultra Legendary": 5400}
# αγορά χαρακτήρα στο κατάστημα με gems
GEM_PRICE = {"Common": 30, "Rare": 80, "Epic": 180, "Mythic": 380,
             "Legendary": 750, "Ultra Legendary": 1500}
# η προσφορά της ημέρας: ένας κλειδωμένος χαρακτήρας για coins
DAILY_OFFER_COINS = {"Common": 400, "Rare": 1000, "Epic": 2200, "Mythic": 4500,
                     "Legendary": 9000, "Ultra Legendary": 18000}


def unlock_order():
    """Η σειρά του Δρόμου Credits: πρώτα οι Common, μετά Rare κ.λπ. (όπως είναι στο characters.json)."""
    return sorted(CHARACTERS, key=rarity_index)


# ---------- power levels ----------
MAX_POWER = 11
POWER_COST = [0, 20, 35, 75, 140, 290, 480, 800, 1250, 1875, 2800]   # κόστος για να ΦΤΑΣΕΙΣ το επίπεδο i+1
POWER_BONUS = 0.05            # +5% ζωή & ζημιά ανά επίπεδο πάνω από το 1


def power_mult(level):
    return 1.0 + POWER_BONUS * (max(1, level) - 1)


def upgrade_cost(level):
    """Κόστος για να πας από level σε level+1 (None αν είσαι στο μέγιστο)."""
    return POWER_COST[level] if level < MAX_POWER else None


# ---------- κουτιά ----------
BOXES = {
    "box":  {"name": "Κουτί", "rolls": 1, "color": (90, 170, 255)},
    "big":  {"name": "Μεγάλο Κουτί", "rolls": 3, "color": (190, 110, 255)},
    "mega": {"name": "Mega Κουτί", "rolls": 10, "color": (255, 200, 60)},
}
BOX_CHAR_CHANCE = 0.03       # πιθανότητα για νέο χαρακτήρα ανά "ζαριά"
BOX_CHAR_RARITY = {"Common": 40, "Rare": 28, "Epic": 17, "Mythic": 9, "Legendary": 4.5,
                   "Ultra Legendary": 1.5}
BOX_GEM_CHANCE = 0.08


def roll_box(kind, locked_ids, rng=None):
    """Τι έχει μέσα ένα κουτί. Επιστρέφει λίστα από (είδος, τιμή):
    ("coins", n) ("credits", n) ("gems", n) ("character", id)."""
    rng = rng or random.Random()
    locked = set(locked_ids)
    coins = credits = gems = 0
    chars = []
    for _ in range(BOXES[kind]["rolls"]):
        coins += rng.randint(15, 45)
        if rng.random() < 0.5:
            credits += rng.randint(5, 15)
        if rng.random() < BOX_GEM_CHANCE:
            gems += rng.randint(2, 6)
        if rng.random() < BOX_CHAR_CHANCE:
            rarities = list(BOX_CHAR_RARITY)
            r = rng.choices(rarities, weights=[BOX_CHAR_RARITY[x] for x in rarities])[0]
            pool = [c["id"] for c in CHARACTERS if c["rarity"] == r and c["id"] in locked]
            if pool:
                cid = rng.choice(pool)
                locked.discard(cid)
                chars.append(cid)
            else:
                credits += CREDIT_COST[r] // 4      # όλοι αυτής της σπανιότητας ανοιχτοί
    out = [("coins", coins)]
    if credits:
        out.append(("credits", credits))
    if gems:
        out.append(("gems", gems))
    out += [("character", c) for c in chars]
    return out


# ---------- κατάστημα ----------
SHOP_BOXES = [("box", "coins", 100), ("big", "gems", 30), ("mega", "gems", 80)]
SHOP_COIN_PACK = (30, 300)         # 30 gems -> 300 coins
DAILY_GIFTS = [("box", 1), ("coins", 60), ("credits", 25), ("gems", 5), ("box", 1), ("coins", 60), ("credits", 25)]


def daily_gift(day_ordinal):
    return DAILY_GIFTS[day_ordinal % len(DAILY_GIFTS)]


def daily_offer(day_ordinal, locked_ids):
    """Ένας κλειδωμένος χαρακτήρας (ίδιος όλη τη μέρα) για coins, ή None."""
    pool = [c for c in unlock_order() if c["id"] in set(locked_ids)]
    if not pool:
        return None
    rng = random.Random(day_ordinal * 7919)
    c = rng.choice(pool)
    return c["id"], DAILY_OFFER_COINS[c["rarity"]]


# ---------- Δρόμος Τροπαίων ----------
def _road_characters():
    """Συγκεκριμένοι χαρακτήρες που δίνει ο Δρόμος Τροπαίων (σταθεροί, από κάθε σπανιότητα)."""
    by = {r: [c["id"] for c in CHARACTERS if c["rarity"] == r and c["id"] not in START_CHARACTERS]
          for r in RARITIES}
    return [(40, by["Common"][0]), (150, by["Common"][1]), (300, by["Rare"][0]), (600, by["Rare"][1]),
            (1000, by["Epic"][0]), (1600, by["Rare"][2]), (2500, by["Epic"][1]), (3500, by["Mythic"][0]),
            (5000, by["Epic"][2]), (7000, by["Mythic"][1]), (9500, by["Legendary"][0]),
            (13000, by["Mythic"][2]), (16500, by["Legendary"][1]), (20000, by["Ultra Legendary"][0])]


def _thresholds():
    t = list(range(10, 101, 10)) + list(range(125, 501, 25)) + list(range(550, 2001, 50)) + \
        list(range(2100, 6001, 100)) + list(range(6250, 20001, 250))
    return t


def trophy_road():
    """Λίστα από (τρόπαια, (είδος, τιμή)). Είδη: coins, credits, gems, box, big, mega, character."""
    chars = dict(_road_characters())
    cycle = ["coins", "credits", "box", "coins", "credits", "gems", "credits", "big"]
    road = []
    for i, t in enumerate(_thresholds()):
        if t in chars:
            road.append((t, ("character", chars[t])))
            continue
        tier = 1 + t // 2000                   # οι ανταμοιβές μεγαλώνουν όσο προχωράς
        kind = cycle[i % len(cycle)]
        if t % 1000 == 0:
            road.append((t, ("mega", 1)))
        elif kind == "coins":
            road.append((t, ("coins", 50 * tier)))
        elif kind == "credits":
            road.append((t, ("credits", 20 * tier)))
        elif kind == "gems":
            road.append((t, ("gems", 5 + 3 * tier)))
        else:
            road.append((t, (kind, 1)))
    # οι χαρακτήρες σε τιμές που δεν είναι στη λίστα ορίων
    have = {t for t, _ in road}
    for t, cid in chars.items():
        if t not in have:
            road.append((t, ("character", cid)))
    road.sort(key=lambda x: x[0])
    return road


TROPHY_ROAD = trophy_road()
