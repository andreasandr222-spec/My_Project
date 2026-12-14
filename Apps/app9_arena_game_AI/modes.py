"""Game modes: Last Stand (8 όλοι-εναντίον-όλων), Duel (1v1), Crystal Rush (διαμάντια), Arena Ball (μπάλα).

Κάθε mode είναι μια κλάση με "αγκίστρια" (hooks) που καλεί η GameScene. Τα modes δεν ξέρουν
αν ένας μαχητής είναι ο παίκτης, bot ή ο παίκτης του άλλου υπολογιστή (LAN).
"""
import math
import random

import pygame

from settings import TILE, SCREEN_W, SCREEN_H, WHITE, YELLOW, BLUE_TEAM, RED_TEAM
import controls
from entities import Particle, FloatText, alpha_circle
import audio
import ui

TEAM_COLORS = (BLUE_TEAM, RED_TEAM)
TEAM_NAMES = ("Μπλε", "Κόκκινοι")


def _norm(x, y):
    d = math.hypot(x, y)
    return (x / d, y / d) if d > 1e-6 else (0.0, 0.0)


def _move_bouncing(obj, dt, tilemap, radius, over_water=False):
    """Κίνηση αντικειμένου (μπάλα/διαμάντι) που αναπηδά σε τοίχους (και νερό, εκτός αν over_water)."""
    nx = obj.x + obj.vx * dt
    if tilemap.circle_blocked(nx, obj.y, radius, over_water):
        obj.vx = -obj.vx * 0.6
    else:
        obj.x = nx
    ny = obj.y + obj.vy * dt
    if tilemap.circle_blocked(obj.x, ny, radius, over_water):
        obj.vy = -obj.vy * 0.6
    else:
        obj.y = ny


def _diamond(surf, x, y, r, color, outline=(255, 255, 255)):
    pts = [(x, y - r), (x + r * 0.75, y), (x, y + r), (x - r * 0.75, y)]
    pygame.draw.polygon(surf, color, pts)
    pygame.draw.polygon(surf, outline, pts, 2)


class Mode:
    respawn_time = None          # None = όποιος πεθαίνει μένει εκτός

    def __init__(self, game):
        self.game = game

    def setup(self):
        pass

    def update(self, dt):
        pass

    def on_death(self, victim, killer):
        pass

    def intercept_fire(self, b, direction, is_super):
        return False

    def check_end(self):
        """None όσο συνεχίζεται, αλλιώς {"winner": ομάδα ή None για ισοπαλία}."""
        return None

    def result_for(self, player, end):
        w = end.get("winner")
        if w is None:
            return None, "ΙΣΟΠΑΛΙΑ", ""
        return (w == player.team), ("ΝΙΚΗ!" if w == player.team else "ΗΤΤΑ"), ""

    def bot_objective(self, bot):
        """{"point": (x, y), "urgent": bool, "kick": (dx, dy) ή None} ή None."""
        return None

    def draw_world(self, screen, cx, cy, layer):
        pass

    def draw_overlay(self, screen, b, cx, cy):
        pass

    def draw_hud(self, screen):
        pass


# =====================================================================
class LastStand(Mode):
    """Όλοι εναντίον όλων. Μετά από λίγο, τοξικό σύννεφο κλείνει από τις άκρες."""
    GAS_START = 35.0
    GAS_END = 150.0
    GAS_DPS = 900

    def setup(self):
        m = self.game.map
        self.inset = 0.0
        self.max_inset = max(0.0, min(m.px_w, m.px_h) / 2 - 3.5 * TILE)
        self.tick = 0.5

    def safe_rect(self):
        m = self.game.map
        i = int(self.inset)
        return pygame.Rect(i, i, m.px_w - 2 * i, m.px_h - 2 * i)

    def update(self, dt):
        g = self.game
        if g.time > self.GAS_START:
            p = min(1.0, (g.time - self.GAS_START) / (self.GAS_END - self.GAS_START))
            self.inset = p * self.max_inset
        self.tick -= dt
        if self.tick <= 0 and self.inset > 0:
            self.tick = 0.5
            r = self.safe_rect()
            for b in g.brawlers:
                if b.alive and not r.collidepoint(b.x, b.y):
                    g.combat.deal_damage(b, self.GAS_DPS * 0.5, None, is_super=True, charge=False)

    def check_end(self):
        alive = [b for b in self.game.brawlers if b.alive]
        humans = [b for b in alive if b.control != "bot"]
        if len(alive) <= 1 or not humans:
            return {"winner": alive[0].team if len(alive) == 1 else None}
        return None

    def result_for(self, player, end):
        place = 1 if player.alive else (player.place or len(self.game.brawlers))
        if place == 1:
            return True, "ΝΙΚΗ!", "Είσαι ο τελευταίος που έμεινε όρθιος!"
        return False, f"Θέση #{place}", f"από {len(self.game.brawlers)} παίκτες"

    def bot_objective(self, bot):
        if self.inset <= 0 and self.game.time < self.GAS_START - 5:
            return None
        r = self.safe_rect().inflate(-5 * TILE, -5 * TILE)
        m = self.game.map
        if r.width <= 0 or not r.collidepoint(bot.x, bot.y):
            return {"point": (m.px_w / 2, m.px_h / 2), "urgent": True}
        return None

    def draw_world(self, screen, cx, cy, layer):
        if layer != "high" or self.inset <= 0:
            return
        m = self.game.map
        r = self.safe_rect().move(-cx, -cy)
        full = pygame.Rect(-cx, -cy, m.px_w, m.px_h)
        sw, sh = screen.get_size()
        parts = [pygame.Rect(full.left, full.top, full.width, r.top - full.top),
                 pygame.Rect(full.left, r.bottom, full.width, full.bottom - r.bottom),
                 pygame.Rect(full.left, r.top, r.left - full.left, r.height),
                 pygame.Rect(r.right, r.top, full.right - r.right, r.height)]
        for p in parts:
            p = p.clip(pygame.Rect(0, 0, sw, sh))
            if p.width > 0 and p.height > 0:
                s = pygame.Surface(p.size, pygame.SRCALPHA)
                pulse = int(20 * math.sin(self.game.time * 2.5))
                s.fill((120, 40, 170, 120 + pulse))        # μωβ τοξικό σύννεφο (ξεχωρίζει σε κάθε θέμα)
                screen.blit(s, p.topleft)
        pygame.draw.rect(screen, (200, 120, 255), r, 4)

    def draw_hud(self, screen):
        g = self.game
        alive = sum(1 for b in g.brawlers if b.alive)
        ui.text(screen, f"Μαχητές που μένουν: {alive}", (SCREEN_W / 2, 24), 26, WHITE,
                center=True, shadow=True, bold=True)
        if g.time < self.GAS_START:
            ui.text(screen, f"Το τοξικό σύννεφο έρχεται σε {int(self.GAS_START - g.time)}s",
                    (SCREEN_W / 2, 54), 17, (215, 170, 255), center=True, shadow=True)
        else:
            ui.text(screen, "Το τοξικό σύννεφο κλείνει!", (SCREEN_W / 2, 54), 17, (215, 170, 255),
                    center=True, shadow=True, bold=True)


# =====================================================================
class Duel(Mode):
    """1 εναντίον 1. Κερδίζει όποιος πάρει πρώτος 2 γύρους."""
    ROUNDS_TO_WIN = 2

    def setup(self):
        self.wins = [0, 0]
        self.round = 1
        self.game.show_banner("ΓΥΡΟΣ 1", YELLOW, 1.5)

    def on_death(self, victim, killer):
        g = self.game
        teams = {b.team for b in g.brawlers if b.alive}
        if len(teams) > 1 or g.frozen:
            return
        if not teams:                       # πέθαναν και οι δύο μαζί
            g.freeze(2.5, f"Ισοπαλία στον γύρο {self.round}", WHITE, self.next_round)
            return
        w = teams.pop()
        self.wins[w] += 1
        if self.wins[w] >= self.ROUNDS_TO_WIN:
            return
        winner = next(b for b in g.brawlers if b.team == w)
        g.freeze(2.5, f"Τον γύρο {self.round} τον πήρε: {winner.name}", TEAM_COLORS[w], self.next_round)

    def next_round(self):
        self.round += 1
        self.game.reset_round(new_map=True, reset_super=True)
        self.game.show_banner(f"ΓΥΡΟΣ {self.round}", YELLOW, 1.5)

    def check_end(self):
        for t in (0, 1):
            if self.wins[t] >= self.ROUNDS_TO_WIN:
                return {"winner": t}
        return None

    def result_for(self, player, end):
        w = end["winner"]
        score = f"{self.wins[player.team]} - {self.wins[1 - player.team]}"
        return (w == player.team), ("ΝΙΚΗ!" if w == player.team else "ΗΤΤΑ"), f"Γύροι {score}"

    def draw_hud(self, screen):
        g = self.game
        names = ["", ""]
        for b in g.brawlers:
            names[b.team] = b.name
        cx = SCREEN_W / 2
        pygame.draw.rect(screen, (20, 20, 34), (cx - 250, 8, 500, 50), border_radius=12)
        ui.text(screen, f"ΓΥΡΟΣ {self.round}", (cx, 33), 22, YELLOW, center=True, bold=True)
        ui.text(screen, names[0], (cx - 236, 19), 20, BLUE_TEAM, bold=True)
        ui.text(screen, names[1], (cx + 236, 19), 20, RED_TEAM, right=True, bold=True)
        for t, sx, step in ((0, cx - 70, -28), (1, cx + 70, 28)):
            for i in range(self.ROUNDS_TO_WIN):
                col = TEAM_COLORS[t] if i < self.wins[t] else (60, 60, 70)
                pos = (int(sx + i * step), 33)
                pygame.draw.circle(screen, col, pos, 10)
                pygame.draw.circle(screen, WHITE, pos, 10, 2)


# =====================================================================
class Gem:
    def __init__(self, x, y, vx=0.0, vy=0.0):
        self.x, self.y, self.vx, self.vy = x, y, vx, vy
        self.t = 0.0
        self.alive = True


class CrystalRush(Mode):
    """3v3: μάζεψε διαμάντια· η ομάδα που κρατάει 10 (και περισσότερα από την άλλη) για 15s κερδίζει."""
    respawn_time = 3.0
    WIN_GEMS = 10
    COUNTDOWN = 15.0
    SPAWN_EVERY = 7.0

    def setup(self):
        g = self.game
        self.gems = []
        self.spawn_t = 4.0
        self.leader = None
        self.countdown = None
        self.mine = g.map.gem_mine or (g.map.px_w / 2, g.map.px_h / 2)
        self.rng = random.Random(g.config.seed)
        for b in g.brawlers:
            b.gems = 0

    def team_gems(self):
        out = [0, 0]
        for b in self.game.brawlers:
            if b.alive and b.team in (0, 1):
                out[b.team] += b.gems
        return out

    def scatter(self, x, y, n, speed=(140, 260)):
        for _ in range(n):
            a = self.rng.uniform(0, math.tau)
            s = self.rng.uniform(*speed)
            self.gems.append(Gem(x, y, math.cos(a) * s, math.sin(a) * s))

    def update(self, dt):
        g = self.game
        self.spawn_t -= dt
        if self.spawn_t <= 0:
            self.spawn_t = self.SPAWN_EVERY
            self.scatter(*self.mine, 1, (100, 200))
        for gem in self.gems:
            gem.t += dt
            k = math.exp(-3.5 * dt)
            gem.vx *= k
            gem.vy *= k
            _move_bouncing(gem, dt, g.map, 10)
            if gem.t < 0.35:
                continue
            for b in g.brawlers:
                if b.alive and b.leap_height < 30 and math.hypot(b.x - gem.x, b.y - gem.y) < b.radius + 14:
                    b.gems += 1
                    gem.alive = False
                    audio.play_at("gem", b.x, b.y, g, 0.8)
                    if g.is_visible_to(b, g.player):
                        g.effects.append(FloatText(b.x, b.y - 70, "+1", (200, 130, 255), 0.6, 18))
                    break
        self.gems = [x for x in self.gems if x.alive]
        counts = self.team_gems()
        leader = None
        for t in (0, 1):
            if counts[t] >= self.WIN_GEMS and counts[t] > counts[1 - t]:
                leader = t
        if leader != self.leader:
            self.leader = leader
            self.countdown = self.COUNTDOWN if leader is not None else None
        elif leader is not None:
            before = math.ceil(self.countdown)
            self.countdown -= dt
            if math.ceil(self.countdown) != before and before <= 5:
                audio.event("countdown", self.game)

    def on_death(self, victim, killer):
        n = getattr(victim, "gems", 0)
        victim.gems = 0
        if n:
            self.scatter(victim.x, victim.y, n)

    def check_end(self):
        if self.countdown is not None and self.countdown <= 0:
            return {"winner": self.leader}
        return None

    def result_for(self, player, end):
        win, title, _ = super().result_for(player, end)
        c = self.team_gems()
        return win, title, f"Διαμάντια {c[player.team]} - {c[1 - player.team]}"

    def bot_objective(self, bot):
        g = self.game
        home = bot.spawn
        if self.leader == bot.team and bot.gems > 0:
            return {"point": home, "urgent": True}                 # κρατάμε το προβάδισμα
        if bot.gems >= 4 and bot.hp < bot.max_hp * 0.5:
            return {"point": home, "urgent": True}                 # προστάτεψε τα διαμάντια
        best, bd = None, 9 * TILE
        for gem in self.gems:
            d = math.hypot(gem.x - bot.x, gem.y - bot.y)
            if d < bd:
                best, bd = gem, d
        if best:
            return {"point": (best.x, best.y), "urgent": bd < 6 * TILE}
        if self.leader is not None and self.leader != bot.team:
            # ο αντίπαλος προηγείται: κυνήγα όποιον κουβαλάει τα περισσότερα
            carriers = [b for b in g.brawlers if b.alive and b.team != bot.team and b.gems > 0
                        and g.is_visible_to(b, bot)]
            if carriers:
                c = max(carriers, key=lambda b: b.gems)
                return {"point": (c.x, c.y), "urgent": True, "target": c}
        return {"point": self.mine, "urgent": False}

    def draw_world(self, screen, cx, cy, layer):
        if layer != "low":
            return
        g = self.game
        mx, my = self.mine[0] - cx, self.mine[1] - cy
        alpha_circle(screen, (170, 90, 255), (mx, my), 46 + 4 * math.sin(g.time * 3), 50)
        for gem in self.gems:
            bob = math.sin(gem.t * 4) * 3
            _diamond(screen, gem.x - cx, gem.y - cy + bob, 11, (190, 100, 255))

    def draw_overlay(self, screen, b, cx, cy):
        n = getattr(b, "gems", 0)
        if n:
            x, y = b.x - cx + 46, b.y - cy - b.radius - 22 - b.leap_height
            _diamond(screen, x, y, 9, (190, 100, 255))
            ui.text(screen, str(n), (x + 14, y - 10), 18, WHITE, shadow=True, bold=True)

    def draw_hud(self, screen):
        c = self.team_gems()
        cx = SCREEN_W / 2
        pygame.draw.rect(screen, (20, 20, 34), (cx - 130, 8, 260, 46), border_radius=12)
        _diamond(screen, cx - 90, 31, 13, BLUE_TEAM)
        ui.text(screen, str(c[0]), (cx - 55, 31), 30, BLUE_TEAM, center=True, bold=True)
        _diamond(screen, cx + 90, 31, 13, RED_TEAM)
        ui.text(screen, str(c[1]), (cx + 55, 31), 30, RED_TEAM, center=True, bold=True)
        ui.text(screen, f"/ {self.WIN_GEMS}", (cx, 31), 18, (180, 180, 200), center=True)
        if self.countdown is not None:
            col = TEAM_COLORS[self.leader]
            ui.text(screen, f"{TEAM_NAMES[self.leader]}: {math.ceil(self.countdown)}",
                    (cx, 86), 34, col, center=True, shadow=True, bold=True)


# =====================================================================
class Ball:
    RADIUS = 18

    def __init__(self, x, y):
        self.x, self.y = x, y
        self.vx = self.vy = 0.0
        self.owner = None
        self.no_pick = {}        # id(μαχητή) -> χρόνος που δεν μπορεί να την ξαναπιάσει
        self.spin = 0.0
        self.armed = False       # ο άνθρωπος πρέπει να αφήσει το R2/R1 πριν σουτάρει


class ArenaBall(Mode):
    """3v3: βάλε την μπάλα στο τέρμα του αντιπάλου. 2 γκολ = νίκη. Επίθεση = πάσα/σουτ, super = δυνατό σουτ."""
    respawn_time = 3.0
    GOALS_TO_WIN = 2
    TIME = 150.0
    KICK = 1050
    POWER_KICK = 1550

    def setup(self):
        g = self.game
        m = g.map
        self.score = [0, 0]
        self.time_left = self.TIME
        self.center = m.ball_spawn or (m.px_w / 2, m.px_h / 2)
        self.ball = Ball(*self.center)
        # η ομάδα 0 (μπλε) σκοράρει στο 'Z', η ομάδα 1 (κόκκινοι) στο 'Y'
        self.goal_tiles = {0: set(m.goals.get("Z", [])), 1: set(m.goals.get("Y", []))}
        self.goal_center = {}
        for t, tiles in self.goal_tiles.items():
            if tiles:
                self.goal_center[t] = (sum((x + 0.5) * TILE for x, _ in tiles) / len(tiles),
                                       sum((y + 0.5) * TILE for _, y in tiles) / len(tiles))
            else:   # πίστα χωρίς τέρματα: πάνω/κάτω άκρη
                self.goal_center[t] = (m.px_w / 2, TILE * 1.5 if t == 0 else m.px_h - TILE * 1.5)

    def kick(self, b, dx, dy, power):
        ball = self.ball
        ball.owner = None
        ball.vx, ball.vy = dx * power, dy * power
        ball.no_pick[id(b)] = 0.35
        b.last_attack = self.game.time
        audio.play_at("kick", ball.x, ball.y, self.game)

    def auto_kick_dir(self, b):
        """Auto-aim με την μπάλα: προς το τέρμα αν δεν έχει τοίχο στη μέση, αλλιώς εκεί που κοιτάς."""
        m = self.game.map
        gx, gy = self.goal_center[b.team]
        if m.line_clear(b.x, b.y, gx, gy):
            return gx - b.x, gy - b.y
        best, bd = None, 1e18
        for tx, ty in self.goal_tiles[b.team]:
            px, py = (tx + 0.5) * TILE, (ty + 0.5) * TILE
            d = math.hypot(px - b.x, py - b.y)
            if d < bd and m.line_clear(b.x, b.y, px, py):
                best, bd = (px - b.x, py - b.y), d
        return best or b.facing

    def intercept_fire(self, b, direction, is_super):
        ball = self.ball
        if ball.owner is not b:
            return False
        if not ball.armed:         # μόλις την έπιασες κρατώντας το κουμπί: πρώτα άφησέ το
            return True
        if is_super and not b.super_ready:
            if b is self.game.player:
                self.game.effects.append(FloatText(b.x, b.y - 70, "Το super δεν είναι γεμάτο",
                                                   (255, 200, 120), 0.7, 16))
            return True
        if direction is None:
            direction = self.auto_kick_dir(b)
        dx, dy = _norm(*direction)
        if dx == dy == 0:
            dx, dy = b.facing
        if is_super:
            b.super_charge = 0.0
        self.kick(b, dx, dy, self.POWER_KICK if is_super else self.KICK)
        return True

    def update(self, dt):
        g = self.game
        self.time_left = max(0.0, self.time_left - dt)
        ball = self.ball
        for k in list(ball.no_pick):
            ball.no_pick[k] -= dt
            if ball.no_pick[k] <= 0:
                del ball.no_pick[k]
        o = ball.owner
        if o is not None and not ball.armed and not o.attack_held and not o.super_held:
            ball.armed = True
        if o is not None:
            if not o.alive or o.stun_t > 0 or o.kb_t > 0:
                ball.owner = None          # χάνει την μπάλα αν πεθάνει/ζαλιστεί/σπρωχτεί
                ball.no_pick[id(o)] = 0.6
            else:
                ball.x = o.x + o.facing[0] * (o.radius + 12)
                ball.y = o.y + o.facing[1] * (o.radius + 12)
                if g.map.circle_blocked(ball.x, ball.y, Ball.RADIUS - 4):
                    ball.x, ball.y = o.x, o.y
                ball.vx, ball.vy = o.vx, o.vy
        if ball.owner is None:
            k = math.exp(-1.3 * dt)
            ball.vx *= k
            ball.vy *= k
            speed = math.hypot(ball.vx, ball.vy)
            ball.spin += speed * dt * 0.05
            _move_bouncing(ball, dt, g.map, Ball.RADIUS, over_water=True)   # πετάει πάνω από νερό
            if speed < 160 and g.map.circle_blocked(ball.x, ball.y, Ball.RADIUS - 6):
                # σταμάτησε πάνω σε νερό: βγαίνει στην πιο κοντινή στεριά
                ball.x, ball.y = g.map.nearest_free(ball.x, ball.y, Ball.RADIUS)
                ball.vx = ball.vy = 0.0
            for b in g.brawlers:
                if b.alive and b.can_act and id(b) not in ball.no_pick and b.leap_height < 30 and \
                        math.hypot(b.x - ball.x, b.y - ball.y) < b.radius + Ball.RADIUS:
                    ball.owner = b
                    ball.armed = b.control == "bot"
                    break
        # γκολ;
        tile = (int(ball.x // TILE), int(ball.y // TILE))
        for team, tiles in self.goal_tiles.items():
            if tile in tiles:
                self.goal(team)
                return

    def goal(self, team):
        g = self.game
        self.score[team] += 1
        audio.event("goal", g)
        for _ in range(40):
            g.effects.append(Particle(self.ball.x, self.ball.y, TEAM_COLORS[team], speed=420, life=1.0, size=8))
        self.ball.owner = None
        self.ball.vx = self.ball.vy = 0.0
        if self.score[team] >= self.GOALS_TO_WIN:
            return
        g.freeze(2.5, f"ΓΚΟΛ! {TEAM_NAMES[team]}  {self.score[0]} - {self.score[1]}", TEAM_COLORS[team],
                 self.after_goal)

    def after_goal(self):
        self.game.reset_round(new_map=False, reset_super=False)
        self.ball = Ball(*self.center)

    def check_end(self):
        for t in (0, 1):
            if self.score[t] >= self.GOALS_TO_WIN:
                return {"winner": t}
        if self.time_left <= 0:
            if self.score[0] == self.score[1]:
                return {"winner": None}
            return {"winner": 0 if self.score[0] > self.score[1] else 1}
        return None

    def result_for(self, player, end):
        win, title, _ = super().result_for(player, end)
        return win, title, f"Γκολ {self.score[player.team]} - {self.score[1 - player.team]}"

    def bot_objective(self, bot):
        g = self.game
        ball = self.ball
        tg = self.goal_center[bot.team]          # εκεί που σκοράρω
        og = self.goal_center[1 - bot.team]      # το δικό μου τέρμα
        if ball.owner is bot:
            d_goal = math.hypot(tg[0] - bot.x, tg[1] - bot.y)
            kick = None
            clear = g.map.line_clear(bot.x, bot.y, tg[0], tg[1])
            if clear and d_goal < 6.5 * TILE:
                kick = (tg[0] - bot.x, tg[1] - bot.y)
            elif clear and d_goal < 11 * TILE:
                near = any(e.alive and e.team != bot.team and math.hypot(e.x - bot.x, e.y - bot.y) < 2.5 * TILE
                           for e in g.brawlers)
                if near:
                    kick = (tg[0] - bot.x, tg[1] - bot.y)
            return {"point": tg, "urgent": True, "kick": kick}
        if ball.owner is None:
            mates = [b for b in g.brawlers if b.alive and b.team == bot.team]
            closest = min(mates, key=lambda b: math.hypot(b.x - ball.x, b.y - ball.y))
            if closest is bot:
                return {"point": (ball.x, ball.y), "urgent": True}
            return {"point": ((ball.x + og[0]) / 2, (ball.y + og[1]) / 2), "urgent": False}
        if ball.owner.team == bot.team:
            return {"point": (ball.x + (tg[0] - ball.x) * 0.35, ball.y + (tg[1] - ball.y) * 0.35),
                    "urgent": False}
        o = ball.owner             # ο αντίπαλος έχει την μπάλα: μάρκαρέ τον / γύρνα να αμυνθείς
        d = math.hypot(o.x - bot.x, o.y - bot.y)
        if d < 10 * TILE:
            return {"point": (o.x, o.y), "urgent": True, "target": o}
        return {"point": ((o.x + og[0]) / 2, (o.y + og[1]) / 2), "urgent": True}

    def draw_world(self, screen, cx, cy, layer):
        if layer == "low":
            me = self.game.player.team
            for team, (gx, gy) in self.goal_center.items():
                if team == me:
                    label, col = "ΣΚΟΡΑΡΕ ΕΔΩ", TEAM_COLORS[1 - me]
                else:
                    label, col = "ΤΟ ΤΕΡΜΑ ΣΑΣ", TEAM_COLORS[me]
                ui.text(screen, label, (gx - cx, gy - cy + 8), 18, col, center=True, shadow=True, bold=True)
            return
        if layer != "high":
            return
        ball = self.ball
        x, y = ball.x - cx, ball.y - cy
        r = Ball.RADIUS
        if ball.owner is not None:
            o = ball.owner
            alpha_circle(screen, TEAM_COLORS[o.team] if o.team in (0, 1) else WHITE,
                         (o.x - cx, o.y - cy), o.radius + 14, 200, 4)
        else:
            alpha_circle(screen, (255, 255, 255), (x, y), r + 10 + 3 * math.sin(self.game.time * 6), 90, 3)
        pygame.draw.ellipse(screen, (0, 0, 0), (x - r, y + r - 6, 2 * r, 10))
        pygame.draw.circle(screen, (245, 245, 245), (int(x), int(y)), r)
        for i in range(5):
            a = ball.spin + i * math.tau / 5
            pygame.draw.circle(screen, (40, 40, 50), (int(x + math.cos(a) * r * 0.55),
                                                      int(y + math.sin(a) * r * 0.55)), 4)
        pygame.draw.circle(screen, (40, 40, 50), (int(x), int(y)), r, 2)

    def draw_hud(self, screen):
        cx = SCREEN_W / 2
        pygame.draw.rect(screen, (20, 20, 34), (cx - 120, 8, 240, 46), border_radius=12)
        ui.text(screen, str(self.score[0]), (cx - 60, 31), 32, BLUE_TEAM, center=True, bold=True)
        ui.text(screen, str(self.score[1]), (cx + 60, 31), 32, RED_TEAM, center=True, bold=True)
        t = int(math.ceil(self.time_left))
        ui.text(screen, f"{t // 60}:{t % 60:02d}", (cx, 31), 22, WHITE, center=True, bold=True)
        g = self.game
        if self.ball.owner is g.player:
            pad = controls.has_controller()
            atk, sup = ("R2", "R1") if pad else ("J", "K")
            if not self.ball.armed:
                msg = f"Έχεις την μπάλα! Άφησε το {atk} για να μπορείς να σουτάρεις"
            else:
                msg = f"Έχεις την μπάλα! Πήγαινε προς το βέλος  •  {atk}: σουτ  •  {sup}: δυνατό σουτ"
            ui.text(screen, msg, (cx, SCREEN_H - 62), 19, YELLOW, center=True, shadow=True, bold=True)
            gx, gy = self.goal_center[g.player.team]
            _goal_arrow(screen, gx - g.cam_x, gy - g.cam_y, TEAM_COLORS[1 - g.player.team], g.time)


def _goal_arrow(screen, sx, sy, color, t):
    """Βέλος προς το τέρμα: στην άκρη της οθόνης αν το τέρμα δεν φαίνεται, αλλιώς πάνω από αυτό."""
    margin, top = 70, 120          # πάνω αφήνουμε χώρο για το σκορ
    if margin < sx < SCREEN_W - margin and top < sy < SCREEN_H - margin:
        bob = 8 * math.sin(t * 6)
        tip = (sx, sy - 40 + bob)
        ang = math.pi / 2
    else:
        ccx, ccy = SCREEN_W / 2, SCREEN_H / 2
        dx, dy = sx - ccx, sy - ccy
        k = min((SCREEN_W / 2 - margin) / abs(dx) if dx else 1e9,
                (SCREEN_H / 2 - (top if dy < 0 else margin)) / abs(dy) if dy else 1e9)
        tip = (ccx + dx * k, ccy + dy * k)
        ang = math.atan2(dy, dx)
    ux, uy = math.cos(ang), math.sin(ang)
    px, py = -uy, ux
    base = (tip[0] - ux * 34, tip[1] - uy * 34)
    pts = [tip, (base[0] + px * 18, base[1] + py * 18), (base[0] - px * 18, base[1] - py * 18)]
    pygame.draw.polygon(screen, color, pts)
    pygame.draw.polygon(screen, WHITE, pts, 3)


MODE_CLASSES = {
    "last_stand": LastStand,
    "duel": Duel,
    "crystal_rush": CrystalRush,
    "arena_ball": ArenaBall,
}


def make_mode(game, mode_id):
    return MODE_CLASSES.get(mode_id, LastStand)(game)
