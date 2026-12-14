"""Μαχητές (παίκτης/bots), βλήματα, βόμβες, πυργίσκοι, σύννεφα και οπτικά εφέ."""
import math
import random

import pygame

from settings import (TILE, REGEN_DELAY, REGEN_RATE, WHITE, REVEAL_ON_HIT,
                      PLAYER_RING, ALLY_RING, ENEMY_RING)
from art import draw_figure, draw_projectile, darker, lighter, STYLE_BY_ELEMENT
from economy import POWER_BONUS
import admin
import ui

_SHADOWS = {}


def _shadow(r):
    if r not in _SHADOWS:
        s = pygame.Surface((2 * r, 14), pygame.SRCALPHA)
        pygame.draw.ellipse(s, (0, 0, 0, 90), s.get_rect())
        _SHADOWS[r] = s
    return _SHADOWS[r]


def alpha_circle(surf, color, center, radius, alpha, width=0):
    radius = int(radius)
    if radius <= 0:
        return
    s = pygame.Surface((radius * 2 + 2, radius * 2 + 2), pygame.SRCALPHA)
    pygame.draw.circle(s, (*color[:3], alpha), (radius + 1, radius + 1), radius, width)
    surf.blit(s, (int(center[0]) - radius - 1, int(center[1]) - radius - 1))


def super_reach(spec, data):
    """Πόσο μακριά "φτάνει" ένα super (σε τετράγωνα) – για auto-aim και bots."""
    t = spec["type"]
    if t in ("nova", "stun", "pull", "heal"):
        return spec.get("aoe", 3)
    if "range" in spec:
        return spec["range"]
    return data["attack"].get("range", data["range"])


class Brawler:
    def __init__(self, data, x, y, team, name, is_player=False, power=1):
        self.data = data
        self.power = power
        self.power_mult = 1.0 + POWER_BONUS * (max(1, power) - 1)   # +5% ζωή/ζημιά ανά επίπεδο
        self.name = name
        self.team = team
        self.is_player = is_player
        self.x, self.y = x, y
        self.vx = self.vy = 0.0
        self.radius = data.get("radius", 24)
        self.max_hp = int(data["hp"] * self.power_mult)
        self.hp = float(self.max_hp)
        passives = set(data.get("passives", []))
        self.passives = passives
        self.base_speed = data["speed"] * (1.1 if "swift" in passives else 1.0)
        self.color = tuple(data["color"])
        self.attack_spec = data["attack"]
        self.super_spec = data["super"]
        self.attack_range = data["attack"].get("range", data["range"]) * TILE
        self.super_range = super_reach(data["super"], data) * TILE
        self.max_ammo = 4 if "extra_ammo" in passives else 3
        self.ammo = float(self.max_ammo)
        self.reload_time = data["reload"]
        self.armor = 0.12 if "armor" in passives else 0.0
        self.lifesteal = 0.2 if "lifesteal" in passives else 0.0
        self.regen_delay = 1.8 if "regen" in passives else REGEN_DELAY
        self.regen_rate = 0.2 if "regen" in passives else REGEN_RATE
        self.super_mult = 1.3 if "super_charge" in passives else 1.0
        self.super_charge = 0.0
        self.super_cost = max(1, data["attack"]["damage"] * data["super_hits"] * self.power_mult)
        self.facing = (1.0, 0.0)
        self.attack_cd = 0.0
        self.last_hurt = -99.0
        self.last_attack = -99.0
        self.flash = 0.0
        self.reveal = 0.0          # >0: φαίνεται ακόμα κι αν είναι σε θάμνο
        self.alive = True
        self.brain = None
        self.control = "local" if is_player else "bot"   # "local" | "remote" | "bot"
        self.player_id = -1                               # LAN: 0 host, 1 guest
        self.spawn = (x, y)
        self.respawn_t = 0.0
        self.gems = 0
        self.attack_held = False         # κρατάει πατημένη την επίθεση/super (για την μπάλα)
        self.super_held = False
        self.place = None
        self.anim = random.uniform(0, 10)
        # καταστάσεις (εφέ)
        self.slow_t = 0.0
        self.slow_f = 1.0
        self.stun_t = 0.0
        self.burn_t = 0.0
        self.burn_dps = 0.0
        self.burn_src = None
        self.burn_acc = 0.0
        self.burn_tick = 0.5
        self.shield_t = 0.0
        self.shield_red = 0.0
        self.buff_t = 0.0
        self.buff = (1.0, 1.0, 1.0)      # ταχύτητα, ζημιά, επαναφόρτιση
        self.invis_t = 0.0
        self.invis_speed = 1.0
        self.kb_vx = self.kb_vy = 0.0
        self.kb_t = 0.0
        self.motion = None               # ορμή (dash) ή άλμα (leap)
        self.burst_queue = []

    def revive(self, x, y, keep_super=True):
        """Ξαναζωντανεύει (respawn / νέος γύρος) με γεμάτη ζωή και χωρίς εφέ."""
        keep = (self.brain, self.control, self.player_id, self.spawn,
                self.super_charge if keep_super else 0.0)
        self.__init__(self.data, x, y, self.team, self.name, self.is_player, self.power)
        self.brain, self.control, self.player_id, self.spawn, self.super_charge = keep

    # ---------- ιδιότητες ----------
    @property
    def speed(self):
        s = self.base_speed
        if self.is_player and admin.live:      # Admin cheat: ταχύτητα
            s *= admin.player_speed()
        if self.slow_t > 0:
            s *= self.slow_f
        if self.buff_t > 0:
            s *= self.buff[0]
        if self.invis_t > 0:
            s *= self.invis_speed
        return s

    @property
    def dmg_mult(self):
        m = (self.buff[1] if self.buff_t > 0 else 1.0) * self.power_mult
        if self.is_player and admin.live:      # Admin cheat: ζημιά
            m *= admin.player_dmg()
        return m

    @property
    def can_act(self):
        return self.alive and self.stun_t <= 0 and self.motion is None

    @property
    def super_ready(self):
        return self.super_charge >= 1.0

    @property
    def leap_height(self):
        m = self.motion
        if m and m["kind"] == "leap":
            return math.sin(math.pi * min(1.0, m["t"] / m["T"])) * 70
        return 0.0

    def can_attack(self):
        return self.can_act and self.ammo >= 1.0 and self.attack_cd <= 0

    # ---------- κίνηση ----------
    def move(self, mx, my, dt, tilemap):
        d = math.hypot(mx, my)
        if d < 0.01 or not self.can_act or self.kb_t > 0:
            self.vx = self.vy = 0.0
            return
        self.facing = (mx / d, my / d)
        if d > 1:
            mx, my = mx / d, my / d
        sp = self.speed
        ox, oy = self.x, self.y
        self.slide(mx * sp * dt, my * sp * dt, tilemap)
        self.vx = (self.x - ox) / dt if dt else 0
        self.vy = (self.y - oy) / dt if dt else 0

    def slide(self, dx, dy, tilemap):
        """Κίνηση με σύγκρουση: γλιστράει πάνω στους τοίχους. Επιστρέφει False αν χτύπησε."""
        ok = True
        ox = self.x
        self.x += dx
        if tilemap.circle_blocked(self.x, self.y, self.radius):
            self.x = ox
            ok = False
        oy = self.y
        self.y += dy
        if tilemap.circle_blocked(self.x, self.y, self.radius):
            self.y = oy
            ok = False
        return ok

    # ---------- ζημιά / ενημέρωση ----------
    def take_damage(self, amount, now):
        if not self.alive:
            return 0.0
        if self.is_player and admin.god():     # Admin cheat: αθάνατος
            return 0.0
        amount *= (1.0 - self.armor)
        if self.shield_t > 0:
            amount *= (1.0 - self.shield_red)
        self.hp -= amount
        self.last_hurt = now
        self.flash = 0.12
        if REVEAL_ON_HIT:
            self.reveal = max(self.reveal, REVEAL_ON_HIT)
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
        return amount

    def heal(self, amount):
        if self.alive:
            self.hp = min(self.max_hp, self.hp + amount)

    def add_super(self, dmg):
        self.super_charge = min(1.0, self.super_charge + dmg / self.super_cost * self.super_mult)

    def update(self, dt, now):
        if not self.alive:
            return
        self.anim += dt
        self.attack_cd = max(0.0, self.attack_cd - dt)
        self.flash = max(0.0, self.flash - dt)
        self.reveal = max(0.0, self.reveal - dt)
        for name in ("slow_t", "stun_t", "shield_t", "buff_t", "invis_t", "burn_t"):
            v = getattr(self, name)
            if v > 0:
                setattr(self, name, max(0.0, v - dt))
        if self.ammo < self.max_ammo:
            rt = self.reload_time * (self.buff[2] if self.buff_t > 0 else 1.0)
            self.ammo = min(self.max_ammo, self.ammo + dt / rt)
        if now - self.last_hurt > self.regen_delay and now - self.last_attack > self.regen_delay:
            self.hp = min(self.max_hp, self.hp + self.max_hp * self.regen_rate * dt)

    # ---------- σχεδίαση ----------
    def draw_body(self, surf, cam_x, cam_y, viewer_team, see_through=False):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        r = self.radius
        h = self.leap_height
        surf.blit(_shadow(r), (sx - r, sy + r - 8))
        if self.is_player:
            ring = PLAYER_RING
        elif self.team == viewer_team:
            ring = ALLY_RING
        else:
            ring = ENEMY_RING
        pygame.draw.ellipse(surf, ring, (sx - r - 4, sy + r - 12, 2 * r + 8, 18), 3)
        by = sy - int(h)
        if see_through:      # αόρατος: ο ίδιος/η ομάδα του τον βλέπει διάφανο
            size = r * 4
            tmp = pygame.Surface((size, size), pygame.SRCALPHA)
            draw_figure(tmp, size // 2, size // 2, r, self.data, self.facing, self.flash > 0, self.anim)
            tmp.set_alpha(110)
            surf.blit(tmp, (sx - size // 2, by - size // 2))
        else:
            draw_figure(surf, sx, by, r, self.data, self.facing, self.flash > 0, self.anim)
        # εφέ πάνω στον χαρακτήρα
        if self.shield_t > 0:
            alpha_circle(surf, (120, 220, 255), (sx, by), r + 10, 70)
            pygame.draw.circle(surf, (150, 230, 255), (sx, by), r + 10, 2)
        if self.buff_t > 0:
            pygame.draw.circle(surf, (255, 90, 60), (sx, by), r + 5, 2)
        if self.slow_t > 0:
            pygame.draw.circle(surf, (120, 190, 255), (sx, by), r + 3, 3)
        if self.burn_t > 0 and int(self.anim * 10) % 2 == 0:
            pygame.draw.circle(surf, (255, 140, 40), (sx + random.randint(-r, r), by - r // 2), 4)
        if self.stun_t > 0:
            for i in range(3):
                a = self.anim * 6 + i * 2.1
                pygame.draw.circle(surf, (255, 230, 80),
                                   (int(sx + math.cos(a) * r * 0.8), int(by - r - 8 + math.sin(a) * 4)), 4)

    def draw_overlay(self, surf, cam_x, cam_y, viewer_team):
        """Μπάρα ζωής, όνομα, σφαίρες – σχεδιάζονται πάνω από τους θάμνους."""
        sx, sy = int(self.x - cam_x), int(self.y - cam_y - self.leap_height)
        r = self.radius
        bw, bh = 72, 12
        bx, by = sx - bw // 2, sy - r - 26
        pygame.draw.rect(surf, (30, 30, 30), (bx - 2, by - 2, bw + 4, bh + 4), border_radius=4)
        frac = self.hp / self.max_hp
        col = (90, 230, 90) if (self.is_player or self.team == viewer_team) else (235, 60, 60)
        pygame.draw.rect(surf, col, (bx, by, int(bw * frac), bh), border_radius=3)
        if self.shield_t > 0:
            pygame.draw.rect(surf, (150, 230, 255), (bx - 2, by - 2, bw + 4, bh + 4), 2, border_radius=4)
        ui.text(surf, str(int(self.hp)), (sx, by + bh // 2), 13, WHITE, center=True, shadow=True)
        ui.text(surf, self.name, (sx, by - 12), 15, WHITE, center=True, shadow=True)
        if self.is_player:
            n = self.max_ammo
            seg_w = 22 if n <= 3 else 17
            ax = sx - (seg_w * n + 4 * (n - 1)) // 2
            ay = int(self.y - cam_y) + r + 10
            for i in range(n):
                fill = max(0.0, min(1.0, self.ammo - i))
                rx = ax + i * (seg_w + 4)
                pygame.draw.rect(surf, (40, 40, 40), (rx, ay, seg_w, 7), border_radius=2)
                pygame.draw.rect(surf, (255, 150, 40) if fill >= 1 else (170, 110, 60),
                                 (rx, ay, int(seg_w * fill), 7), border_radius=2)


class Projectile:
    """Βλήμα που ταξιδεύει: shot, burst, flame, homing, bounce, boomerang, wave, split."""

    def __init__(self, owner, x, y, angle, spec, is_super, team=None, damage=None, child=False):
        self.owner = owner
        self.team = owner.team if team is None else team
        self.kind = spec.get("type", "shot")
        self.speed = spec.get("proj_speed", 900)
        self.vx, self.vy = math.cos(angle) * self.speed, math.sin(angle) * self.speed
        self.x, self.y = x, y
        self.damage = spec.get("damage", 300) if damage is None else damage
        self.radius = self.r0 = spec.get("radius", 8)
        self.grow = spec.get("grow")
        self.pierce = spec.get("pierce", False) or self.kind in ("boomerang", "wave")
        self.breaks_walls = bool(is_super and spec.get("breaks_walls"))
        self.effect = spec.get("effect")
        self.color = tuple(spec.get("color", (255, 200, 80)))
        elem = owner.data.get("element")
        self.style = "flame" if self.kind == "flame" else STYLE_BY_ELEMENT.get(elem, "bullet")
        self.max_dist = spec.get("range", owner.data["range"]) * TILE
        self.traveled = 0.0
        self.is_super = is_super
        self.hit = set()
        self.alive = True
        self.bounces = spec.get("bounces", 0)
        self.turn = spec.get("turn", 0.0)
        self.returning = False
        self.splits = 0 if child else spec.get("splits", 0)
        self.split_damage = spec.get("split_damage", 0)
        self.t = 0.0
        self.no_charge = False      # π.χ. βλήματα πυργίσκου δεν γεμίζουν super

    def update(self, dt, game):
        """Κινεί το βλήμα. Επιστρέφει λίστα με tiles που έσπασαν."""
        self.t += dt
        broken = []
        tm = game.map
        if self.kind == "homing" and self.t > 0.12:
            tgt = game.nearest_enemy(self.x, self.y, self.owner, 5 * TILE)
            if tgt:
                want = math.atan2(tgt.y - self.y, tgt.x - self.x)
                cur = math.atan2(self.vy, self.vx)
                diff = (want - cur + math.pi) % math.tau - math.pi
                cur += max(-self.turn * dt, min(self.turn * dt, diff))
                self.vx, self.vy = math.cos(cur) * self.speed, math.sin(cur) * self.speed
        if self.returning:
            dx, dy = self.owner.x - self.x, self.owner.y - self.y
            d = math.hypot(dx, dy)
            if d < self.owner.radius + 8 or not self.owner.alive or self.traveled > self.max_dist * 3:
                self.alive = False
                return broken
            self.vx, self.vy = dx / d * self.speed, dy / d * self.speed
        nx, ny = self.x + self.vx * dt, self.y + self.vy * dt
        self.traveled += self.speed * dt
        if self.grow:
            self.radius = self.r0 + (self.grow - self.r0) * min(1.0, self.traveled / self.max_dist)
        tx, ty = int(nx // TILE), int(ny // TILE)
        if tm.blocks_shot(tx, ty) and not self.returning:
            if self.is_super and tm.can_break(tx, ty, self.breaks_walls):
                tm.break_tile(tx, ty)
                broken.append((tx, ty))
                if not self.pierce:
                    self.alive = False
                    return broken
            elif self.bounces > 0:
                by_y = tm.point_blocks_shot(self.x, ny)
                by_x = tm.point_blocks_shot(nx, self.y)
                if by_y:
                    self.vy = -self.vy
                if by_x:
                    self.vx = -self.vx
                if not by_x and not by_y:
                    self.vx, self.vy = -self.vx, -self.vy
                self.bounces -= 1
                self.hit.clear()
                return broken
            elif self.kind == "boomerang":
                self.returning = True
                self.hit.clear()
                return broken
            else:
                self.alive = False
                return broken
        self.x, self.y = nx, ny
        if self.traveled >= self.max_dist and not self.returning:
            if self.kind == "boomerang":
                self.returning = True
                self.hit.clear()
            else:
                self.alive = False
        return broken

    def draw(self, surf, cam_x, cam_y):
        sx, sy = self.x - cam_x, self.y - cam_y
        r = int(self.radius)
        if self.kind == "wave":
            ang = math.atan2(self.vy, self.vx)
            rect = pygame.Rect(sx - r * 1.6, sy - r * 1.6, r * 3.2, r * 3.2)
            for w, c in ((8, darker(self.color, 0.8)), (4, lighter(self.color, 0.4))):
                pygame.draw.arc(surf, c, rect, -ang - 1.1, -ang + 1.1, w)
            return
        if self.kind == "boomerang":
            a = self.t * 18
            for k in range(2):
                aa = a + k * math.pi
                pygame.draw.line(surf, self.color, (sx, sy),
                                 (sx + math.cos(aa) * r * 1.5, sy + math.sin(aa) * r * 1.5), 6)
            pygame.draw.circle(surf, WHITE, (int(sx), int(sy)), 4)
            return
        draw_projectile(surf, sx, sy, self.vx, self.vy, r, self.color, self.style, self.t)


class Lob:
    """Βόμβα που πετάει πάνω από τοίχους και σκάει εκεί που προσγειώνεται."""

    def __init__(self, owner, x1, y1, spec, is_super):
        self.owner = owner
        self.team = owner.team
        self.x0, self.y0 = owner.x, owner.y
        self.x1, self.y1 = x1, y1
        self.x, self.y = self.x0, self.y0
        self.flight = spec.get("flight", 0.7)
        self.t = 0.0
        self.spec = spec
        self.is_super = is_super
        self.color = tuple(spec.get("color", (200, 160, 90)))
        self.aoe = spec.get("aoe", 1.3) * TILE
        self.alive = True

    def update(self, dt, game):
        self.t += dt
        p = min(1.0, self.t / self.flight)
        self.x = self.x0 + (self.x1 - self.x0) * p
        self.y = self.y0 + (self.y1 - self.y0) * p
        if p >= 1.0:
            self.alive = False
            game.combat.explode(self.x1, self.y1, self.aoe, self.spec.get("damage", 0), self.owner,
                                self.spec.get("effect"), self.is_super,
                                self.spec.get("breaks_walls", False), self.color)
        return []

    def draw(self, surf, cam_x, cam_y):
        p = min(1.0, self.t / self.flight)
        tx, ty = self.x1 - cam_x, self.y1 - cam_y
        pygame.draw.circle(surf, self.color, (int(tx), int(ty)), int(self.aoe), 2)
        gx, gy = self.x - cam_x, self.y - cam_y
        surf.blit(_shadow(12), (gx - 12, gy - 4))
        h = math.sin(math.pi * p) * (80 + self.aoe * 0.3)
        r = 13 if self.is_super else 10
        pygame.draw.circle(surf, darker(self.color, 0.6), (int(gx), int(gy - h)), r + 2)
        pygame.draw.circle(surf, self.color, (int(gx), int(gy - h)), r)
        pygame.draw.circle(surf, WHITE, (int(gx - 3), int(gy - h - 3)), 3)


class Turret:
    """Πυργίσκος που πυροβολεί μόνος του τους κοντινούς εχθρούς."""

    def __init__(self, owner, x, y, spec):
        self.owner = owner
        self.team = owner.team
        self.x, self.y = x, y
        self.max_hp = self.hp = spec.get("hp", 2400)
        self.life = spec.get("duration", 10)
        self.rate = spec.get("rate", 0.55)
        self.range = spec.get("range", 7) * TILE
        self.cd = 0.3
        self.radius = 22
        self.angle = 0.0
        self.alive = True
        self.color = owner.color
        self.shot_spec = {"type": "shot", "damage": spec.get("damage", 300), "proj_speed": 1000,
                          "radius": 7, "range": spec.get("range", 7),
                          "color": tuple(spec.get("color", (255, 220, 120)))}

    def update(self, dt, game):
        self.life -= dt
        if self.life <= 0 or self.hp <= 0:
            self.alive = False
            for _ in range(12):
                game.effects.append(Particle(self.x, self.y, self.color, speed=250, life=0.5, size=7))
            return
        self.cd -= dt
        tgt = game.nearest_enemy(self.x, self.y, self.owner, self.range, need_los=True)
        if tgt:
            self.angle = math.atan2(tgt.y - self.y, tgt.x - self.x)
            if self.cd <= 0:
                self.cd = self.rate
                pr = Projectile(self.owner, self.x + math.cos(self.angle) * 24,
                                self.y + math.sin(self.angle) * 24, self.angle, self.shot_spec,
                                is_super=True, team=self.team)
                pr.no_charge = True
                game.projectiles.append(pr)

    def draw(self, surf, cam_x, cam_y, viewer_team):
        sx, sy = int(self.x - cam_x), int(self.y - cam_y)
        ring = ALLY_RING if self.team == viewer_team else ENEMY_RING
        pygame.draw.ellipse(surf, ring, (sx - 26, sy + 10, 52, 16), 3)
        pygame.draw.rect(surf, (70, 72, 84), (sx - 18, sy - 8, 36, 26), border_radius=6)
        pygame.draw.circle(surf, self.color, (sx, sy - 6), 14)
        ex, ey = sx + math.cos(self.angle) * 24, sy - 6 + math.sin(self.angle) * 24
        pygame.draw.line(surf, (40, 40, 50), (sx, sy - 6), (ex, ey), 7)
        pygame.draw.circle(surf, WHITE, (sx, sy - 6), 4)
        w = 44
        pygame.draw.rect(surf, (30, 30, 30), (sx - w // 2, sy - 34, w, 6))
        col = (90, 230, 90) if self.team == viewer_team else (235, 60, 60)
        pygame.draw.rect(surf, col, (sx - w // 2, sy - 34, int(w * self.hp / self.max_hp), 6))


class Cloud:
    """Σύννεφο (δηλητήριο, πάγος κ.λπ.) που κάνει ζημιά σε όποιον εχθρό είναι μέσα."""

    def __init__(self, owner, x, y, spec):
        self.owner = owner
        self.team = owner.team
        self.x, self.y = x, y
        self.radius = spec.get("aoe", 2.4) * TILE
        self.life = self.max_life = spec.get("duration", 4.5)
        self.dps = spec.get("damage", 400)
        self.effect = spec.get("effect")
        self.color = tuple(spec.get("color", (120, 220, 90)))
        self.tick = 0.0
        self.t = 0.0
        self.alive = True

    def update(self, dt, game):
        self.t += dt
        self.life -= dt
        if self.life <= 0:
            self.alive = False
            return
        self.tick -= dt
        if self.tick <= 0:
            self.tick = 0.5
            for e in game.enemies_of(self.owner):
                if math.hypot(e.x - self.x, e.y - self.y) < self.radius + e.radius * 0.5:
                    game.combat.deal_damage(e, self.dps * 0.5, self.owner, self.effect,
                                            is_super=True, src=(self.x, self.y))

    def draw(self, surf, cam_x, cam_y):
        sx, sy = self.x - cam_x, self.y - cam_y
        fade = min(1.0, self.life / 0.6)
        alpha_circle(surf, self.color, (sx, sy), self.radius, int(70 * fade))
        for i in range(8):
            a = self.t * 0.8 + i * math.tau / 8
            rr = self.radius * (0.35 + 0.3 * math.sin(self.t * 2 + i))
            alpha_circle(surf, lighter(self.color, 0.3), (sx + math.cos(a) * rr, sy + math.sin(a) * rr),
                         self.radius * 0.28, int(60 * fade))


# ---------- οπτικά εφέ ----------
class RingFx:
    def __init__(self, x, y, radius, color, life=0.35, width=6):
        self.x, self.y, self.radius, self.color = x, y, radius, color
        self.life = self.max_life = life
        self.width = width
        self.alive = True

    def update(self, dt):
        self.life -= dt
        self.alive = self.life > 0

    def draw(self, surf, cam_x, cam_y):
        p = 1 - self.life / self.max_life
        r = self.radius * (0.3 + 0.7 * p)
        alpha_circle(surf, self.color, (self.x - cam_x, self.y - cam_y), r, int(120 * (1 - p)))
        alpha_circle(surf, self.color, (self.x - cam_x, self.y - cam_y), r, int(230 * (1 - p)), self.width)


class BeamFx:
    def __init__(self, x0, y0, x1, y1, width, color, life=0.18):
        self.p0, self.p1 = (x0, y0), (x1, y1)
        self.width, self.color = width, color
        self.life = self.max_life = life
        self.alive = True

    def update(self, dt):
        self.life -= dt
        self.alive = self.life > 0

    def draw(self, surf, cam_x, cam_y):
        k = self.life / self.max_life
        a = (self.p0[0] - cam_x, self.p0[1] - cam_y)
        b = (self.p1[0] - cam_x, self.p1[1] - cam_y)
        w = max(2, int(self.width * k))
        pygame.draw.line(surf, darker(self.color, 0.8), a, b, w + 6)
        pygame.draw.line(surf, self.color, a, b, w)
        pygame.draw.line(surf, WHITE, a, b, max(1, w // 3))


class SlashFx:
    def __init__(self, x, y, ang, half, reach, color, life=0.16):
        self.x, self.y, self.ang, self.half, self.reach, self.color = x, y, ang, half, reach, color
        self.life = self.max_life = life
        self.alive = True

    def update(self, dt):
        self.life -= dt
        self.alive = self.life > 0

    def draw(self, surf, cam_x, cam_y):
        p = 1 - self.life / self.max_life
        sx, sy = self.x - cam_x, self.y - cam_y
        pts = [(sx, sy)]
        a0 = self.ang - self.half
        sweep = 2 * self.half * min(1.0, p * 1.6)
        for i in range(10):
            a = a0 + sweep * i / 9
            pts.append((sx + math.cos(a) * self.reach, sy + math.sin(a) * self.reach))
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        x0, y0 = int(min(xs)) - 2, int(min(ys)) - 2
        s = pygame.Surface((int(max(xs)) - x0 + 4, int(max(ys)) - y0 + 4), pygame.SRCALPHA)
        pygame.draw.polygon(s, (*self.color[:3], int(150 * (1 - p))), [(x - x0, y - y0) for x, y in pts])
        surf.blit(s, (x0, y0))


class ChainFx:
    def __init__(self, points, color, life=0.25):
        self.points, self.color = points, color
        self.life = self.max_life = life
        self.alive = True
        self.zig = []
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            seg = [(ax, ay)]
            for i in range(1, 6):
                t = i / 6
                seg.append((ax + (bx - ax) * t + random.uniform(-10, 10),
                            ay + (by - ay) * t + random.uniform(-10, 10)))
            seg.append((bx, by))
            self.zig.append(seg)

    def update(self, dt):
        self.life -= dt
        self.alive = self.life > 0

    def draw(self, surf, cam_x, cam_y):
        for seg in self.zig:
            pts = [(x - cam_x, y - cam_y) for x, y in seg]
            pygame.draw.lines(surf, self.color, False, pts, 5)
            pygame.draw.lines(surf, WHITE, False, pts, 2)


class FloatText:
    def __init__(self, x, y, text, color, life=0.8, size=20):
        self.x, self.y = x, y
        self.text, self.color = text, color
        self.life = self.max_life = life
        self.size = size
        self.alive = True

    def update(self, dt):
        self.y -= 50 * dt
        self.life -= dt
        self.alive = self.life > 0

    def draw(self, surf, cam_x, cam_y):
        ui.text(surf, self.text, (self.x - cam_x, self.y - cam_y), self.size, self.color,
                center=True, shadow=True, bold=True)


class Particle:
    def __init__(self, x, y, color, speed=180, life=0.4, size=5):
        a = random.uniform(0, math.tau)
        s = random.uniform(0.3, 1.0) * speed
        self.x, self.y = x, y
        self.vx, self.vy = math.cos(a) * s, math.sin(a) * s
        self.color, self.size = color, size
        self.life = self.max_life = life
        self.alive = True

    def update(self, dt):
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vx *= 0.9
        self.vy *= 0.9
        self.life -= dt
        self.alive = self.life > 0

    def draw(self, surf, cam_x, cam_y):
        s = max(1, int(self.size * self.life / self.max_life))
        pygame.draw.circle(surf, self.color, (int(self.x - cam_x), int(self.y - cam_y)), s)
