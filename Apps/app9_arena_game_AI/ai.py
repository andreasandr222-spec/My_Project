"""Απλή τεχνητή νοημοσύνη για τα bots.

Συμπεριφορά:
 - Βρίσκει τον πιο κοντινό εχθρό που ΒΛΕΠΕΙ (όσοι κρύβονται σε θάμνο δεν φαίνονται).
 - Πλησιάζει μέχρι το βεληνεκές του, κρατάει απόσταση και κάνει πλάγιες κινήσεις.
 - Πυροβολεί με λίγη αστοχία και "προβλέπει" την κίνηση του στόχου.
 - Χρησιμοποιεί το super όταν είναι γεμάτο.
 - Όταν έχει λίγη ζωή, τρέχει να κρυφτεί σε θάμνο μακριά από τον εχθρό και περιμένει να γιατρευτεί.
 - Αν ο εχθρός χαθεί μέσα σε θάμνο, συνήθως τα παρατάει· μερικές φορές (BOT_SEARCH_CHANCE)
   πάει να ψάξει κάπου εκεί κοντά, χωρίς να ξέρει την ακριβή θέση.
 - Αν δεν βλέπει κανέναν, περιπλανιέται ή στήνει ενέδρα σε θάμνο.
"""
import math
import random

from settings import TILE, BOT_SEARCH_CHANCE
import admin

SIGHT = 11 * TILE

# δυσκολία: (σφάλμα στόχευσης rad, χρόνος ανάμεσα σε βολές, πρόβλεψη κίνησης, καθυστέρηση super)
DIFFICULTY = {
    "easy":   {"acc": (0.22, 0.38), "shoot": (0.9, 1.7), "lead": 0.0, "super_delay": (1.5, 3.5)},
    "normal": {"acc": (0.08, 0.2), "shoot": (0.45, 1.1), "lead": 0.6, "super_delay": (0.3, 1.2)},
    "hard":   {"acc": (0.02, 0.07), "shoot": (0.25, 0.6), "lead": 0.95, "super_delay": (0.0, 0.3)},
}


class BotBrain:
    def __init__(self, bot, rng=None, difficulty="normal"):
        self.bot = bot
        self.rng = rng or random.Random()
        self.difficulty = difficulty if difficulty in DIFFICULTY else "normal"
        self.level = DIFFICULTY[self.difficulty]
        self.super_wait = 0.0
        self.path = []
        self.path_goal = None
        self.path_timer = 0.0
        self.shoot_timer = self.rng.uniform(0.4, 1.0)
        self.strafe_dir = self.rng.choice((-1, 1))
        self.strafe_timer = 0.0
        self.wander_goal = None
        self.wander_is_bush = False
        self.camp_timer = 0.0
        self.hide_spot = None
        self.hide_timer = 0.0
        self.last_seen = None
        self.last_seen_timer = 0.0
        self.lost_target = None
        self.stuck_timer = 0.0
        self.unstick_timer = 0.0
        self.unstick_dir = (0.0, 0.0)
        self.accuracy = self.rng.uniform(*self.level["acc"])   # σφάλμα στόχευσης σε rad

    # ---------- στόχος ----------
    def pick_target(self, game):
        b = self.bot
        best, bd = None, SIGHT
        for o in game.brawlers:
            if o is b or not o.alive or o.team == b.team:
                continue
            if not game.is_visible_to(o, b):
                continue
            d = math.hypot(o.x - b.x, o.y - b.y)
            if d < bd:
                best, bd = o, d
        return best

    def nearest_threat(self, game):
        b = self.bot
        best, bd = None, SIGHT
        for o in game.brawlers:
            if o.alive and o.team != b.team:
                d = math.hypot(o.x - b.x, o.y - b.y)
                if d < bd:
                    best, bd = o, d
        return best

    # ---------- θάμνοι ----------
    def find_hide_spot(self, game, threat):
        """Θάμνος κοντά σε μένα, που να είναι πιο μακριά από τον εχθρό απ' ό,τι εγώ."""
        b = self.bot
        best, best_score = None, 1e18
        my_td = math.hypot(threat.x - b.x, threat.y - b.y) if threat else 0
        for bx, by in game.map.bushes:
            d_me = math.hypot(bx - b.x, by - b.y)
            if d_me > 14 * TILE:
                continue
            score = d_me
            if threat:
                d_th = math.hypot(bx - threat.x, by - threat.y)
                if d_th < my_td + TILE:
                    continue
                score -= d_th * 0.3
            if score < best_score:
                best, best_score = (bx, by), score
        return best

    # ---------- πλοήγηση ----------
    def navigate(self, gx, gy, game, dt):
        b = self.bot
        m = game.map
        if m.walk_clear(b.x, b.y, gx, gy, b.radius - 2):
            self.path = []
            return _norm(gx - b.x, gy - b.y)
        self.path_timer -= dt
        if not self.path or self.path_timer <= 0 or self.path_goal is None or \
                math.hypot(self.path_goal[0] - gx, self.path_goal[1] - gy) > TILE * 2:
            self.path = m.find_path(b.x, b.y, gx, gy)
            self.path_goal = (gx, gy)
            self.path_timer = 0.6
        while self.path and math.hypot(self.path[0][0] - b.x, self.path[0][1] - b.y) < 14:
            self.path.pop(0)
        if self.path:
            nxt = self.path[0]
            if len(self.path) > 1 and m.walk_clear(b.x, b.y, *self.path[1], b.radius - 2):
                self.path.pop(0)
                nxt = self.path[0]
            return _norm(nxt[0] - b.x, nxt[1] - b.y)
        return _norm(gx - b.x, gy - b.y)

    def go_to(self, gx, gy, game, dt, arrive=10):
        b = self.bot
        if math.hypot(gx - b.x, gy - b.y) < arrive:
            return 0.0, 0.0
        return self.navigate(gx, gy, game, dt)

    # ---------- κύριο update ----------
    def update(self, dt, game):
        b = self.bot
        if not b.alive or admin.bots_mode() == "frozen":     # Admin cheat: ακίνητα bots
            return
        if not b.can_act:            # ζαλισμένο, ή σε ορμή/άλμα
            return
        m = game.map
        rng = self.rng
        target = self.pick_target(game)
        mx = my = 0.0

        self.strafe_timer -= dt
        if self.strafe_timer <= 0:
            self.strafe_dir *= -1
            self.strafe_timer = rng.uniform(0.6, 1.6)
        self.hide_timer -= dt
        self.last_seen_timer -= dt

        low_hp = b.hp < b.max_hp * 0.35
        if target is None and self.lost_target is not None:
            self.on_target_lost(game)
        if b.super_ready:
            self.super_wait -= dt
        else:
            self.super_wait = rng.uniform(*self.level["super_delay"])

        # στόχος του mode (διαμάντια, μπάλα, τοξικό σύννεφο)
        obj = game.mode.bot_objective(b)
        if obj and obj.get("target") is not None:       # π.χ. αυτός που έχει την μπάλα
            ft = obj["target"]
            if ft.alive and game.is_visible_to(ft, b):
                target = ft
        if obj and "kick" in obj:            # έχω την μπάλα: πάω προς το τέρμα και σουτάρω
            if obj["kick"] is not None:
                game.fire(b, obj["kick"], False)
            mx, my = self.go_to(*obj["point"], game, dt)
            self.finish_move(mx, my, dt, game, None)
            return
        urgent = obj is not None and obj.get("urgent") and not (low_hp and target)
        if urgent:
            mx, my = self.go_to(*obj["point"], game, dt, arrive=TILE * 0.4)
            if target:
                self.attack(game, target, dt)
            self.finish_move(mx, my, dt, game, target)
            return
        if target:
            self.lost_target = target
            self.last_seen = (target.x, target.y)
            self.last_seen_timer = 3.5
            self.camp_timer = 0
            dx, dy = target.x - b.x, target.y - b.y
            d = math.hypot(dx, dy) or 1
            ux, uy = dx / d, dy / d
            los = m.line_clear(b.x, b.y, target.x, target.y)
            lobber = b.attack_spec["type"] == "lob"
            can_hit = los or lobber          # οι βόμβες περνάνε πάνω από τοίχους
            if low_hp and d < b.attack_range * 1.4:
                mx, my = self.flee(game, target, ux, uy, dt)
            elif not can_hit or d > b.attack_range * 0.85:
                mx, my = self.navigate(target.x, target.y, game, dt)
            elif d < b.attack_range * 0.45:
                mx, my = -ux - uy * 0.6 * self.strafe_dir, -uy + ux * 0.6 * self.strafe_dir
            else:
                mx, my = -uy * self.strafe_dir, ux * self.strafe_dir

            self.attack(game, target, dt)
        elif b.super_ready and b.super_spec["type"] in ("heal", "shield") and b.hp < b.max_hp * 0.5:
            game.fire(b, None, True)
        elif low_hp or (b.hp < b.max_hp * 0.6 and game.time - b.last_hurt < 4):
            # κρύψου σε θάμνο και γιατρέψου
            if self.hide_spot is None or self.hide_timer <= 0:
                self.hide_spot = self.find_hide_spot(game, self.nearest_threat(game))
                self.hide_timer = 2.0
            if self.hide_spot:
                mx, my = self.go_to(*self.hide_spot, game, dt)
        elif self.last_seen and self.last_seen_timer > 0:
            # πήγαινε εκεί που τον είδες τελευταία φορά (μπορεί να κρύφτηκε σε θάμνο)
            mx, my = self.go_to(*self.last_seen, game, dt, arrive=TILE * 0.6)
            if mx == my == 0:
                self.last_seen = None
        elif obj is not None:
            mx, my = self.go_to(*obj["point"], game, dt, arrive=TILE * 0.5)
        elif self.camp_timer > 0:
            self.camp_timer -= dt          # ενέδρα: μένει ακίνητο μέσα στον θάμνο
        else:
            if self.wander_goal is None or math.hypot(self.wander_goal[0] - b.x,
                                                      self.wander_goal[1] - b.y) < TILE * 0.5:
                if self.wander_goal is not None and self.wander_is_bush:
                    self.camp_timer = rng.uniform(1.5, 4.0)
                if m.bushes and rng.random() < 0.4:
                    self.wander_goal = rng.choice(m.bushes)
                    self.wander_is_bush = True
                else:
                    self.wander_goal = m.random_open_point(rng)
                    self.wander_is_bush = False
            if self.camp_timer <= 0:
                mx, my = self.navigate(*self.wander_goal, game, dt)
        self.finish_move(mx, my, dt, game, target)

    def attack(self, game, target, dt):
        b = self.bot
        if admin.bots_mode() == "passive":                    # Admin cheat: δεν επιτίθενται
            return
        d = math.hypot(target.x - b.x, target.y - b.y)
        los = game.map.line_clear(b.x, b.y, target.x, target.y)
        self.shoot_timer -= dt
        if los or b.attack_spec["type"] == "lob":       # οι βόμβες περνάνε πάνω από τοίχους
            aim = self.aim_at(target, b.attack_spec.get("proj_speed", 900))
            if d <= b.attack_range * 0.95 and self.shoot_timer <= 0 and b.can_attack():
                game.fire(b, aim, False, dist=d)
                self.shoot_timer = self.rng.uniform(*self.level["shoot"])
        if b.super_ready and self.super_wait <= 0:
            self.try_super(game, target, d, los)

    def finish_move(self, mx, my, dt, game, target):
        b = self.bot
        m = game.map
        rng = self.rng
        # αν κόλλησε σε τοίχο, κινήσου τυχαία για λίγο
        if self.unstick_timer > 0:
            self.unstick_timer -= dt
            mx, my = self.unstick_dir
        ox, oy = b.x, b.y
        b.move(mx, my, dt, m)
        if (mx or my) and math.hypot(b.x - ox, b.y - oy) < b.speed * dt * 0.25:
            self.stuck_timer += dt
            if self.stuck_timer > 0.35:
                a = rng.uniform(0, math.tau)
                self.unstick_dir = (math.cos(a), math.sin(a))
                self.unstick_timer = 0.4
                self.stuck_timer = 0
                self.path = []
                self.wander_goal = None
                self.hide_spot = None
        else:
            self.stuck_timer = 0
        if target:   # κοιτάει πάντα τον στόχο
            b.facing = _norm(target.x - b.x, target.y - b.y)

    def on_target_lost(self, game):
        """Ο στόχος μόλις εξαφανίστηκε από τα μάτια μας."""
        lt, self.lost_target = self.lost_target, None
        if not lt.alive or self.last_seen is None:
            self.last_seen = None
            return
        if game.map.in_bush(lt.x, lt.y):
            if self.rng.random() >= BOT_SEARCH_CHANCE:
                self.last_seen = None        # "χάθηκε στον θάμνο" – το παρατάει
                self.wander_goal = None
                return
            # ψάχνει κάπου κοντά, όχι στο ακριβές σημείο
            lx, ly = self.last_seen
            self.last_seen = (lx + self.rng.uniform(-2, 2) * TILE, ly + self.rng.uniform(-2, 2) * TILE)
            self.last_seen_timer = 2.5

    def try_super(self, game, target, d, los):
        """Κάθε είδος super χρησιμοποιείται τη σωστή στιγμή."""
        b = self.bot
        st = b.super_spec["type"]
        aim = self.aim_at(target, b.super_spec.get("proj_speed", 900))
        hurt = b.hp < b.max_hp * 0.55
        reach = b.super_range
        use, direction, dist = False, aim, d
        if st in ("heal", "shield"):
            use = hurt and d < b.attack_range * 1.5
        elif st in ("buff", "invis"):
            use = d < b.attack_range * 1.3
        elif st == "teleport":
            if b.hp < b.max_hp * 0.35:            # δραπέτευση
                use, direction, dist = True, (b.x - target.x, b.y - target.y), reach
            else:
                use = d > b.attack_range and d < reach + b.attack_range
                dist = max(0.0, d - b.attack_range * 0.7)
        elif st == "turret":
            use = d < 7 * TILE
        elif st in ("pull", "stun", "nova"):
            use = d < reach * 0.8
        elif st == "dash":
            use = los and d < reach * 0.9
        elif st in ("jump", "cloud", "lob"):
            use = d <= reach
        else:                                      # βλήματα / ακτίνες
            use = los and d <= reach * 0.85
        if use:
            game.fire(b, direction, True, dist=min(dist, reach))

    def flee(self, game, threat, ux, uy, dt):
        if self.hide_spot is None or self.hide_timer <= 0:
            self.hide_spot = self.find_hide_spot(game, threat)
            self.hide_timer = 1.5
        if self.hide_spot:
            return self.go_to(*self.hide_spot, game, dt)
        return -ux - uy * 0.5 * self.strafe_dir, -uy + ux * 0.5 * self.strafe_dir

    def aim_at(self, target, proj_speed):
        b = self.bot
        d = math.hypot(target.x - b.x, target.y - b.y)
        t = d / proj_speed * self.level["lead"]   # πρόβλεψη κίνησης (ανάλογα με τη δυσκολία)
        ax, ay = target.x + target.vx * t, target.y + target.vy * t
        ang = math.atan2(ay - b.y, ax - b.x) + self.rng.gauss(0, self.accuracy)
        return math.cos(ang), math.sin(ang)


def _norm(x, y):
    d = math.hypot(x, y)
    if d < 1e-6:
        return 0.0, 0.0
    return x / d, y / d
