"""Ήχοι και μουσική.

Παίζει τα αρχεία του assets/sounds/ (.ogg / .wav / .mp3 με τα ονόματα του synth.SFX_NAMES και
music_menu / music_battle). Μπορείς να βάλεις δικά σου αρχεία με το ίδιο όνομα σε φάκελο
assets/sounds/ δίπλα στο .exe – έχουν προτεραιότητα. Αν λείπει κάποιο, ο synth.py το φτιάχνει
μόνος του (σε δεύτερο νήμα, για να μην κολλάει το παιχνίδι). Αν δεν υπάρχει κάρτα ήχου, σιωπή.
"""
import io
import math
import os
import queue
import threading
import wave

import pygame

from paths import resource_path, user_path
import synth

EXTS = (".ogg", ".wav", ".mp3")
SPATIAL_RANGE = 1100            # πόσο μακριά (pixels) ακούγεται κάτι από το κέντρο της οθόνης
MIN_GAP = 0.045                 # ο ίδιος ήχος όχι πιο συχνά από αυτό (να μη γίνεται χάος)

_ok = False
_sounds = {}
_last = {}
_music_src = {}                 # "menu"/"battle" -> path ή BytesIO
_ready = queue.Queue()
_time = 0.0
_current = None
_want = None
sfx_vol = 0.8
music_vol = 0.5
music_on = True


def _find(name):
    for base in (user_path("assets", "sounds"), resource_path("assets", "sounds")):
        for ext in EXTS:
            p = os.path.join(base, name + ext)
            if os.path.isfile(p):
                return p
    return None


def _wav_bytes(buf, gain):
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(synth.RATE)
        w.writeframes(synth.to_bytes(buf, gain))
    return bio.getvalue()


def _generate(missing_sfx, missing_music):
    for name in missing_sfx:
        _ready.put(("sfx", name, _wav_bytes(synth.sfx(name), 0.9)))
    for kind in missing_music:
        _ready.put(("music", kind, _wav_bytes(synth.music(kind), 0.8)))


def init(prefs):
    global _ok
    apply_prefs(prefs)
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init(44100, -16, 2, 512)
        pygame.mixer.set_num_channels(32)
        _ok = True
    except pygame.error as e:
        print(f"[audio] Χωρίς ήχο: {e}")
        _ok = False
        return
    missing_sfx, missing_music = [], []
    for name in synth.SFX_NAMES:
        p = _find(name)
        try:
            if p:
                _sounds[name] = pygame.mixer.Sound(p)
                continue
        except pygame.error as e:
            print(f"[audio] {p}: {e}")
        missing_sfx.append(name)
    for kind in ("menu", "battle"):
        p = _find("music_" + kind)
        if p:
            _music_src[kind] = p
        else:
            missing_music.append(kind)
    if missing_sfx or missing_music:
        threading.Thread(target=_generate, args=(missing_sfx, missing_music), daemon=True).start()


def apply_prefs(prefs):
    global sfx_vol, music_vol, music_on
    music_on = bool(prefs.get("music", True))
    music_vol = max(0, min(10, int(prefs.get("music_volume", 5)))) / 10
    sfx_vol = max(0, min(10, int(prefs.get("sfx_volume", 7)))) / 10
    if not _ok:
        return
    try:
        pygame.mixer.music.set_volume(music_vol * 0.6)
        if not music_on:
            stop_music()
    except pygame.error:
        pass


def update(dt):
    """Κάθε frame: παραλαβή ήχων που έφτιαξε το δεύτερο νήμα, αλλαγή μουσικής."""
    global _time
    _time += dt
    while True:
        try:
            kind, name, data = _ready.get_nowait()
        except queue.Empty:
            break
        try:
            if kind == "sfx":
                _sounds[name] = pygame.mixer.Sound(file=io.BytesIO(data))
            else:
                _music_src[name] = io.BytesIO(data)
        except pygame.error as e:
            print(f"[audio] {name}: {e}")
    if _ok and music_on and _want and _current != _want:
        _start_music(_want)


# ---------------- εφέ ----------------
def play(name, vol=1.0, pan=0.0):
    if not _ok or vol <= 0.02:
        return
    snd = _sounds.get(name)
    if snd is None:
        return
    if _time - _last.get(name, -1.0) < MIN_GAP:
        return
    _last[name] = _time
    ch = snd.play()
    if ch is not None:
        v = max(0.0, min(1.0, vol * sfx_vol))
        left = v * (1 - max(0.0, pan) * 0.6)
        right = v * (1 + min(0.0, pan) * 0.6)
        ch.set_volume(left, right)


def play_at(name, x, y, game, vol=1.0):
    """Ήχος μέσα στον αγώνα: πιο σιγά όσο πιο μακριά από την κάμερα, αριστερά/δεξιά ανάλογα."""
    from settings import SCREEN_W, SCREEN_H
    log = getattr(game, "sound_log", None)
    if log is not None:                 # LAN host: ο guest θα τον παίξει από τη δική του κάμερα
        log.append((name, round(x), round(y), vol))
    cx, cy = game.cam_x + SCREEN_W / 2, game.cam_y + SCREEN_H / 2
    d = math.hypot(x - cx, y - cy)
    v = vol * max(0.0, 1 - d / SPATIAL_RANGE)
    if v > 0.02:
        play(name, v, max(-1.0, min(1.0, (x - cx) / 700)))


def event(name, game, vol=1.0):
    """Ήχος για όλους (π.χ. γκολ): παίζει εδώ και, στο LAN, και στον άλλο υπολογιστή."""
    log = getattr(game, "sound_log", None)
    if log is not None:
        log.append((name, None, None, vol))
    play(name, vol)


# ---------------- μουσική ----------------
def music(kind):
    """kind: "menu" | "battle" | None. Αλλάζει μόνο αν είναι διαφορετική από την τωρινή."""
    global _want
    _want = kind
    if kind is None:
        stop_music()
    elif _ok and music_on and kind != _current:
        _start_music(kind)


def _start_music(kind):
    global _current
    src = _music_src.get(kind)
    if src is None:
        return                       # ακόμα φτιάχνεται – θα ξαναδοκιμάσει στο update()
    try:
        if isinstance(src, io.BytesIO):
            src.seek(0)
            pygame.mixer.music.load(src, "wav")
        else:
            pygame.mixer.music.load(src)
        pygame.mixer.music.set_volume(music_vol * 0.6)
        pygame.mixer.music.play(-1, fade_ms=800)
        _current = kind
    except pygame.error as e:
        print(f"[audio] μουσική {kind}: {e}")
        _music_src.pop(kind, None)
        _current = kind


def stop_music():
    global _current
    _current = None
    if _ok:
        try:
            pygame.mixer.music.fadeout(400)
        except pygame.error:
            pass


def restart_music():
    """Μετά από αλλαγή ρυθμίσεων (π.χ. ξανάνοιξες τη μουσική)."""
    global _current
    _current = None
    if _want:
        music(_want)
