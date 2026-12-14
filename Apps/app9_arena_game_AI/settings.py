"""Γενικές σταθερές του παιχνιδιού."""

TITLE = "Spark Arena"
SCREEN_W, SCREEN_H = 1280, 720
FPS = 60
TILE = 64                 # μέγεθος ενός tile σε pixels

# Χρώματα
BG_COLOR = (18, 20, 30)
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
YELLOW = (255, 215, 70)

PLAYER_RING = (90, 230, 255)
ALLY_RING = (80, 150, 255)
ENEMY_RING = (255, 70, 70)
BLUE_TEAM = (70, 140, 255)
RED_TEAM = (255, 80, 80)

# Μάχη
REGEN_DELAY = 3.0         # δευτερόλεπτα χωρίς ζημιά/επίθεση πριν αρχίσει η αναγέννηση ζωής
REGEN_RATE = 0.13         # ποσοστό max ζωής ανά δευτερόλεπτο
ATTACK_COOLDOWN = 0.38    # ελάχιστος χρόνος ανάμεσα σε δύο επιθέσεις
BUSH_REVEAL_DIST = 1.7    # (tiles) – σε μικρότερη απόσταση σε βλέπουν μέσα στον θάμνο
REVEAL_ON_ATTACK = 1.0    # δευτερόλεπτα που φαίνεσαι μέσα στον θάμνο αφού επιτεθείς
REVEAL_ON_HIT = 0.0       # ... αφού σε χτυπήσουν (0 = το χτύπημα δεν σε αποκαλύπτει)
BOT_SEARCH_CHANCE = 0.3   # πιθανότητα ένα bot να έρθει να ψάξει τον θάμνο όπου χάθηκες

# Game modes: id -> (όνομα, χρώμα)
MODES = {
    "last_stand": ("Last Stand", (240, 190, 60)),
    "duel": ("Duel", (255, 110, 90)),
    "crystal_rush": ("Crystal Rush", (190, 100, 255)),
    "arena_ball": ("Arena Ball", (80, 200, 255)),
}
MODE_ORDER = ["last_stand", "duel", "crystal_rush", "arena_ball"]
MODE_DESC = {
    "last_stand": "8 παίκτες, όλοι εναντίον όλων. Κερδίζει ο τελευταίος που μένει. Το τοξικό σύννεφο κλείνει!",
    "duel": "1 εναντίον 1, σε μικρή πίστα. Κερδίζει όποιος πάρει πρώτος 2 γύρους.",
    "crystal_rush": "3v3: μάζεψε διαμάντια. Η ομάδα που κρατάει 10 για 15 δευτερόλεπτα κερδίζει.",
    "arena_ball": "3v3: βάλε την μπάλα στο τέρμα του αντιπάλου. Κερδίζει όποιος βάλει 2 γκολ.",
}

# Θέματα χρωμάτων πίστας (αλλάζουν από την επιλογή πίστας με Q/E)
_STEEL = {"steel_top": (138, 142, 158), "steel_side": (88, 92, 106)}
_CRATE = {"crate": (196, 138, 66), "crate_dark": (130, 86, 40)}

THEMES = {
    "desert": {"name": "Έρημος", "ground_a": (214, 186, 130), "ground_b": (204, 176, 122),
               "wall_top": (156, 112, 76), "wall_side": (108, 74, 48),
               "bush": (78, 150, 62), "bush_dark": (44, 102, 40),
               "water": (56, 136, 206), "water_light": (130, 192, 240), **_STEEL, **_CRATE},
    "meadow": {"name": "Λιβάδι", "ground_a": (122, 182, 92), "ground_b": (113, 172, 85),
               "wall_top": (170, 150, 128), "wall_side": (114, 98, 82),
               "bush": (44, 124, 52), "bush_dark": (26, 82, 34),
               "water": (52, 122, 202), "water_light": (120, 176, 236), **_STEEL, **_CRATE},
    "forest": {"name": "Δάσος", "ground_a": (96, 132, 72), "ground_b": (88, 124, 66),
               "wall_top": (118, 94, 72), "wall_side": (78, 60, 46),
               "bush": (34, 98, 46), "bush_dark": (18, 62, 28),
               "water": (42, 102, 152), "water_light": (96, 154, 204), **_STEEL, **_CRATE},
    "snow": {"name": "Χιόνι", "ground_a": (228, 234, 242), "ground_b": (216, 224, 236),
             "wall_top": (156, 176, 206), "wall_side": (104, 124, 156),
             "bush": (72, 134, 112), "bush_dark": (40, 92, 76),
             "water": (92, 172, 232), "water_light": (176, 222, 250), **_STEEL, **_CRATE},
    "lava": {"name": "Ηφαίστειο", "ground_a": (74, 60, 60), "ground_b": (66, 54, 54),
             "wall_top": (116, 84, 74), "wall_side": (72, 52, 46),
             "bush": (150, 76, 42), "bush_dark": (98, 42, 26),
             "water": (232, 92, 24), "water_light": (255, 186, 70), **_STEEL, **_CRATE},
    "night": {"name": "Νύχτα", "ground_a": (54, 60, 92), "ground_b": (49, 55, 85),
              "wall_top": (100, 104, 146), "wall_side": (64, 66, 102),
              "bush": (40, 112, 92), "bush_dark": (24, 72, 60),
              "water": (32, 72, 144), "water_light": (74, 124, 204), **_STEEL, **_CRATE},
    "beach": {"name": "Παραλία", "ground_a": (242, 222, 172), "ground_b": (234, 212, 162),
              "wall_top": (184, 152, 112), "wall_side": (132, 102, 72),
              "bush": (64, 172, 94), "bush_dark": (32, 122, 62),
              "water": (40, 172, 204), "water_light": (134, 224, 238), **_STEEL, **_CRATE},
    "candy": {"name": "Ζαχαρωτά", "ground_a": (250, 204, 224), "ground_b": (244, 192, 214),
              "wall_top": (174, 124, 206), "wall_side": (122, 82, 154),
              "bush": (122, 212, 172), "bush_dark": (72, 162, 122),
              "water": (132, 202, 255), "water_light": (204, 236, 255), **_STEEL, **_CRATE},
}
THEME_KEYS = list(THEMES)
