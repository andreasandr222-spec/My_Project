"""Μικρός συνθεσάιζερ: φτιάχνει τα ηχητικά εφέ και τη μουσική του παιχνιδιού με κώδικα.

Έτσι το παιχνίδι έχει πάντα ήχο, ακόμα κι αν δεν υπάρχουν αρχεία στο assets/sounds/.
Ό,τι φτιάχνεται εδώ είναι πρωτότυπο (απλές κυματομορφές), χωρίς δανεικά δείγματα.

    python synth.py      -> γράφει όλα τα .wav στο assets/sounds/
"""
import array
import math
import os
import random
import wave

RATE = 22050


# ---------------- βασικά ----------------
def _osc(kind, phase):
    p = phase % 1.0
    if kind == "sine":
        return math.sin(2 * math.pi * p)
    if kind == "square":
        return 1.0 if p < 0.5 else -1.0
    if kind == "pulse":
        return 1.0 if p < 0.25 else -1.0
    if kind == "tri":
        return 4 * p - 1 if p < 0.5 else 3 - 4 * p
    if kind == "saw":
        return 2 * p - 1
    return 0.0


def tone(buf, start, dur, f0, f1=None, kind="square", vol=0.3, attack=0.005, release=None,
         curve=1.0, vibrato=0.0, rate=RATE):
    """Προσθέτει έναν τόνο στο buf (λίστα float) από τη θέση start (δευτερόλεπτα)."""
    f1 = f0 if f1 is None else f1
    n = int(dur * rate)
    i0 = int(start * rate)
    need = i0 + n
    if len(buf) < need:
        buf.extend([0.0] * (need - len(buf)))
    release = dur * 0.6 if release is None else release
    rel_start = max(0.0, dur - release)
    phase = 0.0
    rng = random.Random(int(f0 * 1000 + dur * 77))
    noise_val, noise_ctr = 0.0, 0
    for i in range(n):
        t = i / rate
        k = t / dur if dur else 0
        f = f0 + (f1 - f0) * (k ** curve)
        if vibrato:
            f *= 1 + vibrato * math.sin(2 * math.pi * 5.5 * t)
        phase += f / rate
        if kind == "noise":
            # "θόρυβος" με τόνο: αλλάζει τιμή τόσες φορές το δευτερόλεπτο όσο είναι η συχνότητα
            noise_ctr += f
            if noise_ctr >= rate / 2:
                noise_ctr = 0
                noise_val = rng.uniform(-1, 1)
            s = noise_val
        else:
            s = _osc(kind, phase)
        env = min(1.0, t / attack) if attack > 0 else 1.0
        if t > rel_start:
            env *= max(0.0, 1 - (t - rel_start) / max(1e-6, release))
        buf[i0 + i] += s * vol * env
    return buf


def to_bytes(buf, gain=1.0):
    peak = max(1e-6, max(abs(v) for v in buf)) if buf else 1.0
    g = min(gain, 0.95 / peak) if peak * gain > 0.95 else gain
    out = array.array("h", (int(max(-1.0, min(1.0, v * g)) * 32000) for v in buf))
    return out.tobytes()


def write_wav(path, buf, gain=1.0, rate=RATE):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(to_bytes(buf, gain))


NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def freq(name, octave):
    return 440.0 * 2 ** ((NOTE[name] + 12 * (octave + 1) - 69) / 12)


def midi_f(m):
    return 440.0 * 2 ** ((m - 69) / 12)


# ---------------- ηχητικά εφέ ----------------
def _arp(buf, notes, step, kind="square", vol=0.25, start=0.0, length=None):
    for i, m in enumerate(notes):
        tone(buf, start + i * step, length or step * 1.6, midi_f(m), kind=kind, vol=vol)


def sfx(name):
    b = []
    if name == "shoot":
        tone(b, 0, 0.08, 900, 420, "pulse", 0.25)
    elif name == "shoot_heavy":
        tone(b, 0, 0.16, 260, 90, "square", 0.25)
        tone(b, 0, 0.12, 3000, 800, "noise", 0.2)
    elif name == "hit":
        tone(b, 0, 0.06, 4000, 1500, "noise", 0.3)
        tone(b, 0, 0.06, 240, 160, "square", 0.15)
    elif name == "hurt":
        tone(b, 0, 0.14, 420, 140, "saw", 0.3)
    elif name == "super":
        tone(b, 0, 0.38, 260, 1300, "tri", 0.35, curve=0.7)
        tone(b, 0.05, 0.33, 520, 2600, "square", 0.08, curve=0.7)
    elif name == "explode":
        tone(b, 0, 0.5, 1800, 120, "noise", 0.45, release=0.45)
        tone(b, 0, 0.3, 90, 40, "sine", 0.4)
    elif name == "death":
        tone(b, 0, 0.55, 700, 70, "square", 0.25, curve=0.6)
        tone(b, 0.05, 0.4, 2000, 300, "noise", 0.12)
    elif name == "break":
        tone(b, 0, 0.18, 2500, 400, "noise", 0.35)
        tone(b, 0, 0.1, 180, 90, "square", 0.2)
    elif name == "gem":
        tone(b, 0, 0.07, 1318, kind="sine", vol=0.3)
        tone(b, 0.06, 0.12, 1975, kind="sine", vol=0.3)
    elif name == "coin":
        tone(b, 0, 0.06, 1567, kind="square", vol=0.18)
        tone(b, 0.05, 0.16, 2093, kind="square", vol=0.18)
    elif name == "kick":
        tone(b, 0, 0.09, 160, 60, "sine", 0.5)
        tone(b, 0, 0.04, 3000, 1000, "noise", 0.2)
    elif name == "goal":
        _arp(b, [72, 76, 79, 84, 88], 0.07, "square", 0.22)
        tone(b, 0, 0.7, 6000, 800, "noise", 0.12, release=0.6)
    elif name == "win":
        _arp(b, [60, 64, 67, 72], 0.12, "square", 0.22)
        tone(b, 0.5, 0.6, midi_f(76), kind="square", vol=0.22, vibrato=0.01)
        tone(b, 0.5, 0.6, midi_f(72), kind="tri", vol=0.25)
    elif name == "lose":
        _arp(b, [67, 63, 60], 0.18, "tri", 0.3)
        tone(b, 0.54, 0.7, midi_f(55), midi_f(53), kind="tri", vol=0.3)
    elif name == "click":
        tone(b, 0, 0.05, 1200, 1500, "pulse", 0.18)
    elif name == "move":
        tone(b, 0, 0.03, 800, kind="pulse", vol=0.1)
    elif name == "back":
        tone(b, 0, 0.06, 700, 450, "pulse", 0.14)
    elif name == "box":
        tone(b, 0, 0.35, 300, 1500, "noise", 0.2, curve=0.5)
        _arp(b, [72, 79, 84], 0.06, "square", 0.18, start=0.28)
    elif name == "unlock":
        _arp(b, [60, 64, 67, 72, 76, 79], 0.08, "square", 0.2)
        tone(b, 0.48, 0.8, midi_f(84), kind="tri", vol=0.3, vibrato=0.012)
    elif name == "countdown":
        tone(b, 0, 0.12, 880, kind="square", vol=0.2)
    elif name == "error":
        tone(b, 0, 0.18, 180, 160, "square", 0.2)
    return b


SFX_NAMES = ["shoot", "shoot_heavy", "hit", "hurt", "super", "explode", "death", "break", "gem", "coin",
             "kick", "goal", "win", "lose", "click", "move", "back", "box", "unlock", "countdown", "error"]


# ---------------- μουσική ----------------
def _drum(b, t, kind, vol=1.0):
    if kind == "kick":
        tone(b, t, 0.14, 150, 45, "sine", 0.55 * vol)
    elif kind == "snare":
        tone(b, t, 0.13, 5000, 1500, "noise", 0.22 * vol)
        tone(b, t, 0.06, 220, 180, "tri", 0.15 * vol)
    elif kind == "hat":
        tone(b, t, 0.03, 9000, kind="noise", vol=0.07 * vol, release=0.025)


def music(kind):
    """Μια επαναλαμβανόμενη μελωδία (loop). kind: "menu" ή "battle"."""
    rng = random.Random(7 if kind == "menu" else 11)
    if kind == "menu":
        bpm, root = 100, 60                         # C major, χαλαρό
        prog = [(0, "maj"), (9, "min"), (5, "maj"), (7, "maj")] * 2
        scale = [0, 2, 4, 7, 9]
    else:
        bpm, root = 140, 57                         # A minor, γρήγορο
        prog = [(0, "min"), (8, "maj"), (3, "maj"), (10, "maj")] * 4
        scale = [0, 3, 5, 7, 10]
    beat = 60.0 / bpm
    bar = beat * 4
    total = bar * len(prog)
    b = [0.0] * int(total * RATE + RATE)
    # μελωδία: ένα μοτίβο 2 μέτρων που επαναλαμβάνεται με παραλλαγές
    motif = []
    pos = 0.0
    while pos < 8:
        d = rng.choice([0.5, 0.5, 1.0, 1.0, 1.5]) if kind == "menu" else rng.choice([0.5, 0.5, 0.5, 1.0])
        d = min(d, 8 - pos)
        motif.append((pos, d, rng.randrange(len(scale)), rng.random() < 0.15))
        pos += d
    for bi, (deg, q) in enumerate(prog):
        t0 = bi * bar
        chord = [0, 4, 7] if q == "maj" else [0, 3, 7]
        base = root + deg
        # μπάσο
        if kind == "menu":
            tone(b, t0, beat * 1.9, midi_f(base - 24), kind="tri", vol=0.32)
            tone(b, t0 + beat * 2, beat * 1.9, midi_f(base - 24 + 7), kind="tri", vol=0.28)
        else:
            for k in range(8):
                n = base - 24 + (12 if k % 4 == 3 else 0)
                tone(b, t0 + k * beat / 2, beat / 2 * 0.9, midi_f(n), kind="tri", vol=0.34)
        # αρπίσματα συγχορδίας
        step = beat / 2 if kind == "menu" else beat / 4
        for k in range(int(bar / step + 0.5)):
            n = base + chord[k % 3] + (12 if (k // 3) % 2 else 0)
            tone(b, t0 + k * step, step * 0.9, midi_f(n), kind="pulse", vol=0.06 if kind == "menu" else 0.05)
        # μελωδία
        half = (bi % 2) * 4
        for (p, d, sd, rest) in motif:
            if not (half <= p < half + 4) or rest:
                continue
            var = 1 if (bi >= 4 and rng.random() < 0.3) else 0
            n = root + 12 + scale[(sd + var) % len(scale)] + (12 if (sd + var) >= len(scale) else 0)
            # η μελωδία ακολουθεί τη συγχορδία στην αρχή του μέτρου
            if p == half:
                n = base + 12 + chord[sd % 3]
            tone(b, t0 + (p - half) * beat, d * beat * 0.92, midi_f(n), kind="square",
                 vol=0.11, vibrato=0.006, release=d * beat * 0.5)
        # ντραμς
        for k in range(8):
            t = t0 + k * beat / 2
            if kind == "battle":
                if k in (0, 4) or (k == 7 and bi % 2):
                    _drum(b, t, "kick")
                if k in (2, 6):
                    _drum(b, t, "snare")
                _drum(b, t, "hat")
            else:
                if k in (0, 4):
                    _drum(b, t, "kick", 0.5)
                if k % 2 == 1:
                    _drum(b, t, "hat", 0.8)
    # ουρά: ό,τι περισσεύει μετά το τέλος προστίθεται στην αρχή (για καθαρό loop)
    n = int(total * RATE)
    tail = b[n:]
    b = b[:n]
    for i, v in enumerate(tail[:n]):
        b[i] += v
    return b


MUSIC_NAMES = ["music_menu", "music_battle"]


def build_all(folder):
    os.makedirs(folder, exist_ok=True)
    for name in SFX_NAMES:
        write_wav(os.path.join(folder, name + ".wav"), sfx(name), 0.9)
    for name in MUSIC_NAMES:
        write_wav(os.path.join(folder, name + ".wav"), music(name.split("_")[1]), 0.8)


if __name__ == "__main__":
    import time
    t = time.time()
    here = os.path.dirname(os.path.abspath(__file__))
    build_all(os.path.join(here, "assets", "sounds"))
    print(f"OK σε {time.time() - t:.1f}s")
