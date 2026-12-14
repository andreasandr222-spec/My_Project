"""Η πρόοδος του παίκτη (save.json δίπλα στο παιχνίδι/.exe): χαρακτήρες, τρόπαια, coins, gems, credits.

Όλες οι αλλαγές περνάνε από τις μεθόδους του Profile, που επιστρέφουν "ειδοποιήσεις"
(π.χ. "Νέος χαρακτήρας!") για να τις δείξει το μενού.
"""
import datetime
import json
import os

from paths import user_path
from characters import CHARACTERS, get_character
import economy as eco

PATH = user_path("save.json")
VERSION = 1


def today():
    return datetime.date.today().toordinal()


class Profile:
    def __init__(self, data=None):
        d = data or {}
        self.name = d.get("name", "Παίκτης")
        self.coins = int(d.get("coins", eco.START_COINS))
        self.gems = int(d.get("gems", 0))
        self.credits = int(d.get("credits", 0))
        valid = {c["id"] for c in CHARACTERS}
        self.unlocked = [c for c in d.get("unlocked", eco.START_CHARACTERS) if c in valid]
        for c in eco.START_CHARACTERS:
            if c not in self.unlocked:
                self.unlocked.append(c)
        self.trophies = {k: int(v) for k, v in d.get("trophies", {}).items() if k in valid}
        self.power = {k: int(v) for k, v in d.get("power", {}).items() if k in valid}
        self.best = {k: int(v) for k, v in d.get("best", {}).items() if k in valid}
        self.road_claimed = set(d.get("road_claimed", []))
        self.credit_target = d.get("credit_target")
        self.selected = d.get("selected", eco.START_CHARACTERS[0])
        self.last_win_day = int(d.get("last_win_day", 0))
        self.gift_day = int(d.get("gift_day", 0))
        self.offer_day = int(d.get("offer_day", 0))
        self.stats = dict(d.get("stats", {"matches": 0, "wins": 0}))
        self.test_mode = False        # (ρύθμιση, όχι αποθήκευση) όλοι ανοιχτοί, χωρίς ανταμοιβές
        if self.selected not in self.unlocked:
            self.selected = self.unlocked[0]
        self._fix_target()

    # ---------- αποθήκευση ----------
    def to_dict(self):
        return {"version": VERSION, "name": self.name, "coins": self.coins, "gems": self.gems,
                "credits": self.credits, "unlocked": self.unlocked, "trophies": self.trophies,
                "power": self.power, "best": self.best, "road_claimed": sorted(self.road_claimed),
                "credit_target": self.credit_target, "selected": self.selected,
                "last_win_day": self.last_win_day, "gift_day": self.gift_day,
                "offer_day": self.offer_day, "stats": self.stats}

    def save(self, path=None):
        path = path or PATH
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)          # ασφαλές: δεν μένει μισογραμμένο αρχείο

    # ---------- ερωτήσεις ----------
    def is_unlocked(self, cid):
        return self.test_mode or cid in self.unlocked

    def locked_ids(self):
        return [c["id"] for c in CHARACTERS if c["id"] not in self.unlocked]

    def trophies_of(self, cid):
        return self.trophies.get(cid, 0)

    def total_trophies(self):
        return sum(self.trophies.values())

    def power_of(self, cid):
        return self.power.get(cid, 1)

    def road_unclaimed(self):
        tot = self.total_trophies()
        return [i for i, (t, _) in enumerate(eco.TROPHY_ROAD) if t <= tot and i not in self.road_claimed]

    def credit_target_info(self):
        """(χαρακτήρας, κόστος) του στόχου των credits ή None αν όλοι είναι ανοιχτοί."""
        if not self.credit_target:
            return None
        c = get_character(self.credit_target)
        return c, eco.CREDIT_COST[c["rarity"]]

    # ---------- αλλαγές ----------
    def _fix_target(self):
        if self.credit_target in self.unlocked or not self.credit_target:
            nxt = [c["id"] for c in eco.unlock_order() if c["id"] not in self.unlocked]
            self.credit_target = nxt[0] if nxt else None

    def set_credit_target(self, cid):
        if cid not in self.unlocked:
            self.credit_target = cid

    def unlock(self, cid, notes):
        if cid in self.unlocked:
            return False
        self.unlocked.append(cid)
        notes.append(("character", cid))
        self._fix_target()
        return True

    def add(self, kind, amount, notes):
        """Προσθέτει coins/credits/gems/character. Τα credits μπορεί να ξεκλειδώσουν χαρακτήρες."""
        if kind == "coins":
            self.coins += amount
        elif kind == "gems":
            self.gems += amount
        elif kind == "credits":
            self.credits += amount
            self.spend_credits(notes)
        elif kind == "character":
            if not self.unlock(amount, notes):     # τον είχες ήδη -> credits
                self.add("credits", eco.CREDIT_COST[get_character(amount)["rarity"]] // 2, notes)

    def spend_credits(self, notes):
        while True:
            info = self.credit_target_info()
            if not info or self.credits < info[1]:
                return
            self.credits -= info[1]
            self.unlock(info[0]["id"], notes)

    def apply_match(self, cid, mode, outcome, place):
        """Ανταμοιβές μετά από αγώνα. Επιστρέφει dict για την οθόνη αποτελέσματος."""
        notes = []
        road_before = len(self.road_unclaimed())
        before = self.trophies_of(cid)
        dt = eco.trophy_change(mode, outcome, place, before)
        self.trophies[cid] = before + dt
        self.best[cid] = max(self.best.get(cid, 0), self.trophies[cid])
        coins, credits = eco.match_rewards(mode, outcome, place)
        win = eco.is_win(mode, outcome, place)
        first_win = False
        if win and self.last_win_day != today():
            self.last_win_day = today()
            coins += eco.FIRST_WIN_COINS
            credits += eco.FIRST_WIN_CREDITS
            first_win = True
        self.stats["matches"] = self.stats.get("matches", 0) + 1
        self.stats["wins"] = self.stats.get("wins", 0) + (1 if win else 0)
        self.add("coins", coins, notes)
        self.add("credits", credits, notes)
        return {"trophies": dt, "char_trophies": self.trophies[cid], "coins": coins,
                "credits": credits, "first_win": first_win, "notes": notes,
                "road_new": len(self.road_unclaimed()) - road_before}

    def claim_road(self, index, notes):
        """Παίρνεις μια ανταμοιβή του Δρόμου Τροπαίων. Επιστρέφει (είδος, τιμή)."""
        t, (kind, val) = eco.TROPHY_ROAD[index]
        if index in self.road_claimed or t > self.total_trophies():
            return None
        self.road_claimed.add(index)
        if kind not in eco.BOXES:
            self.add(kind, val, notes)
        return kind, val

    def open_box(self, kind, rng=None):
        """Ανοίγει κουτί: εφαρμόζει τα περιεχόμενα και επιστρέφει (περιεχόμενα, ειδοποιήσεις)."""
        items = eco.roll_box(kind, self.locked_ids(), rng)
        notes = []
        for k, v in items:
            self.add(k, v, notes)
        return items, notes

    def pay(self, currency, amount):
        have = getattr(self, currency)
        if have < amount:
            return False
        setattr(self, currency, have - amount)
        return True

    def upgrade(self, cid):
        lvl = self.power_of(cid)
        cost = eco.upgrade_cost(lvl)
        if cost is None or cid not in self.unlocked or not self.pay("coins", cost):
            return False
        self.power[cid] = lvl + 1
        return True


def load(path=None):
    path = path or PATH
    try:
        with open(path, encoding="utf-8") as f:
            return Profile(json.load(f))
    except FileNotFoundError:
        return Profile()
    except (OSError, ValueError):
        # χαλασμένο αρχείο: κρατάμε αντίγραφο και ξεκινάμε από την αρχή
        try:
            os.replace(path, path + ".broken")
        except OSError:
            pass
        return Profile()
