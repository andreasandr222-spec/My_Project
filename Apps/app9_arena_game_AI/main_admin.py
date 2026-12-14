"""Spark Arena – ADMIN έκδοση: όλοι οι χαρακτήρες, cheats και αλλαγές στα νούμερα.

Τρέξιμο:  python main_admin.py     (ή SparkArenaAdmin.exe)
Η πρόοδος της Admin έκδοσης είναι ξεχωριστή (save_admin.json) – το κανονικό save.json δεν αλλάζει.
Δες το admin.py για λεπτομέρειες.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import admin  # noqa: E402

admin.enable()

import main  # noqa: E402

if __name__ == "__main__":
    main.main()
