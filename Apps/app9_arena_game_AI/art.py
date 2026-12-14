"""Σχεδίαση χαρακτήρων και βλημάτων με κώδικα (όταν δεν υπάρχουν εικόνες)."""
import math

import pygame

import images

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)


def darker(c, f=0.6):
    return tuple(max(0, int(v * f)) for v in c)


def lighter(c, f=0.35):
    return tuple(min(255, int(v + (255 - v) * f)) for v in c)


def draw_figure(surf, x, y, r, data, facing=(1.0, 0.0), flash=False, t=0.0):
    """Σχεδιάζει τον χαρακτήρα με κέντρο (x, y) και "ακτίνα" r."""
    img = images.character(data.get("id", ""), r, facing[0], flash)
    if img is not None:                 # δική σου εικόνα στο assets/images/characters/
        surf.blit(img, img.get_rect(center=(int(x), int(y))))
        return
    look = data.get("look", {})
    color = tuple(data.get("color", (200, 120, 60)))
    shape = look.get("shape", "round")
    body = WHITE if flash else color
    dark = darker(color, 0.5)
    fx, fy = facing
    x, y = int(x), int(y)

    if look.get("aura"):
        # Ultra Legendary: λάμψη που αλλάζει χρώματα
        for i in range(3):
            hue = (t * 120 + i * 120) % 360
            c = pygame.Color(0)
            c.hsva = (hue, 70, 100, 100)
            a = t * 3 + i * 2.1
            pygame.draw.circle(surf, c, (int(x + math.cos(a) * (r + 6)),
                                         int(y + math.sin(a) * (r + 6))), max(3, r // 6))

    # όπλο
    wc = lighter(tuple(data.get("attack", {}).get("color", (90, 90, 100))), 0.0)
    pygame.draw.line(surf, darker(wc, 0.55), (x, y), (x + fx * (r + 12), y + fy * (r + 12)), 8)
    pygame.draw.circle(surf, wc, (int(x + fx * (r + 12)), int(y + fy * (r + 12))), 5)

    # σώμα
    if shape == "square":
        rect = pygame.Rect(0, 0, 2 * r, 2 * r - 2)
        rect.center = (x, y)
        pygame.draw.rect(surf, dark, rect, border_radius=r // 2)
        pygame.draw.rect(surf, body, rect.inflate(-6, -6).move(0, -3), border_radius=r // 2)
    elif shape == "tall":
        rect = pygame.Rect(0, 0, int(r * 1.7), int(r * 2.2))
        rect.center = (x, y - 2)
        pygame.draw.ellipse(surf, dark, rect)
        pygame.draw.ellipse(surf, body, rect.inflate(-6, -6).move(0, -3))
    elif shape == "bean":
        rect = pygame.Rect(0, 0, int(r * 2.2), int(r * 1.8))
        rect.center = (x, y + 2)
        pygame.draw.ellipse(surf, dark, rect)
        pygame.draw.ellipse(surf, body, rect.inflate(-6, -6).move(0, -3))
    else:
        pygame.draw.circle(surf, dark, (x, y), r)
        pygame.draw.circle(surf, body, (x, y - 3), r - 3)
    # κοιλιά/γυαλάδα
    pygame.draw.circle(surf, lighter(body, 0.35), (x - r // 3, y - r // 2), max(2, r // 5))

    _accessory(surf, x, y, r, look.get("accessory", "none"), color)
    _eyes(surf, x, y, r, look.get("eyes", "normal"), fx, fy)


def _eyes(surf, x, y, r, kind, fx, fy):
    px, py = -fy, fx
    ex0, ey0 = x + fx * r * 0.38, y - r * 0.25 + fy * r * 0.38
    if kind == "visor":
        p1 = (ex0 - px * r * 0.55, ey0 - py * r * 0.55)
        p2 = (ex0 + px * r * 0.55, ey0 + py * r * 0.55)
        pygame.draw.line(surf, (30, 30, 40), p1, p2, max(6, r // 3))
        pygame.draw.line(surf, (110, 240, 255), p1, p2, max(2, r // 8))
        return
    if kind == "cyclops":
        pygame.draw.circle(surf, WHITE, (int(ex0), int(ey0)), max(5, r // 3))
        pygame.draw.circle(surf, BLACK, (int(ex0 + fx * 3), int(ey0 + fy * 3)), max(3, r // 6))
        return
    er = max(4, r // 4)
    for side in (-1, 1):
        ex = ex0 + px * r * 0.33 * side
        ey = ey0 + py * r * 0.33 * side
        pygame.draw.circle(surf, WHITE, (int(ex), int(ey)), er)
        pygame.draw.circle(surf, BLACK, (int(ex + fx * 2), int(ey + fy * 2)), max(2, er // 2))
        if kind == "angry":
            pygame.draw.line(surf, BLACK, (ex - er, ey - er - 2 + side * 2), (ex + er, ey - er - 2 - side * 2), 3)
        elif kind == "happy":
            pygame.draw.arc(surf, BLACK, (ex - er, ey - er - 6, 2 * er, er), 0.3, math.pi - 0.3, 2)


def _accessory(surf, x, y, r, kind, color):
    top = y - r
    dc = darker(color, 0.45)
    if kind == "cap":
        pygame.draw.ellipse(surf, dc, (x - r * 0.8, top - 6, r * 1.6, r * 0.8))
        pygame.draw.rect(surf, dc, (x, top + 2, r * 0.9, 6), border_radius=3)
    elif kind == "horns":
        for s in (-1, 1):
            pygame.draw.polygon(surf, (240, 230, 210), [(x + s * r * 0.45, top + 6),
                                                        (x + s * r * 0.85, top - r * 0.55),
                                                        (x + s * r * 0.2, top + 4)])
    elif kind == "antenna":
        pygame.draw.line(surf, (60, 60, 70), (x, top + 2), (x + 4, top - r * 0.6), 3)
        pygame.draw.circle(surf, (255, 80, 80), (int(x + 4), int(top - r * 0.6)), 5)
    elif kind == "ears":
        for s in (-1, 1):
            pygame.draw.polygon(surf, dc, [(x + s * r * 0.3, top + 6), (x + s * r * 0.75, top - r * 0.5),
                                           (x + s * r * 0.85, top + r * 0.3)])
    elif kind == "spikes":
        for i in range(-2, 3):
            bx = x + i * r * 0.3
            pygame.draw.polygon(surf, dc, [(bx - 5, top + 6), (bx, top - 10), (bx + 5, top + 6)])
    elif kind == "helmet":
        pygame.draw.arc(surf, (150, 155, 170), (x - r, top - 2, 2 * r, 2 * r), 0.2, math.pi - 0.2, 7)
    elif kind == "bandana":
        pygame.draw.rect(surf, (210, 40, 50), (x - r * 0.9, top + r * 0.35, r * 1.8, 7), border_radius=3)
        pygame.draw.line(surf, (210, 40, 50), (x - r * 0.85, top + r * 0.45), (x - r * 1.3, top + r * 0.9), 4)
    elif kind == "mohawk":
        for i in range(-2, 3):
            pygame.draw.circle(surf, (255, 90, 160), (int(x + i * 4), int(top - 2 - (2 - abs(i)) * 3)), 5)
    elif kind == "visor":
        pygame.draw.rect(surf, (40, 40, 50), (x - r * 0.7, top - 4, r * 1.4, 8), border_radius=4)
    elif kind == "leaf":
        pygame.draw.line(surf, (60, 120, 40), (x, top + 4), (x, top - 6), 3)
        pygame.draw.ellipse(surf, (90, 200, 80), (x, top - 14, 16, 9))
    elif kind == "hood":
        pygame.draw.arc(surf, dc, (x - r - 2, top - 4, 2 * r + 4, 2 * r + 4), 0.1, math.pi - 0.1, 9)
    elif kind == "goggles":
        for s in (-1, 1):
            pygame.draw.circle(surf, (90, 200, 255), (int(x + s * r * 0.35), int(top + 3)), 6)
            pygame.draw.circle(surf, (40, 40, 50), (int(x + s * r * 0.35), int(top + 3)), 6, 2)
    elif kind == "crown":
        pts = [(x - r * 0.6, top + 4), (x - r * 0.6, top - 10), (x - r * 0.3, top - 2), (x, top - 14),
               (x + r * 0.3, top - 2), (x + r * 0.6, top - 10), (x + r * 0.6, top + 4)]
        pygame.draw.polygon(surf, (255, 210, 50), pts)
        pygame.draw.polygon(surf, (190, 140, 20), pts, 2)
        pygame.draw.circle(surf, (255, 60, 90), (int(x), int(top - 4)), 3)
    elif kind == "halo":
        pygame.draw.ellipse(surf, (255, 235, 120), (x - r * 0.6, top - 16, r * 1.2, 9), 3)


# ---------- βλήματα ----------
STYLE_BY_ELEMENT = {
    "fire": "flame", "ice": "shard", "storm": "bolt", "earth": "rock", "water": "bubble",
    "shadow": "orb", "light": "star", "poison": "blob", "metal": "bullet", "nature": "leaf",
    "cosmic": "orb", "time": "ring", "wind": "swirl",
}


def draw_projectile(surf, x, y, vx, vy, r, color, style, t=0.0):
    x, y = int(x), int(y)
    sp = math.hypot(vx, vy) or 1
    ux, uy = vx / sp, vy / sp
    dark = darker(color, 0.7)
    if style == "flame":
        for i in range(3):
            pygame.draw.circle(surf, (255, 200 - i * 60, 60), (int(x - ux * i * r * 0.7), int(y - uy * i * r * 0.7)),
                               max(2, r - i * 2))
    elif style == "shard":
        px, py = -uy, ux
        pts = [(x + ux * r * 1.6, y + uy * r * 1.6), (x + px * r * 0.6, y + py * r * 0.6),
               (x - ux * r, y - uy * r), (x - px * r * 0.6, y - py * r * 0.6)]
        pygame.draw.polygon(surf, color, pts)
        pygame.draw.polygon(surf, WHITE, pts, 1)
    elif style == "bolt":
        px, py = -uy, ux
        pts = [(x - ux * r * 1.5, y - uy * r * 1.5), (x + px * 4, y + py * 4),
               (x - px * 4, y - py * 4), (x + ux * r * 1.5, y + uy * r * 1.5)]
        pygame.draw.lines(surf, color, False, pts, 4)
        pygame.draw.lines(surf, WHITE, False, pts, 1)
    elif style == "rock":
        pygame.draw.circle(surf, dark, (x, y), r)
        pygame.draw.circle(surf, color, (x - 2, y - 2), max(2, r - 3))
    elif style == "bubble":
        pygame.draw.circle(surf, color, (x, y), r, 3)
        pygame.draw.circle(surf, WHITE, (x - r // 3, y - r // 3), max(2, r // 4))
    elif style == "star":
        pts = []
        for i in range(10):
            a = t * 8 + i * math.pi / 5
            rr = r * (1.3 if i % 2 == 0 else 0.55)
            pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
        pygame.draw.polygon(surf, color, pts)
    elif style == "blob":
        pygame.draw.circle(surf, dark, (x, y), r)
        pygame.draw.circle(surf, color, (x, y - 1), max(2, r - 2))
        pygame.draw.circle(surf, lighter(color, 0.5), (x - r // 3, y - r // 3), max(1, r // 4))
    elif style == "leaf":
        a = math.atan2(uy, ux) + math.sin(t * 20) * 0.5
        rect = pygame.Rect(0, 0, r * 2.4, r * 1.2)
        s = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.ellipse(s, color, s.get_rect())
        s = pygame.transform.rotate(s, -math.degrees(a))
        surf.blit(s, s.get_rect(center=(x, y)))
    elif style == "ring":
        pygame.draw.circle(surf, color, (x, y), r, 3)
        pygame.draw.circle(surf, WHITE, (x, y), max(2, r // 3))
    elif style == "swirl":
        for i in range(3):
            a = t * 14 + i * 2.1
            pygame.draw.circle(surf, color, (int(x + math.cos(a) * r * 0.6), int(y + math.sin(a) * r * 0.6)),
                               max(2, r // 2))
    elif style == "orb":
        pygame.draw.circle(surf, dark, (x, y), r + 2)
        pygame.draw.circle(surf, color, (x, y), r)
        pygame.draw.circle(surf, WHITE, (x, y), max(2, r // 3))
    else:  # bullet
        tail = (x - ux * r * 2, y - uy * r * 2)
        pygame.draw.line(surf, dark, tail, (x, y), max(2, r))
        pygame.draw.circle(surf, color, (x, y), r)
        pygame.draw.circle(surf, WHITE, (x, y), max(2, r // 2))
