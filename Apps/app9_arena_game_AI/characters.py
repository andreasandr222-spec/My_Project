"""Χαρακτήρες: φορτώνονται από το characters.json (εκεί αλλάζεις τα νούμερα).

Κύρια πεδία κάθε χαρακτήρα:
  hp, speed (pixels/δευτ.), range (τετράγωνα), reload (δευτ. ανά σφαίρα), radius (μέγεθος)
  attack     τρόπος επίθεσης – "type":
               shot      σφαίρες (count = πόσες, spread = άνοιγμα σε μοίρες)
               burst     ριπή σφαιρών η μία μετά την άλλη (interval)
               lob       βόμβα που περνάει πάνω από τοίχους (aoe = ακτίνα έκρηξης σε τετράγωνα)
               melee     χτύπημα από κοντά σε τόξο (spread)
               beam      ακτίνα λέιζερ (width)
               boomerang πάει και γυρίζει
               homing    βλήματα που ακολουθούν τον εχθρό (turn)
               nova      έκρηξη γύρω από τον χαρακτήρα (aoe)
               bounce    αναπηδούν στους τοίχους (bounces)
               wave      κύμα που μεγαλώνει (grow)
               split     σπάει σε μικρότερα (splits, split_damage)
               chain     κεραυνός που πηδάει σε εχθρούς (jumps)
               flame     φλογοβόλο
             damage = ζημιά, proj_speed = ταχύτητα βλήματος, pierce = περνάει μέσα από εχθρούς,
             effect = {"slow": [παράγοντας, δευτ.], "stun": δευτ., "burn": [ζημιά/δευτ., δευτ.],
                       "knockback": τετράγωνα}
  super      special ability – "type" = ένας από τους παραπάνω ή:
               dash, heal, shield, turret, jump, teleport, buff, cloud, invis, pull, stun
             breaks_walls = σπάει τοίχους, name = όνομα
  super_hits πόσα χτυπήματα της κανονικής επίθεσης γεμίζουν το super
  passives   extra_ammo, lifesteal, regen, swift, armor, super_charge
  color, look  εμφάνιση όταν δεν υπάρχει εικόνα
"""
import json

from paths import resource_path

RARITIES = ["Common", "Rare", "Epic", "Mythic", "Legendary", "Ultra Legendary"]
RARITY_COLORS = {
    "Common": (148, 196, 148),
    "Rare": (70, 162, 255),
    "Epic": (178, 94, 255),
    "Mythic": (255, 78, 98),
    "Legendary": (255, 204, 40),
    "Ultra Legendary": (255, 112, 222),
}
ARCHETYPES = {
    "fighter": "Μαχητής", "tank": "Τανκ", "sharpshooter": "Ελεύθερος σκοπευτής",
    "thrower": "Βομβιστής", "assassin": "Δολοφόνος", "support": "Υποστήριξη",
    "controller": "Ελεγκτής",
}
ELEMENTS = {
    "fire": "Φωτιά", "ice": "Πάγος", "storm": "Καταιγίδα", "earth": "Γη", "water": "Νερό",
    "shadow": "Σκιά", "light": "Φως", "poison": "Δηλητήριο", "metal": "Μέταλλο",
    "nature": "Φύση", "cosmic": "Διάστημα", "time": "Χρόνος", "wind": "Άνεμος",
}
PASSIVES = {
    "extra_ammo": "4 σφαίρες αντί για 3",
    "lifesteal": "Κερδίζει ζωή το 20% της ζημιάς που κάνει",
    "regen": "Γιατρεύεται πιο γρήγορα και πιο νωρίς",
    "swift": "+10% ταχύτητα",
    "armor": "Δέχεται 12% λιγότερη ζημιά",
    "super_charge": "Το super γεμίζει 30% πιο γρήγορα",
}

with open(resource_path("characters.json"), encoding="utf-8") as _f:
    CHARACTERS = json.load(_f)["characters"]

_BY_ID = {c["id"]: c for c in CHARACTERS}


def get_character(char_id):
    return _BY_ID.get(char_id, CHARACTERS[0])


def rarity_index(c):
    return RARITIES.index(c["rarity"])


# ---------- αυτόματες περιγραφές (ελληνικά) ----------
_EFFECT_TEXT = {"slow": "επιβράδυνση", "stun": "ζάλη", "burn": "κάψιμο", "knockback": "σπρώξιμο"}


def _effects(spec):
    eff = spec.get("effect") or {}
    parts = [_EFFECT_TEXT[k] for k in eff if k in _EFFECT_TEXT]
    return (" + " + ", ".join(parts)) if parts else ""


def describe(spec):
    t = spec["type"]
    n = spec.get("count", 1)
    d = spec.get("damage", 0)
    txt = {
        "shot": (f"{n} σφαίρες σε βεντάλια, {d} ζημιά η καθεμία" if n > 1
                 else f"Μία δυνατή σφαίρα, {d} ζημιά"),
        "burst": f"Ριπή {n} σφαιρών στη σειρά, {d} η καθεμία",
        "lob": f"Βόμβα πάνω από τοίχους, σκάει σε περιοχή ({d})",
        "melee": f"Χτύπημα από κοντά σε τόξο ({d})",
        "beam": f"Ακτίνα λέιζερ που περνάει μέσα από εχθρούς ({d})",
        "boomerang": f"{'Μπούμερανγκ' if n == 1 else f'{n} μπούμερανγκ'} που πάει και γυρίζει ({d})",
        "homing": f"{n} βλήματα που κυνηγάνε τον εχθρό ({d})",
        "nova": f"Έκρηξη γύρω του ({d})",
        "bounce": f"{n} σφαίρες που αναπηδούν στους τοίχους ({d})",
        "wave": f"Κύμα που μεγαλώνει και περνάει μέσα από εχθρούς ({d})",
        "split": f"Βλήμα που σπάει σε {spec.get('splits', 0)} κομμάτια ({d})",
        "chain": f"Κεραυνός που πηδάει σε {spec.get('jumps', 0) + 1} εχθρούς ({d})",
        "flame": f"Φλογοβόλο κοντινής απόστασης ({d} × {n})",
        "dash": f"Ορμάει {spec.get('range', 0)} τετράγωνα χτυπώντας ό,τι βρει ({d})",
        "heal": f"Γιατρεύει τον εαυτό του και τους κοντινούς συμπαίκτες ({int(spec.get('amount', 0) * 100)}%)",
        "shield": f"Ασπίδα για {spec.get('duration')}s: {int(spec.get('reduction', 0) * 100)}% λιγότερη ζημιά",
        "turret": f"Στήνει πυργίσκο που πυροβολεί για {spec.get('duration')}s",
        "jump": f"Πηδάει πάνω από τοίχους και σκάει όταν προσγειωθεί ({d})",
        "teleport": f"Τηλεμεταφέρεται {spec.get('range')} τετράγωνα και ξαναγεμίζει σφαίρες",
        "buff": f"Για {spec.get('duration')}s: πιο γρήγορος, πιο δυνατός, γρήγορη επαναφόρτιση",
        "cloud": f"Σύννεφο που κάνει {d} ζημιά/δευτ. για {spec.get('duration')}s",
        "invis": f"Γίνεται αόρατος για {spec.get('duration')}s (και πιο γρήγορος)",
        "pull": f"Τραβάει τους κοντινούς εχθρούς πάνω του και τους ζαλίζει ({d})",
        "stun": f"Κρουστικό κύμα που ζαλίζει για {spec.get('stun')}s ({d})",
    }.get(t, t)
    txt += _effects(spec)
    if spec.get("breaks_walls"):
        txt += " • σπάει τοίχους"
    return txt
