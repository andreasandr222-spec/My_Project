"""Φόρτωση πιστών από αρχεία JSON και μικρές εικόνες προεπισκόπησης.

Έτοιμες πίστες:  maps/      (μέσα στο .exe)
Δικές σου:       my_maps/   (δίπλα στο .exe – φτιάχνονται από τον Map Editor)

Μορφή αρχείου:
{
  "name": "Όνομα πίστας",
  "mode": "last_stand" | "crystal_rush" | "arena_ball",
  "theme": "desert" | "meadow" | ... (βλ. settings.THEMES),
  "rows": ["XXXX...", ...]          (σύμβολα: βλ. tilemap.py)
}
"""
import json
import os

import pygame

from paths import resource_path, user_path
from settings import THEMES

BUILTIN_DIR = resource_path("maps")
CUSTOM_DIR = user_path("my_maps")


class MapInfo:
    def __init__(self, data, path, custom):
        self.name = data["name"]
        self.mode = data.get("mode", "last_stand")
        self.theme = data.get("theme", "desert")
        if self.theme not in THEMES:
            self.theme = "desert"
        self.rows = data["rows"]
        self.order = data.get("order", 999)
        self.path = path
        self.custom = custom
        self._previews = {}

    @property
    def size(self):
        return max(len(r) for r in self.rows), len(self.rows)

    def preview(self, theme_key, max_w, max_h):
        key = (theme_key, max_w, max_h)
        if key not in self._previews:
            self._previews[key] = render_preview(self.rows, THEMES[theme_key], max_w, max_h)
        return self._previews[key]


def _load_dir(folder, custom):
    out = []
    if not os.path.isdir(folder):
        return out
    for fn in sorted(os.listdir(folder)):
        if not fn.lower().endswith(".json"):
            continue
        path = os.path.join(folder, fn)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if not data.get("rows"):
                raise ValueError("χωρίς rows")
            out.append(MapInfo(data, path, custom))
        except (OSError, ValueError, KeyError) as e:
            print(f"[maps] Παράλειψη {fn}: {e}")
    return out


def load_all_maps():
    builtin = sorted(_load_dir(BUILTIN_DIR, False), key=lambda m: (m.order, m.name))
    custom = sorted(_load_dir(CUSTOM_DIR, True), key=lambda m: m.name)
    return builtin + custom


_MARK_COLORS = {"S": (255, 255, 255), "1": (70, 140, 255), "2": (255, 80, 80),
                "M": (190, 100, 255), "O": (255, 255, 255),
                "Y": (70, 140, 255), "Z": (255, 80, 80)}


def tile_color(ch, theme):
    if ch == "X":
        return theme["steel_top"]
    if ch == "#":
        return theme["wall_top"]
    if ch == "C":
        return theme["crate"]
    if ch == "*":
        return theme["bush"]
    if ch == "~":
        return theme["water"]
    return theme["ground_a"]


def render_preview(rows, theme, max_w, max_h):
    w, h = max(len(r) for r in rows), len(rows)
    s = max(1, min(max_w // w, max_h // h))
    surf = pygame.Surface((w * s, h * s))
    surf.fill(theme["ground_a"])
    for ty, row in enumerate(rows):
        for tx, ch in enumerate(row):
            if ch in _MARK_COLORS:
                if ch in "YZ":
                    surf.fill(_MARK_COLORS[ch], (tx * s, ty * s, s, s))
                continue
            if ch != ".":
                surf.fill(tile_color(ch, theme), (tx * s, ty * s, s, s))
    # σημάδια (εκκινήσεις κ.λπ.) από πάνω, λίγο μεγαλύτερα για να φαίνονται
    for ty, row in enumerate(rows):
        for tx, ch in enumerate(row):
            if ch in _MARK_COLORS and ch not in "YZ":
                pygame.draw.circle(surf, _MARK_COLORS[ch],
                                   (int((tx + 0.5) * s), int((ty + 0.5) * s)), max(2, s))
    return surf
