"""Βοηθητικά για κείμενο και απλά στοιχεία UI."""
import pygame

_FONTS = {}


def font(size, bold=False):
    key = (size, bold)
    if key not in _FONTS:
        # Η Arial έχει ελληνικούς χαρακτήρες στα Windows
        _FONTS[key] = pygame.font.SysFont("segoeui,arial,dejavusans", size, bold=bold)
    return _FONTS[key]


def text(surf, msg, pos, size=20, color=(255, 255, 255), center=False, shadow=False,
         bold=False, right=False):
    f = font(size, bold)
    img = f.render(str(msg), True, color)
    rect = img.get_rect()
    if center:
        rect.center = (int(pos[0]), int(pos[1]))
    elif right:
        rect.topright = (int(pos[0]), int(pos[1]))
    else:
        rect.topleft = (int(pos[0]), int(pos[1]))
    if shadow:
        sh = f.render(str(msg), True, (0, 0, 0))
        surf.blit(sh, rect.move(2, 2))
    surf.blit(img, rect)
    return rect


def dim(surf, alpha=150):
    s = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    s.fill((0, 0, 0, alpha))
    surf.blit(s, (0, 0))


def menu_list(surf, items, selected, center_x, top_y, size=34, gap=56):
    for i, item in enumerate(items):
        sel = i == selected
        col = (255, 215, 70) if sel else (220, 220, 220)
        label = f"»  {item}  «" if sel else item
        text(surf, label, (center_x, top_y + i * gap), size, col, center=True, shadow=True, bold=sel)


def arrow(surf, pos, direction, size=14, color=(255, 215, 70)):
    x, y = pos
    pts = {"up": [(x, y - size), (x - size, y + size // 2), (x + size, y + size // 2)],
           "down": [(x, y + size), (x - size, y - size // 2), (x + size, y - size // 2)],
           "left": [(x - size, y), (x + size // 2, y - size), (x + size // 2, y + size)],
           "right": [(x + size, y), (x - size // 2, y - size), (x - size // 2, y + size)]}[direction]
    pygame.draw.polygon(surf, color, pts)


def wrap(surf, msg, pos, width, size=18, color=(255, 255, 255), bold=False, line_gap=4):
    """Κείμενο σε πολλές γραμμές μέσα σε πλάτος width. Επιστρέφει το ύψος που έπιασε."""
    f = font(size, bold)
    words = str(msg).split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if f.size(test)[0] <= width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    x, y = pos
    lh = f.get_linesize()
    for i, line in enumerate(lines):
        surf.blit(f.render(line, True, color), (x, y + i * (lh + line_gap - 4)))
    return len(lines) * (lh + line_gap - 4)


# ---------------- κοινά γραφικά για τα μενού (Φάση 6) ----------------
COIN_C = (255, 200, 50)
GEM_C = (80, 230, 140)
CREDIT_C = (200, 120, 255)
TROPHY_C = (255, 170, 40)


def gradient(surf, top, bottom):
    w, h = surf.get_size()
    for i in range(0, h, 4):
        t = i / h
        c = tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        surf.fill(c, (0, i, w, 4))


def panel(surf, rect, color=(26, 28, 52), border=(90, 98, 150), radius=14, width=2):
    pygame.draw.rect(surf, color, rect, border_radius=radius)
    if border:
        pygame.draw.rect(surf, border, rect, width, border_radius=radius)


def icon(surf, kind, x, y, r=11):
    """Εικονίδια: coins (νόμισμα), gems (πετράδι), credits, trophies (κύπελλο), box."""
    x, y = int(x), int(y)
    if kind == "coins":
        pygame.draw.circle(surf, (170, 120, 20), (x, y + 2), r)
        pygame.draw.circle(surf, COIN_C, (x, y), r)
        pygame.draw.circle(surf, (255, 235, 140), (x, y), r - 4, 2)
    elif kind == "gems":
        pts = [(x, y - r), (x + r, y - r // 3), (x, y + r), (x - r, y - r // 3)]
        pygame.draw.polygon(surf, GEM_C, pts)
        pygame.draw.polygon(surf, (200, 255, 220), pts, 2)
        pygame.draw.line(surf, (200, 255, 220), (x - r, y - r // 3), (x + r, y - r // 3), 1)
    elif kind == "credits":
        pygame.draw.circle(surf, CREDIT_C, (x, y), r)
        pygame.draw.circle(surf, (240, 220, 255), (x, y), r, 2)
        pygame.draw.arc(surf, (255, 255, 255), (x - r // 2, y - r // 2, r, r), 0.8, 5.5, 3)
    elif kind == "trophies":
        pygame.draw.rect(surf, TROPHY_C, (x - r + 3, y - r, 2 * r - 6, r + 2), border_radius=4)
        pygame.draw.rect(surf, TROPHY_C, (x - 2, y, 4, r - 2))
        pygame.draw.rect(surf, TROPHY_C, (x - r // 2 - 1, y + r - 4, r + 2, 4))
        pygame.draw.circle(surf, TROPHY_C, (x - r + 2, y - r // 2), r // 3, 2)
        pygame.draw.circle(surf, TROPHY_C, (x + r - 2, y - r // 2), r // 3, 2)
    elif kind in ("box", "big", "mega"):
        col = {"box": (90, 170, 255), "big": (190, 110, 255), "mega": (255, 200, 60)}[kind]
        pygame.draw.rect(surf, col, (x - r, y - r + 3, 2 * r, 2 * r - 3), border_radius=4)
        pygame.draw.rect(surf, (255, 255, 255), (x - r, y - r + 3, 2 * r, 2 * r - 3), 2, border_radius=4)
        pygame.draw.line(surf, (255, 255, 255), (x - r, y - 1), (x + r, y - 1), 2)
        pygame.draw.rect(surf, (255, 240, 180), (x - 3, y - 5, 6, 8))


def pill(surf, x, y, kind, value, w=118):
    """Μετρητής πόρου (πάνω μπάρα)."""
    r = pygame.Rect(x, y, w, 34)
    pygame.draw.rect(surf, (14, 14, 28), r, border_radius=17)
    pygame.draw.rect(surf, (70, 74, 110), r, 2, border_radius=17)
    icon(surf, kind, x + 18, y + 17, 11)
    text(surf, short_number(value), (x + w - 12, y + 4), 20, (255, 255, 255), right=True, bold=True)
    return r


def short_number(value):
    """1.234 / 56.789 / 123K / 1,2M – ώστε να χωράει στο κουτάκι."""
    try:
        v = int(value)
    except (TypeError, ValueError):
        return str(value)
    if v >= 1_000_000:
        return f"{v / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "M"
    if v >= 100_000:
        return f"{v // 1000}K"
    return f"{v:,}".replace(",", ".")


def resource_bar(surf, profile, x_right=None):
    w = surf.get_width()
    x = (x_right or w - 12)
    items = [("credits", profile.credits), ("gems", profile.gems), ("coins", profile.coins)]
    for kind, val in items:
        x -= 126
        pill(surf, x, 10, kind, val)
    return x


def toast(surf, msg, color=(255, 255, 255), y=None):
    w, h = surf.get_size()
    f = font(22, True)
    img = f.render(msg, True, color)
    r = img.get_rect(center=(w // 2, y or h - 90)).inflate(36, 18)
    pygame.draw.rect(surf, (12, 12, 24), r, border_radius=14)
    pygame.draw.rect(surf, color, r, 2, border_radius=14)
    surf.blit(img, img.get_rect(center=r.center))
