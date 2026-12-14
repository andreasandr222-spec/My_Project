"""Ρύθμιση αγώνα (MatchConfig): ποιο mode, ποια πίστα και ΠΟΙΟΣ παίζει σε κάθε θέση.

Κάθε θέση (Slot) έχει ομάδα, χαρακτήρα, όνομα και "control":
  "local"  = ο παίκτης αυτού του υπολογιστή
  "remote" = ο παίκτης του άλλου υπολογιστή (LAN, Φάση 9)
  "bot"    = τεχνητή νοημοσύνη
Η λογική των modes δεν ξέρει/δεν νοιάζεται ποιος είναι τι – έτσι το LAN απλώς αλλάζει
κάποιες θέσεις από "bot" σε "remote".
"""
import random
from dataclasses import dataclass, field

from characters import CHARACTERS, RARITIES, get_character, rarity_index

BOT_NAMES = ["Bolt", "Pixel", "Rusty", "Nova", "Ziggy", "Moss", "Cinder", "Echo",
             "Talon", "Juno", "Brick", "Vex", "Kiwi", "Dash", "Orbit", "Mango"]

# πόσοι παίκτες ανά ομάδα (None = όλοι εναντίον όλων)
MODE_LAYOUT = {
    "last_stand": {"ffa": True, "players": 8},
    "duel": {"ffa": False, "per_team": 1},
    "crystal_rush": {"ffa": False, "per_team": 3},
    "arena_ball": {"ffa": False, "per_team": 3},
}


@dataclass
class Slot:
    team: int
    char_id: str
    name: str
    control: str = "bot"       # "local" | "remote" | "bot"
    player_id: int = -1        # LAN: 0 = host, 1 = guest, -1 = bot
    power: int = 1             # power level (1-11)


@dataclass
class MatchConfig:
    mode: str
    map_info: object
    slots: list = field(default_factory=list)
    seed: int = 0
    difficulty: str = "normal"   # easy | normal | hard (bots)
    lan: bool = False
    practice: bool = False       # δοκιμή πίστας από τον editor: χωρίς ανταμοιβές
    on_exit: object = None       # πού πας όταν βγεις (προεπιλογή: κεντρικό μενού)
    on_restart: object = None    # LAN: "νέος αγώνας" = πίσω στο lobby


def _bot(team, rng, names, level, power):
    """Bot με χαρακτήρα και power κοντά σε αυτά των ανθρώπων – σαν matchmaking."""
    lo, hi = max(0, level - 1), min(len(RARITIES) - 1, level + 1)
    pool = [c for c in CHARACTERS if lo <= rarity_index(c) <= hi]
    pw = max(1, min(11, power + rng.choice((-1, 0, 0, 1))))
    return Slot(team, rng.choice(pool)["id"], next(names), "bot", power=pw)


def _fill(mode, humans, rng):
    """humans: λίστα από (team, char_id, name, control, player_id, power). Τις υπόλοιπες θέσεις τις παίρνουν bots."""
    names = iter(rng.sample(BOT_NAMES, len(BOT_NAMES)))
    level = max(rarity_index(get_character(h[1])) for h in humans)
    power = round(sum(h[5] for h in humans) / len(humans))
    layout = MODE_LAYOUT[mode]
    slots = [Slot(t, c, n, ctl, pid, pw) for t, c, n, ctl, pid, pw in humans]
    if layout["ffa"]:
        used = {s.team for s in slots}
        team = 0
        while len(slots) < layout["players"]:
            while team in used:
                team += 1
            slots.append(_bot(team, rng, names, level, power))
            used.add(team)
    else:
        for team in (0, 1):
            while sum(1 for s in slots if s.team == team) < layout["per_team"]:
                slots.append(_bot(team, rng, names, level, power))
    return slots


def solo_config(mode, map_info, my_char, my_name="Εσύ", difficulty="normal", seed=None, power=1):
    """Παιχνίδι μόνος με bots."""
    seed = random.randrange(1 << 30) if seed is None else seed
    rng = random.Random(seed)
    slots = _fill(mode, [(0, my_char, my_name, "local", 0, power)], rng)
    return MatchConfig(mode, map_info, slots, seed, difficulty)


def lan_config(mode, map_info, host, guest, same_team=False, difficulty="normal", seed=None):
    """LAN (Φάση 9): host/guest = (char_id, name, power).
    Last Stand: 2 παίκτες + 6 bots. Duel: ο ένας εναντίον του άλλου.
    3v3: same_team=True -> ίδια ομάδα, αλλιώς αντίπαλοι· τα κενά γεμίζουν με bots.
    Στον υπολογιστή του host, ο host είναι "local" και ο guest "remote"."""
    seed = random.randrange(1 << 30) if seed is None else seed
    rng = random.Random(seed)
    guest_team = 0 if (same_team and not MODE_LAYOUT[mode]["ffa"] and mode != "duel") else 1
    humans = [(0, host[0], host[1], "local", 0, host[2] if len(host) > 2 else 1),
              (guest_team, guest[0], guest[1], "remote", 1, guest[2] if len(guest) > 2 else 1)]
    slots = _fill(mode, humans, rng)
    return MatchConfig(mode, map_info, slots, seed, difficulty, lan=True)
