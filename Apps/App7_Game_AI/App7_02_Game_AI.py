"""Τα 8 βασίλεια, οι τροποποιητές και οι τύποι αποστολών."""

# Κάθε βασίλειο έχει 5 ορόφους. Ο 5ος είναι πάντα η αρένα του αρχηγού.
# gens: γεννήτρια χάρτη ανά όροφο  (cave | rooms | arena | maze | islands)
REALMS = [
    dict(
        id="forest", name="Ψιθυριστό Δάσος", short="Δάσος", level_rec=1,
        desc="Αρχαία δέντρα που ψιθυρίζουν. Εδώ ξεκινά κάθε θρύλος.",
        lore=["Το δάσος ήταν κάποτε σπίτι ειρήνης.", "Τώρα ο Αρχαίος Δρυς έχει τρελαθεί από την κατάρα.",
              "Κόψε τις ρίζες της καταστροφής."],
        colors=dict(bg="#0c1a10", floor="#1d3a22", floor2="#1a3320", wall="#0b2412", wall_top="#2f6b3a",
                    hazard="#7a9a1c", accent="#7bd88f", deco="#3f8f4e", pit="#050d07", ambient="#a8e6a1"),
        gens=["cave", "cave", "rooms", "islands", "arena"],
        hazard=dict(name="Αγκάθια", dps=6, status=None, kind="thorns"),
        ambient="leaves", deco="grass", boss="treant", gold_mult=1.0, xp_mult=1.0,
        tiers=dict(
            t1=["moss_slime", "wolf", "goblin_archer"],
            t2=["boar", "thorn_sprout", "moss_slime", "wolf"],
            t3=["druid", "boar", "goblin_archer", "thorn_sprout"],
        ),
        elites=["boar", "druid", "wolf"],
    ),
    dict(
        id="desert", name="Καμένη Έρημος", short="Έρημος", level_rec=6,
        desc="Ατελείωτες θύελλες άμμου και κρυμμένοι τάφοι.",
        lore=["Η Βασίλισσα της Σφίγγας φυλάει ένα μυστικό.", "Όποιος το ακούσει δεν γυρνά ποτέ.",
              "Η άμμος δεν ξεχνά κανέναν."],
        colors=dict(bg="#2a2010", floor="#bfa066", floor2="#b5965c", wall="#6b4d1f", wall_top="#a67c3a",
                    hazard="#d9a441", accent="#ffd27a", deco="#8f6a2a", pit="#3a2a10", ambient="#ffe9b0"),
        gens=["arena", "cave", "rooms", "arena", "arena"],
        hazard=dict(name="Κινούμενη Άμμος", dps=0, status=("slow", 1.5, 0.5), kind="sand"),
        ambient="sand", deco="cactus", boss="sphinx", gold_mult=1.2, xp_mult=1.15,
        tiers=dict(
            t1=["scarab", "scorpion", "cobra"],
            t2=["mummy", "scorpion", "scarab", "sand_burrower"],
            t3=["sand_wraith", "dune_golem", "cobra", "mummy"],
        ),
        elites=["mummy", "dune_golem", "sand_wraith"],
    ),
    dict(
        id="ice", name="Παγωμένες Κορυφές", short="Πάγος", level_rec=12,
        desc="Φυσά ένας άνεμος που παγώνει το αίμα. Ο πάγος γλιστράει.",
        lore=["Ο Γίγαντας του Πάγου ξύπνησε ξανά.", "Κάθε βήμα του ραγίζει τα βουνά.",
              "Ζέστανε τη γη με τη φλόγα σου."],
        colors=dict(bg="#0c1a24", floor="#9fd0e6", floor2="#8fc3dc", wall="#3b6a85", wall_top="#d6f1ff",
                    hazard="#4fa3d1", accent="#e0f7ff", deco="#bfe6f7", pit="#0a1620", ambient="#ffffff"),
        gens=["cave", "islands", "rooms", "cave", "arena"],
        hazard=dict(name="Παγωμένο Νερό", dps=3, status=("freeze", 1.2, 1.0), kind="water"),
        ambient="snow", deco="icicle", boss="frost_giant", gold_mult=1.35, xp_mult=1.3,
        tiers=dict(
            t1=["snow_imp", "ice_archer", "icicle_turret"],
            t2=["yeti", "frost_mage", "snow_imp", "ice_wolf"],
            t3=["snowman_bomber", "yeti", "frost_mage", "ice_wolf"],
        ),
        elites=["yeti", "frost_mage", "ice_wolf"],
        ice_floor=True,
    ),
    dict(
        id="lava", name="Πυρήνας του Ηφαιστείου", short="Ηφαίστειο", level_rec=18,
        desc="Ποτάμια λάβας και φωτιά που δεν σβήνει ποτέ.",
        lore=["Ο Δράκος της Μάγματος κοιμόταν κάτω από το βουνό.", "Η κραυγή του έκαψε τον ουρανό.",
              "Πέρνα τα ποτάμια της φωτιάς."],
        colors=dict(bg="#1c0806", floor="#4a2420", floor2="#411f1b", wall="#240c0a", wall_top="#8a3320",
                    hazard="#ff5a1f", accent="#ffb347", deco="#7a2f1a", pit="#120403", ambient="#ff9a3c"),
        gens=["islands", "cave", "rooms", "islands", "arena"],
        hazard=dict(name="Λάβα", dps=14, status=("burn", 3.0, 6.0), kind="lava"),
        ambient="embers", deco="ember", boss="magma_drake", gold_mult=1.5, xp_mult=1.5,
        tiers=dict(
            t1=["fire_imp", "magma_slime", "ember_bat"],
            t2=["cinder_knight", "bomber_imp", "fire_imp", "flame_mage"],
            t3=["lava_serpent", "cinder_knight", "flame_mage", "bomber_imp"],
        ),
        elites=["cinder_knight", "lava_serpent", "flame_mage"],
    ),
    dict(
        id="swamp", name="Στοιχειωμένο Βάλτο", short="Βάλτος", level_rec=24,
        desc="Ομίχλη, δηλητήριο και φώτα που σε οδηγούν στον όλεθρο.",
        lore=["Η Μάγισσα του Βάλτου μαγειρεύει κάτι στο καζάνι της.", "Ο αέρας βρομάει σαπίλα και μαγεία.",
              "Μην ακολουθήσεις τα φώτα."],
        colors=dict(bg="#0d150d", floor="#38472a", floor2="#323f26", wall="#1a2414", wall_top="#55703a",
                    hazard="#8fd13f", accent="#c8ff7a", deco="#4f6a33", pit="#0a0f08", ambient="#d4ff9a"),
        gens=["cave", "maze", "islands", "cave", "arena"],
        hazard=dict(name="Δηλητηριώδες Νερό", dps=5, status=("poison", 4.0, 4.0), kind="water"),
        ambient="spores", deco="mushroom", boss="swamp_hag", gold_mult=1.7, xp_mult=1.7,
        tiers=dict(
            t1=["bog_toad", "zombie", "spore_pod"],
            t2=["wisp", "leech", "zombie", "bog_toad"],
            t3=["witch", "bog_healer", "wisp", "leech"],
        ),
        elites=["witch", "bog_toad", "leech"],
    ),
    dict(
        id="ruins", name="Ξεχασμένα Ερείπια", short="Ερείπια", level_rec=30,
        desc="Ένα βασίλειο νεκρών που αρνούνται να πεθάνουν.",
        lore=["Ο Βασιλιάς Λιτς κυβερνά με φρίκη.", "Οι στρατιώτες του σηκώνονται ξανά και ξανά.",
              "Σπάσε το φυλαχτό της ζωής του."],
        colors=dict(bg="#101018", floor="#4a4a5e", floor2="#44445a", wall="#22222f", wall_top="#6f7090",
                    hazard="#b5b5d6", accent="#c9c9ff", deco="#60607a", pit="#08080d", ambient="#d0d0ff"),
        gens=["rooms", "maze", "rooms", "maze", "arena"],
        hazard=dict(name="Αγκάθια Παγίδας", dps=10, status=("bleed", 3.0, 5.0), kind="spikes"),
        ambient="motes", deco="bones", boss="lich_king", gold_mult=1.9, xp_mult=1.9,
        tiers=dict(
            t1=["skeleton", "skeleton_archer", "ghost"],
            t2=["gargoyle", "bone_knight", "skeleton", "cultist"],
            t3=["necromancer", "bone_knight", "ghost", "cultist"],
        ),
        elites=["bone_knight", "necromancer", "gargoyle"],
    ),
    dict(
        id="crystal", name="Σπήλαια Κρυστάλλων", short="Κρύσταλλοι", level_rec=36,
        desc="Κρύσταλλα που τραγουδούν και διαθλούν κάθε φως.",
        lore=["Ο Κολοσσός των Πρισμάτων φυλά την καρδιά του βουνού.", "Κάθε ακτίνα του κόβει πέτρα και ατσάλι.",
              "Σπάσε τον καθρέφτη του."],
        colors=dict(bg="#120a22", floor="#3a2d66", floor2="#33275c", wall="#1c1238", wall_top="#8a6ae0",
                    hazard="#ff5fd0", accent="#ff9af0", deco="#7a5cd8", pit="#08040f", ambient="#f0b8ff"),
        gens=["cave", "islands", "arena", "cave", "arena"],
        hazard=dict(name="Ηλεκτρικοί Κρύσταλλοι", dps=12, status=("stun", 0.6, 1.0), kind="crystal"),
        ambient="sparkles", deco="crystal", boss="prism_colossus", gold_mult=2.1, xp_mult=2.1,
        tiers=dict(
            t1=["crystal_bug", "shard_shooter", "gem_bat"],
            t2=["crystal_golem", "geode", "crystal_bug", "crystal_leaper"],
            t3=["prism_mage", "crystal_golem", "geode", "gem_bat"],
        ),
        elites=["crystal_golem", "prism_mage", "crystal_leaper"],
    ),
    dict(
        id="void", name="Κάστρο του Κενού", short="Κενό", level_rec=42,
        desc="Εδώ τελειώνει ο κόσμος. Και αρχίζει ο εφιάλτης.",
        lore=["Ο Αυτοκράτορας του Κενού περιμένει στον θρόνο.", "Δεν έχει όνομα. Δεν έχει πρόσωπο.",
              "Μόνο ένας ήρωας μπορεί να τον σταματήσει."],
        colors=dict(bg="#050308", floor="#1e1630", floor2="#1a122a", wall="#0c0716", wall_top="#5b2d91",
                    hazard="#a020f0", accent="#d9a0ff", deco="#442266", pit="#000000", ambient="#c080ff"),
        gens=["islands", "maze", "rooms", "islands", "arena"],
        hazard=dict(name="Φλόγες Κενού", dps=16, status=("slow", 2.0, 0.6), kind="void"),
        ambient="void", deco="void", boss="void_emperor", gold_mult=2.5, xp_mult=2.5,
        tiers=dict(
            t1=["void_walker", "eye", "void_wisp"],
            t2=["tentacle", "shadow_knight", "void_bomber", "void_walker"],
            t3=["devourer", "void_priest", "shadow_knight", "eye"],
        ),
        elites=["shadow_knight", "devourer", "void_priest"],
    ),
]
REALM_BY_ID = {r["id"]: r for r in REALMS}
FLOORS_PER_REALM = 5

# ----------------------------------------------------------------------
#  Αποστολές ορόφου (αλλάζουν τον τρόπο που παίζεται κάθε όροφος)
# ----------------------------------------------------------------------
OBJECTIVES = {
    "clear": dict(name="Εκκαθάριση", desc="Σκότωσε όλους τους εχθρούς"),
    "survive": dict(name="Επιβίωση", desc="Άντεξε μέχρι να τελειώσει ο χρόνος"),
    "totems": dict(name="Τοτέμ", desc="Κατέστρεψε όλα τα τοτέμ του σκότους"),
    "shards": dict(name="Θραύσματα", desc="Μάζεψε τα θραύσματα από τους ήρωες-εχθρούς"),
    "boss": dict(name="Αρχηγός", desc="Νίκησε τον φύλακα του βασιλείου"),
}


def objective_for(floor_no, rng):
    """floor_no 1..5. Ο 5ος είναι πάντα αρχηγός."""
    if floor_no >= 5:
        return "boss"
    pool = {1: ["clear"], 2: ["clear", "survive"], 3: ["totems", "clear", "survive"],
            4: ["shards", "totems", "survive"]}[floor_no]
    return rng.choice(pool)


# ----------------------------------------------------------------------
#  Τροποποιητές (mutators): ό,τι κάνει κάθε όροφο διαφορετικό
# ----------------------------------------------------------------------
MUTATORS = {
    "dark": dict(name="Σκοτάδι", desc="Βλέπεις μόνο κοντά σου", color="#9a8cff"),
    "swarm": dict(name="Σμήνος", desc="Πολλοί περισσότεροι αλλά πιο αδύναμοι εχθροί", color="#ff9f43"),
    "elite_hunt": dict(name="Κυνήγι Ηρώων", desc="Περισσότεροι ήρωες-εχθροί, καλύτερα λάφυρα", color="#ffd166"),
    "cursed": dict(name="Κατάρα", desc="Δεν πέφτουν πηγές ζωής", color="#ff5577"),
    "fast_foes": dict(name="Γρήγοροι Εχθροί", desc="Όλοι οι εχθροί κινούνται +25%", color="#38bdf8"),
    "volatile": dict(name="Ασταθείς", desc="Οι εχθροί εκρήγνυνται όταν πεθαίνουν", color="#fb923c"),
    "treasure": dict(name="Θησαυρός", desc="Πολλά σεντούκια και χρυσός", color="#4ade80"),
    "glass": dict(name="Γυάλινο Κανόνι", desc="Κάνεις και παίρνεις διπλή ζημιά", color="#c084fc"),
    "regen_foes": dict(name="Αναγέννηση", desc="Οι εχθροί γιατρεύονται αργά", color="#7bd88f"),
    "storm": dict(name="Καταιγίδα", desc="Κεραυνοί πέφτουν τυχαία στον χάρτη", color="#e0f7ff"),
    "quake": dict(name="Σεισμός", desc="Η γη τρέμει και ανοίγουν ρωγμές", color="#d9a441"),
    "cold_snap": dict(name="Παγετός", desc="Όλα κινούνται πιο αργά, και εσύ", color="#9fd0e6"),
}


def pick_mutators(floor_no, loop, rng):
    """Επιστρέφει λίστα με κλειδιά τροποποιητών για τον όροφο."""
    if floor_no >= 5:
        return rng.sample(["glass", "fast_foes", "storm"], k=1) if loop > 0 else []
    n = 0
    if floor_no >= 2 and rng.random() < 0.55:
        n = 1
    if floor_no >= 4 and rng.random() < 0.5:
        n = 2
    if loop >= 1 and rng.random() < 0.5:
        n += 1
    return rng.sample(list(MUTATORS), k=min(n, 3))


# Βαθμοί δυσκολίας (New Game+ ως «Κύκλοι»)
LOOP_NAMES = ["Κανονικό", "Δύσκολο", "Εφιάλτης", "Κόλαση", "Θρύλος"]


def loop_scale(loop):
    """Πολλαπλασιαστής ζωής/ζημιάς εχθρών ανά κύκλο."""
    return 1.0 + 1.1 * loop + 0.12 * loop * loop