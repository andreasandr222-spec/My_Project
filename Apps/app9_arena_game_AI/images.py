"""Προαιρετικές εικόνες: αν βάλεις αρχεία PNG στο assets/images/, χρησιμοποιούνται αντί για τα
σχέδια του κώδικα. Αν λείπουν, το παιχνίδι ζωγραφίζει μόνο του (όπως πάντα).

Ονόματα (δες και assets/ΔΙΑΒΑΣΕ_ΜΕ.txt):
  characters/<id>.png      π.χ. characters/ember_scout.png   (ο χαρακτήρας να κοιτάει δεξιά)
  tiles/ground.png, tiles/wall.png, tiles/steel.png, tiles/crate.png, tiles/bush.png, tiles/water.png
  menu_bg.png              φόντο του κεντρικού μενού

Ψάχνει πρώτα σε φάκελο assets/images/ δίπλα στο .exe (για να βάζεις δικές σου χωρίς νέο build)
και μετά μέσα στο παιχνίδι.
"""
import os

import pygame

from paths import resource_path, user_path

_raw = {}
_scaled = {}


def _path(rel):
    for base in (user_path("assets", "images"), resource_path("assets", "images")):
        p = os.path.join(base, *rel.split("/"))
        if os.path.isfile(p):
            return p
    return None


def get(rel):
    """Η εικόνα όπως είναι (ή None αν δεν υπάρχει)."""
    if rel not in _raw:
        img = None
        p = _path(rel)
        if p:
            try:
                img = pygame.image.load(p)
                if pygame.display.get_surface() is not None:
                    img = img.convert_alpha()
            except (pygame.error, FileNotFoundError) as e:
                print(f"[images] {rel}: {e}")
                img = None
        _raw[rel] = img
    return _raw[rel]


def scaled(rel, w, h, flip=False, flash=False):
    """Η εικόνα σε μέγεθος w x h (με cache)."""
    key = (rel, int(w), int(h), flip, flash)
    if key not in _scaled:
        img = get(rel)
        if img is None:
            _scaled[key] = None
        else:
            s = pygame.transform.smoothscale(img, (max(1, int(w)), max(1, int(h))))
            if flip:
                s = pygame.transform.flip(s, True, False)
            if flash:
                s = s.copy()
                s.fill((170, 170, 170), special_flags=pygame.BLEND_RGB_ADD)
            _scaled[key] = s
        if len(_scaled) > 600:
            _scaled.clear()
    return _scaled[key]


def has(rel):
    return get(rel) is not None


def character(cid, r, facing_x=1.0, flash=False):
    """Εικόνα χαρακτήρα για "ακτίνα" r, ή None."""
    if not has(f"characters/{cid}.png"):
        return None
    size = int(r * 2.6)
    return scaled(f"characters/{cid}.png", size, size, flip=facing_x < -0.1, flash=flash)
