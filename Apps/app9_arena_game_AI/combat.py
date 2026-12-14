"""Μάχη: όλοι οι τρόποι επίθεσης, τα supers, η ζημιά και τα εφέ (ζάλη, κάψιμο...)."""
import math

from settings import TILE, ATTACK_COOLDOWN, REVEAL_ON_ATTACK, YELLOW, WHITE
from entities import (Projectile, Lob, Turret, Cloud, RingFx, BeamFx, SlashFx, ChainFx,
                      FloatText, Particle)
import audio
import controls

PROJECTILE_TYPES = {"shot", "flame", "homing", "bounce", "boomerang", "wave", "split", "burst"}
DASH_SPEED = 1100


def norm(x, y):
    d = math.hypot(x, y)
    if d < 1e-6:
        return 0.0, 0.0
    return x / d, y / d


def aim_distance(mag, reach):
    """Με το δεξί stick: όσο πιο πολύ το σπρώχνεις, τόσο πιο μακριά (για βόμβες/άλματα)."""
    return reach * max(0.25, min(1.0, (mag - 0.3) / 0.7))


class Combat:
    def __init__(self, game):
        self.game = game

    # ================= ΕΠΙΘΕΣΗ =================
    def fire(self, b, direction, is_super, dist=None):
        g = self.game
        if not b.alive or not b.can_act:
            return False
        if g.mode.intercept_fire(b, direction, is_super):    # π.χ. σουτ με την μπάλα
            return True
        if is_super:
            if not b.super_ready:
                return False
            spec = b.super_spec
            b.super_charge = 0.0
            reach = b.super_range
        else:
            if not b.can_attack():
                return False
            spec = b.attack_spec
            b.ammo -= 1
            b.attack_cd = ATTACK_COOLDOWN
            reach = b.attack_range
        if direction is None:
            tgt = g.auto_target(b, reach)
            if tgt:
                direction = (tgt.x - b.x, tgt.y - b.y)
                dist = math.hypot(*direction)
            else:
                direction = b.facing
        elif dist is None:
            mag = math.hypot(*direction)
            if mag < 0.999:
                dist = aim_distance(mag, reach)
        ux, uy = norm(*direction)
        if ux == uy == 0:
            ux, uy = b.facing
        b.facing = (ux, uy)
        b.last_attack = g.time
        b.reveal = max(b.reveal, REVEAL_ON_ATTACK)
        t = spec["type"]
        if t != "invis":
            b.invis_t = 0.0                 # αν επιτεθείς, η αορατότητα χάνεται
        ang = math.atan2(uy, ux)
        reach_px = dist if dist else reach
        reach_px = min(reach_px, reach)

        if t == "burst":
            n = spec.get("count", 4)
            for i in range(n):
                off = math.radians(spec.get("spread", 0)) * ((i % 3) - 1) * 0.5
                b.burst_queue.append([i * spec.get("interval", 0.07), ang + off, spec, is_super])
        elif t in PROJECTILE_TYPES:
            self.volley(b, spec, ang, is_super)
        elif t == "lob":
            g.lobs.append(Lob(b, *self.clamp_point(b.x + ux * reach_px, b.y + uy * reach_px), spec, is_super))
        elif t == "melee":
            self.melee(b, spec, ang, is_super)
        elif t == "beam":
            self.beam(b, spec, ang, is_super)
        elif t == "nova":
            self.nova(b, spec, is_super)
        elif t == "chain":
            self.chain(b, spec, ang, is_super)
        else:
            self.special(b, spec, ang, ux, uy, reach_px)
        if is_super and b.is_player:
            controls.rumble(0.3, 0.8, 180)
        snd = "super" if is_super else ("shoot_heavy" if t in ("lob", "melee", "nova") else "shoot")
        audio.play_at(snd, b.x, b.y, g, 1.0 if b is g.player else 0.6)
        return True

    def volley(self, b, spec, ang, is_super):
        n = spec.get("count", 1)
        spread = math.radians(spec.get("spread", 0))
        for i in range(n):
            off = (i - (n - 1) / 2) * (spread / (n - 1)) if n > 1 else 0.0
            self.spawn(b, spec, ang + off, is_super)

    def spawn(self, b, spec, ang, is_super):
        sx = b.x + math.cos(ang) * (b.radius + 6)
        sy = b.y + math.sin(ang) * (b.radius + 6)
        self.game.projectiles.append(Projectile(b, sx, sy, ang, spec, is_super))

    def update_bursts(self, dt):
        for b in self.game.brawlers:
            if not b.burst_queue:
                continue
            for item in b.burst_queue:
                item[0] -= dt
            ready = [it for it in b.burst_queue if it[0] <= 0]
            b.burst_queue = [it for it in b.burst_queue if it[0] > 0]
            if b.alive and b.stun_t <= 0:
                for _, ang, spec, is_super in ready:
                    self.spawn(b, spec, ang, is_super)

    def split(self, pr):
        """Το βλήμα σπάει σε μικρότερα κομμάτια γύρω-γύρω."""
        child = {"type": "shot", "proj_speed": 700, "radius": 6, "range": 2.6,
                 "color": pr.color, "damage": pr.split_damage, "effect": pr.effect}
        for i in range(pr.splits):
            a = i * math.tau / pr.splits
            x, y = pr.x - pr.vx * 0.02, pr.y - pr.vy * 0.02
            c = Projectile(pr.owner, x, y, a, child, pr.is_super, child=True)
            c.no_charge = pr.no_charge
            self.game.projectiles.append(c)

    # ---------- άμεσες επιθέσεις ----------
    def melee(self, b, spec, ang, is_super):
        g = self.game
        reach = spec.get("range", b.data["range"]) * TILE
        half = math.radians(spec.get("spread", 100)) / 2
        for e in g.targets_of(b):
            dx, dy = e.x - b.x, e.y - b.y
            d = math.hypot(dx, dy)
            if d > reach + e.radius:
                continue
            diff = abs((math.atan2(dy, dx) - ang + math.pi) % math.tau - math.pi)
            if diff <= half + math.atan2(e.radius, max(d, 1)) and g.map.line_clear(b.x, b.y, e.x, e.y):
                self.hit(e, spec.get("damage", 0), b, spec.get("effect"), is_super, (b.x, b.y))
        g.effects.append(SlashFx(b.x, b.y, ang, half, reach, tuple(spec.get("color", WHITE))))

    def beam(self, b, spec, ang, is_super):
        g = self.game
        reach = spec.get("range", b.data["range"]) * TILE
        ux, uy = math.cos(ang), math.sin(ang)
        x0, y0 = b.x + ux * b.radius, b.y + uy * b.radius
        length = 0.0
        breaks = is_super and spec.get("breaks_walls")
        while length < reach:
            px, py = x0 + ux * length, y0 + uy * length
            tx, ty = int(px // TILE), int(py // TILE)
            if g.map.blocks_shot(tx, ty):
                if is_super and g.map.can_break(tx, ty, breaks):
                    g.map.break_tile(tx, ty)
                    g.on_tile_broken(tx, ty)
                else:
                    break
            length += 8
        x1, y1 = x0 + ux * length, y0 + uy * length
        half_w = spec.get("width", 14) / 2
        for e in g.targets_of(b):
            # απόσταση του στόχου από το ευθύγραμμο τμήμα της ακτίνας
            t = max(0.0, min(length, (e.x - x0) * ux + (e.y - y0) * uy))
            cx, cy = x0 + ux * t, y0 + uy * t
            if math.hypot(e.x - cx, e.y - cy) <= half_w + e.radius:
                self.hit(e, spec.get("damage", 0), b, spec.get("effect"), is_super, (b.x, b.y))
        g.effects.append(BeamFx(x0, y0, x1, y1, spec.get("width", 14), tuple(spec.get("color", WHITE))))

    def nova(self, b, spec, is_super, extra_effect=None):
        g = self.game
        radius = spec.get("aoe", 2.8) * TILE
        eff = dict(spec.get("effect") or {})
        if extra_effect:
            eff.update(extra_effect)
        for e in g.targets_of(b):
            if math.hypot(e.x - b.x, e.y - b.y) <= radius + e.radius:
                if is_super or g.map.line_clear(b.x, b.y, e.x, e.y):
                    self.hit(e, spec.get("damage", 0), b, eff or None, is_super, (b.x, b.y))
        if is_super:
            self.break_area(b.x, b.y, radius, spec.get("breaks_walls", False))
        g.effects.append(RingFx(b.x, b.y, radius, tuple(spec.get("color", WHITE))))

    def chain(self, b, spec, ang, is_super):
        g = self.game
        reach = spec.get("range", b.data["range"]) * TILE
        best, bd = None, reach
        for e in g.targets_of(b, visible_only=True):
            dx, dy = e.x - b.x, e.y - b.y
            d = math.hypot(dx, dy)
            diff = abs((math.atan2(dy, dx) - ang + math.pi) % math.tau - math.pi)
            if d <= bd and diff < math.radians(40) and g.map.line_clear(b.x, b.y, e.x, e.y):
                best, bd = e, d
        color = tuple(spec.get("color", (255, 240, 120)))
        if best is None:
            g.effects.append(ChainFx([(b.x, b.y), (b.x + math.cos(ang) * reach * 0.6,
                                                   b.y + math.sin(ang) * reach * 0.6)], color))
            return
        points = [(b.x, b.y)]
        done = set()
        cur = best
        dmg = spec.get("damage", 0)
        for _ in range(spec.get("jumps", 2) + 1):
            self.hit(cur, dmg, b, spec.get("effect"), is_super, points[-1])
            points.append((cur.x, cur.y))
            done.add(id(cur))
            nxt, nd = None, 3.5 * TILE
            for e in g.targets_of(b, visible_only=True):
                if id(e) in done:
                    continue
                d = math.hypot(e.x - cur.x, e.y - cur.y)
                if d < nd and g.map.line_clear(cur.x, cur.y, e.x, e.y):
                    nxt, nd = e, d
            if nxt is None:
                break
            cur = nxt
            dmg *= 0.8
        g.effects.append(ChainFx(points, color))

    # ---------- supers που δεν είναι επιθέσεις ----------
    def special(self, b, spec, ang, ux, uy, reach_px):
        g = self.game
        t = spec["type"]
        color = tuple(spec.get("color", WHITE))
        if t == "dash":
            dist = spec.get("range", 5) * TILE
            b.motion = {"kind": "dash", "vx": ux * DASH_SPEED, "vy": uy * DASH_SPEED,
                        "t": dist / DASH_SPEED, "spec": spec, "hit": set()}
        elif t == "jump":
            x1, y1 = self.clamp_point(b.x + ux * reach_px, b.y + uy * reach_px)
            b.motion = {"kind": "leap", "x0": b.x, "y0": b.y, "x1": x1, "y1": y1,
                        "t": 0.0, "T": 0.6, "spec": spec}
        elif t == "teleport":
            g.effects.append(RingFx(b.x, b.y, 60, color))
            dist = spec.get("range", 5) * TILE
            for k in range(40):
                f = 1 - k / 40
                x, y = self.clamp_point(b.x + ux * dist * f, b.y + uy * dist * f)
                if not g.map.circle_blocked(x, y, b.radius):
                    b.x, b.y = x, y
                    break
            b.ammo = b.max_ammo
            g.effects.append(RingFx(b.x, b.y, 70, color))
        elif t == "heal":
            radius = spec.get("aoe", 4.5) * TILE
            for a in g.brawlers:
                if a.alive and a.team == b.team and math.hypot(a.x - b.x, a.y - b.y) <= radius:
                    amount = a.max_hp * spec.get("amount", 0.4)
                    a.heal(amount)
                    g.effects.append(FloatText(a.x, a.y - 55, f"+{int(amount)}", (110, 255, 120)))
            g.effects.append(RingFx(b.x, b.y, radius, (110, 255, 140)))
        elif t == "shield":
            b.shield_t = spec.get("duration", 3.5)
            b.shield_red = spec.get("reduction", 0.6)
        elif t == "turret":
            x, y = b.x + ux * TILE, b.y + uy * TILE
            if g.map.circle_blocked(x, y, 20):
                x, y = b.x, b.y
            g.turrets.append(Turret(b, x, y, spec))
        elif t == "buff":
            b.buff_t = spec.get("duration", 5)
            b.buff = (spec.get("speed", 1.3), spec.get("dmg", 1.3), spec.get("reload", 0.55))
            g.effects.append(FloatText(b.x, b.y - 60, "ΔΥΝΑΜΗ!", (255, 120, 80), 1.0))
        elif t == "cloud":
            x, y = self.clamp_point(b.x + ux * reach_px, b.y + uy * reach_px)
            g.clouds.append(Cloud(b, x, y, spec))
        elif t == "invis":
            b.invis_t = spec.get("duration", 4.5)
            b.invis_speed = spec.get("speed", 1.25)
            b.reveal = 0.0
            g.effects.append(RingFx(b.x, b.y, 50, color))
        elif t == "pull":
            radius = spec.get("aoe", 4.5) * TILE
            for e in g.targets_of(b):
                d = math.hypot(e.x - b.x, e.y - b.y)
                if d <= radius + e.radius and hasattr(e, "kb_t"):
                    self.hit(e, spec.get("damage", 0), b, spec.get("effect"), True, (b.x, b.y))
                    if e.alive:
                        e.stun_t = max(e.stun_t, spec.get("stun", 0.6))
                        pull = max(0.0, d - (b.radius + e.radius + 10))
                        if pull > 0:
                            e.kb_vx, e.kb_vy = (b.x - e.x) / d * pull / 0.25, (b.y - e.y) / d * pull / 0.25
                            e.kb_t = 0.25
            g.effects.append(RingFx(b.x, b.y, radius, color, life=0.4))
        elif t == "stun":
            self.nova(b, spec, True, {"stun": spec.get("stun", 1.4)})

    # ================= ΖΗΜΙΑ =================
    def hit(self, target, amount, owner, effect=None, is_super=False, src=None):
        if hasattr(target, "kb_t"):
            return self.deal_damage(target, amount, owner, effect, is_super, src)
        # πυργίσκος
        target.hp -= amount * (owner.dmg_mult if owner else 1)
        return amount

    def deal_damage(self, target, amount, owner, effect=None, is_super=False, src=None,
                    show=True, charge=True):
        g = self.game
        if not target.alive:
            return 0.0
        if owner is not None:
            amount *= owner.dmg_mult
        actual = target.take_damage(amount, g.time)
        if owner is not None and owner.alive and owner is not target:
            if charge and not is_super:
                owner.add_super(actual)
            if owner.lifesteal:
                owner.heal(actual * owner.lifesteal)
        self.apply_effect(target, effect, owner, src)
        if show and g.is_visible_to(target, g.player):
            if actual > 0:
                audio.play_at("hurt" if target is g.player else "hit", target.x, target.y, g, 0.8)
            col = YELLOW if owner is g.player else WHITE
            if target is g.player:
                col = (255, 110, 110)
            g.effects.append(FloatText(target.x, target.y - 50, str(int(actual)), col))
        if target is g.player:
            controls.rumble(0.5, 0.3, 120)
        if not target.alive:
            g.on_death(target, owner)
        return actual

    def apply_effect(self, target, effect, owner, src):
        if not effect or not target.alive:
            return
        if "slow" in effect:
            f, d = effect["slow"]
            target.slow_f = min(target.slow_f, f) if target.slow_t > 0 else f
            target.slow_t = max(target.slow_t, d)
        if "stun" in effect:
            target.stun_t = max(target.stun_t, effect["stun"])
            target.burst_queue.clear()
        if "burn" in effect:
            dps, d = effect["burn"]
            target.burn_dps = max(dps, target.burn_dps if target.burn_t > 0 else 0)
            target.burn_t = max(target.burn_t, d)
            target.burn_src = owner
        if "knockback" in effect and src is not None and target.motion is None:
            dx, dy = norm(target.x - src[0], target.y - src[1])
            if dx == dy == 0:
                dx, dy = 1.0, 0.0
            dist = effect["knockback"] * TILE
            target.kb_vx, target.kb_vy = dx * dist / 0.18, dy * dist / 0.18
            target.kb_t = 0.18

    def update_status(self, dt):
        """Κάψιμο/δηλητήριο ανά 0.5 δευτ."""
        for b in self.game.brawlers:
            if not b.alive or b.burn_t <= 0:
                b.burn_acc = 0.0
                continue
            b.burn_acc += b.burn_dps * dt
            b.burn_tick -= dt
            if b.burn_tick <= 0:
                b.burn_tick = 0.5
                dmg, b.burn_acc = b.burn_acc, 0.0
                self.deal_damage(b, dmg, b.burn_src, None, is_super=True, charge=False)

    # ================= ΕΚΡΗΞΕΙΣ / ΣΠΑΣΙΜΟ =================
    def explode(self, x, y, radius, damage, owner, effect, is_super, breaks_walls, color):
        g = self.game
        audio.play_at("explode", x, y, g, 0.9)
        for e in g.targets_of(owner):
            if math.hypot(e.x - x, e.y - y) <= radius + e.radius:
                self.hit(e, damage, owner, effect, is_super, (x, y))
        if is_super:
            self.break_area(x, y, radius, breaks_walls)
        g.effects.append(RingFx(x, y, radius, color))
        for _ in range(10):
            g.effects.append(Particle(x, y, color, speed=260, life=0.45, size=7))

    def break_area(self, x, y, radius, breaks_walls):
        g = self.game
        tm = g.map
        r_t = int(radius // TILE) + 1
        cx, cy = int(x // TILE), int(y // TILE)
        for ty in range(cy - r_t, cy + r_t + 1):
            for tx in range(cx - r_t, cx + r_t + 1):
                px, py = (tx + 0.5) * TILE, (ty + 0.5) * TILE
                if math.hypot(px - x, py - y) <= radius and tm.can_break(tx, ty, breaks_walls):
                    tm.break_tile(tx, ty)
                    g.on_tile_broken(tx, ty)

    def clamp_point(self, x, y):
        m = self.game.map
        return (min(max(x, TILE * 1.2), m.px_w - TILE * 1.2),
                min(max(y, TILE * 1.2), m.px_h - TILE * 1.2))

    # ================= ΚΙΝΗΣΕΙΣ (σπρώξιμο, ορμή, άλμα) =================
    def update_motion(self, dt):
        g = self.game
        tm = g.map
        for b in g.brawlers:
            if not b.alive:
                continue
            if b.kb_t > 0:
                step = min(dt, b.kb_t)
                b.slide(b.kb_vx * step, b.kb_vy * step, tm)
                b.kb_t -= dt
            m = b.motion
            if not m:
                continue
            if m["kind"] == "dash":
                spec = m["spec"]
                nx, ny = b.x + m["vx"] * dt, b.y + m["vy"] * dt
                if spec.get("breaks_walls"):
                    for tx in range(int((nx - b.radius) // TILE), int((nx + b.radius) // TILE) + 1):
                        for ty in range(int((ny - b.radius) // TILE), int((ny + b.radius) // TILE) + 1):
                            if tm.can_break(tx, ty, True):
                                tm.break_tile(tx, ty)
                                g.on_tile_broken(tx, ty)
                if not b.slide(m["vx"] * dt, m["vy"] * dt, tm):
                    m["t"] = 0
                for e in g.targets_of(b):
                    if id(e) not in m["hit"] and math.hypot(e.x - b.x, e.y - b.y) < b.radius + e.radius + 8:
                        m["hit"].add(id(e))
                        self.hit(e, spec.get("damage", 0), b, spec.get("effect"), True, (b.x, b.y))
                m["t"] -= dt
                if m["t"] <= 0:
                    b.motion = None
            elif m["kind"] == "leap":
                m["t"] += dt
                p = min(1.0, m["t"] / m["T"])
                b.x = m["x0"] + (m["x1"] - m["x0"]) * p
                b.y = m["y0"] + (m["y1"] - m["y0"]) * p
                if p >= 1.0:
                    b.motion = None
                    if tm.circle_blocked(b.x, b.y, b.radius):
                        b.x, b.y = tm.nearest_free(b.x, b.y, b.radius)
                    spec = m["spec"]
                    self.explode(b.x, b.y, spec.get("aoe", 2) * TILE, spec.get("damage", 0), b,
                                 spec.get("effect"), True, spec.get("breaks_walls", False),
                                 tuple(spec.get("color", WHITE)))
