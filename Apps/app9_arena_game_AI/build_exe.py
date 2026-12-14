"""Φτιάχνει το SparkArena.exe (ένα αρχείο, χωρίς μαύρο παράθυρο) με PyInstaller.

Τρέξιμο (μέσα από αυτόν τον φάκελο):
    pip install pyinstaller        (μία φορά)
    python build_exe.py

Αποτέλεσμα: dist/SparkArena.exe, dist/SparkArenaAdmin.exe (+ dist/ΔΙΑΒΑΣΕ_ΜΕ.txt)
    python build_exe.py normal   -> μόνο το κανονικό
    python build_exe.py admin    -> μόνο το Admin

Μέσα στο .exe μπαίνουν: characters.json, maps/, assets/ (ήχοι, μουσική, README).
Δίπλα στο .exe δημιουργούνται όταν παίζεις: save.json, settings.json, controller.json, my_maps/.
"""
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "SparkArena"


def make_icon(path, ring=(255, 210, 70)):
    """Εικονίδιο από τον Ember Scout (σχεδιασμένο από τον κώδικα) – αρχείο .ico με PNG μέσα."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    sys.path.insert(0, HERE)
    import pygame
    pygame.init()
    pygame.display.set_mode((1, 1))
    from art import draw_figure
    from characters import get_character
    surf = pygame.Surface((256, 256), pygame.SRCALPHA)
    pygame.draw.circle(surf, (40, 52, 110), (128, 128), 124)
    pygame.draw.circle(surf, ring, (128, 128), 124, 10)
    draw_figure(surf, 128, 134, 72, get_character("ember_scout"), (0.8, 0.3), t=0.0)
    png = os.path.splitext(path)[0] + ".png"
    pygame.image.save(surf, png)
    with open(png, "rb") as f:
        data = f.read()
    # ICO: κεφαλίδα + 1 εικόνα (256x256 -> γράφεται 0,0) που είναι PNG
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(data), 6 + 16)
    with open(path, "wb") as f:
        f.write(header + entry + data)
    pygame.quit()


README = """SPARK ARENA
===========

Παίζεις με διπλό κλικ στο SparkArena.exe.

ΑΡΧΕΙΑ ΠΟΥ ΦΤΙΑΧΝΕΙ ΔΙΠΛΑ ΣΤΟ .EXE (μην τα σβήσεις αν θες να κρατήσεις την πρόοδο):
  save.json         η πρόοδός σου (χαρακτήρες, τρόπαια, coins, gems, credits)
  settings.json     οι ρυθμίσεις σου
  controller.json   τα κουμπιά του controller (σβήσ' το για τις αρχικές ρυθμίσεις)
  my_maps/          οι πίστες που φτιάχνεις στον Επεξεργαστή πιστών

Αν μετακινήσεις το παιχνίδι, μετακίνησε και αυτά τα αρχεία μαζί.

ΧΕΙΡΙΣΜΟΣ: Ρυθμίσεις -> «Χειρισμός» (πληκτρολόγιο και PS5 controller).
  F11: πλήρης οθόνη / παράθυρο.

LAN (δύο υπολογιστές στο ίδιο Wi-Fi):
  1. Βάλε το SparkArena.exe και στους δύο υπολογιστές (ΙΔΙΑ έκδοση).
  2. Υπολογιστής 1: Κεντρικό μενού -> LAN: Host. Αν τα Windows ρωτήσουν για το Firewall,
     πάτα «Να επιτρέπεται» (Allow access).
  3. Υπολογιστής 2: Κεντρικό μενού -> LAN: Join. Ο host εμφανίζεται μόνος του· αν όχι,
     «Γράψε IP με το χέρι» και γράψε την IP που δείχνει ο host.
  4. Ο host διαλέγει mode, πίστα, ομάδες και πατάει ΕΝΑΡΞΗ ΑΓΩΝΑ.

ADMIN ΕΚΔΟΣΗ (SparkArenaAdmin.exe):
  Όλοι οι χαρακτήρες ανοιχτοί, power 11, πολλά coins/gems. Κουμπί «ADMIN» στο κεντρικό μενού:
  αλλάζεις coins, gems, credits, τρόπαια, power, cheats (αθάνατος, super γεμάτο, άπειρες σφαίρες,
  ζημιά, ταχύτητα, bots) και τα νούμερα κάθε χαρακτήρα.
  Έχει ΔΙΚΗ ΤΗΣ πρόοδο (save_admin.json) – η κανονική πρόοδος (save.json) δεν αλλάζει.
  Cheats και αλλαγές χαρακτήρων: admin.json (σβήσ' το για να γυρίσουν όλα στα αρχικά).
  Στο LAN τα cheats δεν λειτουργούν.

ΔΙΚΕΣ ΣΟΥ ΕΙΚΟΝΕΣ/ΗΧΟΙ (προαιρετικά): φτιάξε φάκελο assets/ δίπλα στο .exe.
  Δες τα ονόματα των αρχείων στο assets/README.txt του κώδικα.
"""


def main():
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("Λείπει το PyInstaller. Τρέξε πρώτα:  pip install pyinstaller")
        sys.exit(1)
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    dist = os.path.join(HERE, "dist")
    if which in ("both", "normal"):
        build_one(NAME, "main.py", (255, 210, 70), dist)
    if which in ("both", "admin"):
        build_one(NAME + "Admin", "main_admin.py", (255, 70, 70), dist)
    with open(os.path.join(dist, "ΔΙΑΒΑΣΕ_ΜΕ.txt"), "w", encoding="utf-8") as f:
        f.write(README)
    shutil.rmtree(os.path.join(HERE, "build"), ignore_errors=True)


def build_one(name, entry, ring, dist):
    build = os.path.join(HERE, "build", name)
    os.makedirs(build, exist_ok=True)
    ico = os.path.join(build, "icon.ico")
    make_icon(ico, ring)
    sep = os.pathsep
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
            "--name", name, "--icon", ico,
            "--distpath", dist, "--workpath", build, "--specpath", build,
            "--paths", HERE,
            "--add-data", f"{os.path.join(HERE, 'characters.json')}{sep}.",
            "--add-data", f"{os.path.join(HERE, 'maps')}{sep}maps",
            "--add-data", f"{os.path.join(HERE, 'assets')}{sep}assets",
            os.path.join(HERE, entry)]
    print("Τρέχω:", " ".join(args))
    r = subprocess.run(args, cwd=HERE)
    if r.returncode != 0:
        print("Το build απέτυχε.")
        sys.exit(r.returncode)
    exe = os.path.join(dist, name + ".exe")
    print(f"\nΈτοιμο: {exe}  ({os.path.getsize(exe) / 1e6:.1f} MB)")


if __name__ == "__main__":
    if "--clean-only" in sys.argv:
        shutil.rmtree(os.path.join(HERE, "build"), ignore_errors=True)
    else:
        main()
