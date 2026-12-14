"""Διαδρομές αρχείων – συμβατές με PyInstaller --onefile.

resource_path(): αρχεία που "πακετάρονται" μέσα στο .exe (assets, έτοιμες πίστες).
user_path():     αρχεία του χρήστη (save.json, δικές του πίστες) – δίπλα στο .exe,
                 ώστε να μη χάνονται όταν κλείνει το παιχνίδι.
"""
import os
import sys

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))


def resource_path(*parts):
    base = getattr(sys, "_MEIPASS", _PACKAGE_DIR)
    return os.path.join(base, *parts)


def user_path(*parts):
    if getattr(sys, "frozen", False):
        base = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base = _PACKAGE_DIR
    return os.path.join(base, *parts)
