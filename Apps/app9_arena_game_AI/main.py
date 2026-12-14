"""Spark Arena – σημείο εκκίνησης του παιχνιδιού.

Τρέξιμο:  python main.py   (μέσα από τον φάκελο app9_arena_game_AI)
F11 ή Alt+Enter: πλήρης οθόνη / παράθυρο.
"""
import os
import sys

# ώστε τα imports να δουλεύουν όπως κι αν ξεκινήσει (script, -m, PyInstaller)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pygame  # noqa: E402

from settings import SCREEN_W, SCREEN_H, FPS, TITLE, THEME_KEYS, MODE_ORDER  # noqa: E402
import prefs  # noqa: E402
import savegame  # noqa: E402
import audio  # noqa: E402
import admin  # noqa: E402
from controls import MENU_OK, MENU_BACK  # noqa: E402

_NAV_KEYS = (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_q, pygame.K_e, pygame.K_TAB)


class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(TITLE + (" – ADMIN" if admin.ENABLED else ""))
        self.prefs = prefs.load()
        self.fullscreen = bool(self.prefs.get("fullscreen", True))
        self._create_window()
        pygame.mouse.set_visible(False)      # το παιχνίδι παίζεται χωρίς ποντίκι
        self.clock = pygame.time.Clock()
        self.running = True
        import controls
        self.pads = controls.init()  # controller(s): αυτόματη αναγνώριση
        self.pads.cfg["rumble"] = bool(self.prefs.get("rumble", True))
        audio.init(self.prefs)                          # ήχοι & μουσική (ή σιωπή αν δεν υπάρχει κάρτα ήχου)
        self.show_pad_debug = False
        self.theme = self.prefs.get("theme", "auto")   # "auto" = το θέμα κάθε πίστας
        if admin.ENABLED:
            admin.prepare_save()                        # 1η φορά: όλοι ανοιχτοί, power 11
        self.profile = savegame.load()                  # πρόοδος: χαρακτήρες, τρόπαια, coins...
        self.profile.test_mode = bool(self.prefs.get("test_mode", False))
        self.pending_chars = []                         # νέοι χαρακτήρες για να τους δείξει το μενού
        self._maps = None
        self.lan = None                                 # LanSession όσο είσαι σε LAN
        self.open_main_menu()

    # ---------- πρόοδος ----------
    @property
    def selected_char(self):
        p = self.profile
        return p.selected if p.is_unlocked(p.selected) else p.unlocked[0]

    @selected_char.setter
    def selected_char(self, cid):
        self.profile.selected = cid
        self.save_profile()

    def save_profile(self):
        self.profile.save()

    def queue_unlocks(self, notes):
        """Οι ειδοποιήσεις "character" (π.χ. από credits) εμφανίζονται στο κεντρικό μενού."""
        for kind, val in notes:
            if kind == "character" and val not in self.pending_chars:
                self.pending_chars.append(val)

    def maps(self):
        if self._maps is None:
            from maps import load_all_maps
            self._maps = load_all_maps()
        return self._maps

    def last_map(self):
        """Η πίστα/mode που έπαιξες τελευταία (για το κουμπί ΠΑΙΞΕ)."""
        maps = self.maps()
        path = self.prefs.get("last_map")
        for m in maps:
            if m.path == path:
                return m
        mode = self.prefs.get("last_mode", MODE_ORDER[0])
        return next((m for m in maps if m.mode == mode), maps[0] if maps else None)

    # ---------- παράθυρο ----------
    def _create_window(self):
        # SCALED: το παιχνίδι σχεδιάζεται σε 1280x720 και μεγεθύνεται ώστε να γεμίζει την οθόνη
        flags = pygame.SCALED | (pygame.FULLSCREEN if self.fullscreen else pygame.RESIZABLE)
        try:
            self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags, vsync=1)
        except pygame.error:
            self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), flags)

    def toggle_fullscreen(self):
        want = not self.fullscreen
        try:
            win = pygame.Window.from_display_module()
            if want:
                win.set_fullscreen(desktop=True)
            else:
                win.set_windowed()
                win.resizable = True
                win.size = (SCREEN_W, SCREEN_H)
                win.position = pygame.WINDOWPOS_CENTERED
        except (pygame.error, AttributeError, TypeError):
            try:
                pygame.display.toggle_fullscreen()
            except pygame.error as e:
                print(f"[display] Δεν άλλαξε η πλήρης οθόνη: {e}")
                return
        self.fullscreen = want
        self.save_prefs()

    def save_prefs(self):
        self.prefs.update(fullscreen=self.fullscreen, theme=self.theme,
                          test_mode=self.profile.test_mode)
        prefs.save(self.prefs)

    # ---------- σκηνές ----------
    def open_main_menu(self):
        if self.lan is not None:          # έφυγες από το LAN: κλείσε τη σύνδεση
            self.lan.close()
        from menu import MainMenuScene
        self.scene = MainMenuScene(self)

    def open_map_select(self, selected=None):
        from mapselect import MapSelectScene
        self.scene = MapSelectScene(self, selected or self.last_map())

    def open_shop(self):
        from shop import ShopScene
        self.scene = ShopScene(self)

    def open_trophy_road(self):
        from trophyroad import TrophyRoadScene
        self.scene = TrophyRoadScene(self)

    def open_lan_host(self):
        from lan import LanSession, LobbyScene
        if self.lan:
            self.lan.close()
        self.lan = LanSession(self, "host")
        self.scene = LobbyScene(self, self.lan)

    def open_lan_join(self):
        from lan import LanSession, JoinScene
        if self.lan:
            self.lan.close()
        self.lan = LanSession(self, "guest")
        self.scene = JoinScene(self, self.lan)

    def open_admin(self):
        self.scene = admin.AdminScene(self)

    def open_editor(self):
        from editor import EditorHomeScene
        self.scene = EditorHomeScene(self)

    def open_help(self, back=None):
        from settingsmenu import HelpScene
        self.scene = HelpScene(self, back or self.open_settings)

    def open_settings(self):
        from settingsmenu import SettingsScene
        self.scene = SettingsScene(self)

    def show_rewards(self, items, then, box=None, title=None):
        from rewards import RewardScene
        self.scene = RewardScene(self, items, then, box, title)

    def play_last(self):
        m = self.last_map()
        if m:
            self.start_match(m, self.prefs.get("last_mode") if self.prefs.get("last_map") == m.path else None)

    def start_match(self, map_info, mode=None):
        """Παιχνίδι μόνος με bots (οι κενές θέσεις γεμίζουν με bots)."""
        from match import solo_config
        mode = mode or map_info.mode
        self.prefs.update(last_map=map_info.path, last_mode=mode)
        self.save_prefs()
        cid = self.selected_char
        cfg = solo_config(mode, map_info, cid, my_name=self.profile.name,
                          difficulty=self.prefs.get("bot_difficulty", "normal"),
                          power=self.profile.power_of(cid))
        self.start_config(cfg)

    def start_config(self, config):
        """Ξεκινάει αγώνα από MatchConfig (μόνος ή LAN)."""
        from game import GameScene
        self.scene = GameScene(self, config)

    def open_char_select(self, back=None):
        """back: συνάρτηση για επιστροφή (προεπιλογή: κεντρικό μενού)."""
        from charselect import CharSelectScene
        self.scene = CharSelectScene(self, back or self.open_main_menu)

    def select_character(self, char_id):
        if self.profile.is_unlocked(char_id):
            self.selected_char = char_id

    # ---------- θέμα χρωμάτων ----------
    def theme_for(self, map_info):
        return map_info.theme if self.theme == "auto" else self.theme

    def cycle_theme(self, step):
        options = ["auto"] + THEME_KEYS
        i = options.index(self.theme) if self.theme in options else 0
        self.theme = options[(i + step) % len(options)]
        self.save_prefs()

    def quit(self):
        self.running = False

    def step(self, events, dt):
        """Ένα frame: γεγονότα -> ενημέρωση -> σχεδίαση."""
        for e in events:
            if e.type == pygame.QUIT:
                self.running = False
            elif e.type == pygame.KEYDOWN and e.key == pygame.K_F1:
                self.show_pad_debug = not self.show_pad_debug
            elif e.type == pygame.KEYDOWN and (e.key == pygame.K_F11 or (
                    e.key == pygame.K_RETURN and e.mod & pygame.KMOD_ALT)):
                self.toggle_fullscreen()
            elif e.type in _JOY_EVENTS:
                for ve in self.pads.handle_event(e):
                    self.dispatch(ve)
            else:
                self.dispatch(e)
        for ve in self.pads.update(dt):
            self.dispatch(ve)
        self.scene.update(dt)
        if self.lan is not None:
            self.lan.poll(dt)
        audio.update(dt)
        audio.music("battle" if type(self.scene).__name__ == "GameScene" else "menu")
        self.scene.draw(self.screen)
        self.pads.draw_toast(self.screen)
        if self.show_pad_debug:
            self.pads.draw_debug(self.screen)

    def dispatch(self, e):
        """Δίνει το γεγονός στη σκηνή – και στα μενού παίζει ήχο πλοήγησης/επιλογής."""
        if e.type == pygame.KEYDOWN and getattr(self.scene, "ui_sounds", True):
            if e.key in MENU_OK:
                audio.play("click")
            elif e.key in MENU_BACK:
                audio.play("back")
            elif e.key in _NAV_KEYS:
                audio.play("move", 0.7)
        self.scene.handle_event(e)

    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            self.step(pygame.event.get(), dt)
            pygame.display.flip()
        if self.lan is not None:
            self.lan.close()
        pygame.quit()


_JOY_EVENTS = (pygame.JOYDEVICEADDED, pygame.JOYDEVICEREMOVED, pygame.JOYBUTTONDOWN,
               pygame.JOYBUTTONUP, pygame.JOYAXISMOTION, pygame.JOYHATMOTION,
               pygame.JOYBALLMOTION, pygame.CONTROLLERDEVICEADDED,
               pygame.CONTROLLERDEVICEREMOVED, pygame.CONTROLLERDEVICEREMAPPED,
               pygame.CONTROLLERBUTTONDOWN, pygame.CONTROLLERBUTTONUP,
               pygame.CONTROLLERAXISMOTION, pygame.CONTROLLERTOUCHPADDOWN,
               pygame.CONTROLLERTOUCHPADMOTION, pygame.CONTROLLERTOUCHPADUP,
               pygame.CONTROLLERSENSORUPDATE)


def _smoke_test(log_path):
    """Γρήγορος έλεγχος του .exe (χωρίς παράθυρο): SPARK_ARENA_SMOKE=<αρχείο log> SparkArena.exe"""
    import traceback
    lines = []
    try:
        import maps
        import controls
        tmp = os.path.dirname(os.path.abspath(log_path))
        prefs.PATH = os.path.join(tmp, "smoke_settings.json")
        savegame.PATH = os.path.join(tmp, "smoke_save.json")
        maps.CUSTOM_DIR = os.path.join(tmp, "smoke_my_maps")
        controls.CONFIG_PATH = os.path.join(tmp, "smoke_controller.json")
        if admin.ENABLED:
            savegame.PATH = os.path.join(tmp, "smoke_save_admin.json")
            admin.PATH = os.path.join(tmp, "smoke_admin.json")
            for p in (savegame.PATH, admin.PATH):
                if os.path.exists(p):
                    os.remove(p)
            admin.load()
        app = App()
        import characters
        lines.append(f"frozen={getattr(sys, 'frozen', False)} meipass={getattr(sys, '_MEIPASS', None)}")
        lines.append(f"maps={len(app.maps())} characters={len(characters.CHARACTERS)}")
        lines.append(f"audio ok={audio._ok} sounds={len(audio._sounds)} music={sorted(audio._music_src)}")
        for _ in range(30):
            app.step([], 1 / 60)
        for m in app.maps()[:15:3]:
            app.start_match(m)
            for _ in range(240):
                app.step([], 1 / 60)
        for opener in (app.open_editor, app.open_settings, app.open_shop, app.open_trophy_road,
                       app.open_char_select, app.open_map_select, app.open_main_menu):
            opener()
            for _ in range(10):
                app.step([], 1 / 60)
        if admin.ENABLED:
            lines.append(f"admin: unlocked={len(app.profile.unlocked)} coins={app.profile.coins}")
            app.open_admin()
            for k in (pygame.K_DOWN,) * 25 + (pygame.K_RIGHT, pygame.K_UP, pygame.K_RETURN):
                app.step([pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="")], 1 / 60)
            for k in (pygame.K_e, pygame.K_RIGHT, pygame.K_DOWN, pygame.K_RIGHT, pygame.K_ESCAPE):
                app.step([pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="")], 1 / 60)
            admin.data.update(god=True, super_full=True, dmg=10)
            app.start_match(app.maps()[0])
            for _ in range(300):
                app.step([], 1 / 60)
            lines.append(f"admin match: hp={app.scene.player.hp}/{app.scene.player.max_hp} "
                         f"super={app.scene.player.super_charge} cheats={admin.active_labels()}")
        from lan import encode_snapshot, version_tag
        lines.append(f"lan version={version_tag()}")
        lines.append("OK")
    except Exception:
        lines.append(traceback.format_exc())
    with open(log_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    smoke = os.environ.get("SPARK_ARENA_SMOKE")
    if smoke:
        _smoke_test(smoke)
        return
    App().run()


if __name__ == "__main__":
    main()
