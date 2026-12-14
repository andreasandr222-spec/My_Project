"""Ρυθμίσεις του παίκτη (πλήρης οθόνη, θέμα, επιλεγμένος χαρακτήρας).
Αποθηκεύονται στο settings.json δίπλα στο παιχνίδι/.exe, ώστε να μη χάνονται."""
import json

from paths import user_path

PATH = user_path("settings.json")

DEFAULTS = {
    "fullscreen": True,
    "theme": "auto",
    "character": "ember_scout",
    "bot_difficulty": "normal",
    "test_mode": False,
    "music": True,
    "music_volume": 5,     # 0-10
    "sfx_volume": 7,       # 0-10
    "rumble": True,        # δόνηση controller
}


def load():
    data = dict(DEFAULTS)
    try:
        with open(PATH, encoding="utf-8") as f:
            data.update(json.load(f))
    except (OSError, ValueError):
        pass
    return data


def save(data):
    try:
        with open(PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError as e:
        print(f"[prefs] Δεν αποθηκεύτηκαν οι ρυθμίσεις: {e}")
