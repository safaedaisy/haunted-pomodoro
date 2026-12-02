"""
POMODORO MAUDIT - widget de bureau (PySide6) - édition SORCIÈRE

Installation :   py -m pip install PySide6
Lancement    :   py pomodoro_maudit_qt.py

Dossier attendu à côté du script :
    assets/sorciere.png          la planche 2 x 5 des 10 images (fond transparent).
                                 N'importe quel nom contenant « sorci » ou « tamorphose »
                                 convient (ex. Métamorphose_d_une_sorcière_en_démon.png).
    assets/*.ttf                 (facultatif : une police personnalisée)
    assets/sounds/<nom>.wav      (facultatif : remplace un son généré, voir SONS ci-dessous)

Aucune bibliothèque supplémentaire : la planche est découpée directement par Qt.

SONS (générés automatiquement au premier lancement, puis mis en cache dans
assets/sounds/generated_v2/ ; la toute première fois, compter quelques secondes) :
    start        début du Pomodoro : boîte à musique désaccordée + rire lointain
    wind         pendant le Pomodoro : vent lent et creux
    whisper      pendant le Pomodoro : murmures lointains
    chains       pendant le Pomodoro : chaînes étouffées
    laugh_a      pendant le Pomodoro : rire grave et lointain
    laugh_b      pendant le Pomodoro : rire étouffé (autre voix)
    end_focus    fin du Pomodoro : glas + rire démoniaque murmuré + plainte (sans cri)
    break_end    fin d'une pause : glas sourd et dissonant
Pour utiliser tes propres sons, dépose simplement un fichier .wav du même nom dans
assets/sounds/ (ex. assets/sounds/end_focus.wav) : il sera prioritaire.

Raccourcis : Espace = démarrer/pause, R = réinitialiser, Échap = quitter.
Les boutons apparaissent quand la souris survole le widget.
Glisser n'importe où sur le widget pour le déplacer.
"""

import array
import math
import os
import random
import sys
import threading
import time
import wave

try:
    import winsound  # Windows uniquement (repli si QtMultimedia est absent)
except ImportError:  # pragma: no cover
    winsound = None

from PySide6.QtCore import (
    QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSettings, Qt, QTimer, QUrl
)
from PySide6.QtGui import (
    QAction, QBrush, QColor, QFont, QFontDatabase, QFontMetricsF, QGuiApplication,
    QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
)
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
    QGraphicsOpacityEffect, QHBoxLayout, QLineEdit, QMenu, QPushButton, QSpinBox,
    QSystemTrayIcon, QWidget
)

try:
    from PySide6.QtMultimedia import QSoundEffect
except Exception:  # pragma: no cover
    QSoundEffect = None

# =========================================================
# CONFIGURATION
# =========================================================

WIDTH, HEIGHT = 340, 610
BOX_W, BOX_H = 290, 380              # zone dans laquelle la sorcière est affichée
CHAR_CENTER = (WIDTH / 2, 292)
FPS_INTERVAL_MS = 16

DEFAULT_FOCUS = 25
DEFAULT_SHORT = 5
DEFAULT_LONG = 15
SESSIONS_BEFORE_LONG = 4

FAST_FACTOR = 30.0
TOAST_DURATION = 4.5
FINAL_TOAST_DURATION = 7.0
FINAL_HOLD = 6.0                     # secondes pendant lesquelles le démon reste affiché à la fin

COLOR_TEXT = QColor(255, 242, 224)
COLOR_ORANGE = QColor(255, 157, 61)
COLOR_PANEL = QColor(24, 15, 26)
COLOR_BORDER = QColor(150, 70, 200)
COLOR_BREAK = QColor(110, 190, 140)
COLOR_ACCENT = QColor(190, 110, 255)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(SCRIPT_DIR, "assets")
SOUNDS_DIR = os.path.join(ASSETS_DIR, "sounds")
GENERATED_DIR = os.path.join(SOUNDS_DIR, "generated_v2")

# Découpe de la planche : 5 colonnes x 2 lignes ; la séparation des deux lignes
# se situe à 508/1024 de la hauteur dans l'image fournie.
SHEET_COLS = 5
ROW_SPLIT = 508 / 1024

STAGE_NAMES = [
    "Sorcière charmeuse",
    "Sourire en coin",
    "Regard violet",
    "Ombres envoûtantes",
    "Griffes et crocs",
    "Fureur grandissante",
    "Chair en lambeaux",
    "Spectre squelettique",
    "Démone",
    "Démon des ténèbres",
]

# Les 10 messages de la sorcière (0 %, 10 %, ... 80 % puis 100 %)
WITCH_MESSAGES = [
    "Héhé… Alors, prêt à travailler avec moi ?",
    "Je commence à m'impatienter… Ne me déçois pas !",
    "Je te vois… Même quand tu essaies de te distraire.",
    "Les ombres grandissent… Et ma patience diminue.",
    "HAHAHA ! Tu crois pouvoir m'échapper ? Continue !",
    "La moitié du chemin… Ne me force pas à sortir mes griffes !",
    "Ton temps m'appartient désormais… TRAVAILLE !",
    "Je sens ta fatigue… Mais je ne te laisserai PAS abandonner !",
    "ENCORE UN PEU… OU TU DEVIENDRAS MA PROCHAINE VICTIME !",
    "MOUHAHAHAHA ! LE TEMPS EST ÉCOULÉ ! TU M'AS SURVÉCU !",
]

# Sons d'ambiance pendant la session : (nom, volume, poids du tirage au sort)
AMBIENT_SOUNDS = [
    ("wind", 0.35, 3.0),
    ("whisper", 0.45, 3.0),
    ("chains", 0.35, 2.0),
    ("laugh_a", 0.30, 1.5),
    ("laugh_b", 0.30, 1.5),
]

VALID_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def _enum_int(f):
    return int(getattr(f, "value", f))


TEXT_FLAGS = _enum_int(Qt.TextFlag.TextWordWrap) | _enum_int(Qt.AlignmentFlag.AlignLeft) | _enum_int(
    Qt.AlignmentFlag.AlignTop
)


def get_stage(progress: float) -> int:
    progress = max(0.0, min(1.0, progress))
    return min(9, int(progress * 10))


# =========================================================
# SYNTHÈSE SONORE (aucun fichier audio nécessaire)
# =========================================================

RATE = 22050


def _n(sec):
    return int(RATE * sec)


def _mix(*layers):
    """layers : (échantillons, décalage en s, gain)."""
    total = max(int(off * RATE) + len(s) for s, off, _g in layers)
    out = [0.0] * total
    for s, off, g in layers:
        o = int(off * RATE)
        for i, v in enumerate(s):
            out[o + i] += v * g
    return out


def _norm(x, peak=0.9):
    m = max(max(x), -min(x)) or 1.0
    k = peak / m
    return [v * k for v in x]


def _drive(x, k):
    """Saturation douce (voix démoniaque, cri)."""
    d = math.tanh(k)
    return [math.tanh(k * v) / d for v in x]


def _fade(x, fin, fout):
    n = len(x)
    a, b = max(1, _n(fin)), max(1, _n(fout))
    out = list(x)
    for i in range(min(a, n)):
        out[i] *= i / a
    for i in range(min(b, n)):
        out[n - 1 - i] *= i / b
    return out


def _resonator(x, freq, bw, gain=1.0):
    """Filtre résonant à 2 pôles (formant), gain ~1 à la fréquence centrale."""
    w0 = 2 * math.pi * freq / RATE
    r = math.exp(-math.pi * bw / RATE)
    a1 = -2 * r * math.cos(w0)
    a2 = r * r
    g = gain * 2 * (1 - r) * math.sin(w0)
    y1 = y2 = 0.0
    out = []
    for v in x:
        y = g * v - a1 * y1 - a2 * y2
        out.append(y)
        y2, y1 = y1, y
    return out


def _formants(x, formants):
    out = [0.0] * len(x)
    for f, bw, g in formants:
        for i, v in enumerate(_resonator(x, f, bw, g)):
            out[i] += v
    return out


def _reverb(x, mix=0.25, delays=(0.037, 0.053, 0.079), fb=0.45, tail=1.0):
    n = len(x) + _n(tail)
    dry = list(x) + [0.0] * (n - len(x))
    wet = [0.0] * n
    for d in delays:
        D = _n(d)
        buf = [0.0] * n
        for i in range(n):
            buf[i] = dry[i] + (fb * buf[i - D] if i >= D else 0.0)
        for i in range(n):
            wet[i] += buf[i]
    k = mix / len(delays)
    return [dry[i] + wet[i] * k for i in range(n)]


def _laugh(rng, syllables, f_start, f_end, syl_dur, gap, formants,
           breath=0.2, amp_end=1.0, fall=0.18):
    """Rire : suite de syllabes « ha » (source glottique + formants)."""
    src = []
    for k in range(syllables):
        frac = k / max(1, syllables - 1)
        base = f_start + (f_end - f_start) * frac
        amp = 1.0 + (amp_end - 1.0) * frac
        n = _n(syl_dur)
        ph = 0.0
        for i in range(n):
            u = i / n
            f = base * (1.0 + fall * (0.5 - u))
            ph = (ph + f / RATE) % 1.0
            env = min(1.0, u / 0.08) * (1.0 - u) ** 1.3 * amp
            src.append(((2 * ph - 1) + rng.uniform(-1, 1) * breath) * env)
        src.extend([0.0] * _n(gap))
    return _norm(_formants(src, formants), 0.9)


def _scream(rng, dur, f_lo, f_hi):
    """Cri : hauteur qui monte vite, vibrato, jitter, rugosité, bruit."""
    n = _n(dur)
    ph = 0.0
    jit = 1.0
    src = []
    for i in range(n):
        u = i / n
        t = i / RATE
        if i % 100 == 0:
            jit = 1.0 + 0.04 * rng.uniform(-1, 1)
        c = min(1.0, u / 0.25) ** 0.6 * (1.0 - 0.35 * max(0.0, (u - 0.7) / 0.3))
        f = (f_lo + (f_hi - f_lo) * c) * (1.0 + 0.025 * math.sin(2 * math.pi * 6.5 * t)) * jit
        ph = (ph + f / RATE) % 1.0
        env = min(1.0, u / 0.04) * min(1.0, (1.0 - u) / 0.15)
        rough = 1.0 + 0.5 * math.sin(2 * math.pi * 70 * t)
        src.append(((2 * ph - 1) * rough + 0.25 * rng.uniform(-1, 1)) * env)
    return _norm(_formants(src, [(900, 150, 1.0), (1500, 180, 0.8), (2900, 250, 0.6), (4200, 300, 0.3)]), 0.9)


def _bell(freq, dur, partials=((1.0, 1.0, 4.0), (2.76, 0.45, 6.5), (5.4, 0.2, 9.0))):
    out = []
    for i in range(_n(dur)):
        t = i / RATE
        v = 0.0
        for r, a, d in partials:
            v += a * math.sin(2 * math.pi * freq * r * t) * math.exp(-d * t)
        out.append(v * min(1.0, i / 80))
    return out


def _boom(rng, dur):
    """Impact grave : sinus qui chute + éclat de bruit."""
    ph = 0.0
    ny = 0.0
    out = []
    for i in range(_n(dur)):
        t = i / RATE
        ph += 2 * math.pi * (32 + 90 * math.exp(-7 * t)) / RATE
        ny += 0.08 * (rng.uniform(-1, 1) - ny)
        out.append(math.sin(ph) * math.exp(-1.8 * t) + ny * math.exp(-9 * t) * 3.0)
    return _norm(out, 0.9)


def _drone(dur):
    """Nappe grave dissonante (seconde mineure) qui s'éteint."""
    freqs = (82.4, 87.3, 123.5, 164.8)
    phases = [0.0] * len(freqs)
    y = 0.0
    out = []
    for i in range(_n(dur)):
        t = i / RATE
        s = 0.0
        for k, f in enumerate(freqs):
            phases[k] = (phases[k] + f / RATE) % 1.0
            s += 2 * phases[k] - 1
        y += 0.06 * (s - y)
        out.append(y * (1 - math.exp(-t * 8)) * math.exp(-1.1 * t))
    return _norm(out, 0.9)


def _lowpass(x, a=0.1):
    """Filtre passe-bas à un pôle : adoucit, éloigne le son (a petit = plus sourd)."""
    y = 0.0
    out = []
    for v in x:
        y += a * (v - y)
        out.append(y)
    return out


def _soft(x, a=0.15, fin=0.15, fout=0.5):
    """Voile le son : passe-bas + fondu entrant/sortant lents."""
    return _fade(_lowpass(x, a), fin, fout)


def _wail(dur, f0, f1, f2=None):
    """Plainte fantomatique très douce : deux sinus quasi identiques (battement lent)."""
    f2 = f2 if f2 is not None else f1 * 1.03
    ph1 = ph2 = 0.0
    out = []
    n = _n(dur)
    for i in range(n):
        u = i / n
        t = i / RATE
        vib = 1.0 + 0.012 * math.sin(2 * math.pi * 4.2 * t)
        ph1 += 2 * math.pi * (f0 + (f1 - f0) * u) * vib / RATE
        ph2 += 2 * math.pi * (f0 * 1.03 + (f2 - f0 * 1.03) * u) * vib / RATE
        env = math.sin(math.pi * u) ** 2
        out.append((math.sin(ph1) + 0.8 * math.sin(ph2)) * env)
    return out


WITCH_FORMANTS = [(700, 110, 1.0), (1500, 150, 0.5), (2600, 200, 0.3)]
WITCH_FORMANTS_LOW = [(600, 110, 1.0), (1200, 150, 0.6), (2400, 200, 0.3)]
DEMON_FORMANTS = [(600, 120, 1.0), (900, 160, 0.8), (2200, 250, 0.3)]

# Boîte à musique : partiels inharmoniques, décroissance lente
_MUSICBOX = ((1.0, 1.0, 2.2), (2.76, 0.30, 4.0), (5.4, 0.12, 6.5))


def build_start(rng):
    """Boîte à musique désaccordée (mi - sol - mi bémol) + rire lointain étouffé."""
    layers = []
    for k, f in enumerate((329.6, 392.0, 311.1, 246.9)):
        layers.append((_bell(f, 2.0, _MUSICBOX), 0.55 * k, 0.5))
    layers.append((_drone(3.5), 0.0, 0.25))
    laugh = _laugh(rng, 3, 250, 205, 0.22, 0.20, WITCH_FORMANTS_LOW,
                   breath=0.5, amp_end=0.4, fall=0.10)
    layers.append((_soft(_norm(laugh), 0.16), 2.3, 0.22))
    return _norm(_reverb(_mix(*layers), 0.38, tail=1.8), 0.5)


def build_whisper(rng):
    """Murmures lents, lointains, avec écho fantomatique."""
    dur = 4.5
    n = _n(dur)
    env = [0.0] * n
    t = 0.4
    while t < dur - 0.6:
        d = rng.uniform(0.35, 0.7)
        a = rng.uniform(0.4, 0.9)
        s, L = _n(t), _n(d)
        for i in range(L):
            if s + i < n:
                env[s + i] = max(env[s + i], a * math.sin(math.pi * i / L) ** 2)
        t += d + rng.uniform(0.15, 0.5)
    vowels = [(300, 2300), (400, 1000), (700, 1200), (500, 1700), (300, 800)]
    out = [0.0] * n
    seg = n // 4
    for k in range(4):
        a, b = k * seg, (n if k == 3 else (k + 1) * seg)
        noise = [rng.uniform(-1, 1) * env[i] for i in range(a, b)]
        f1, f2 = rng.choice(vowels)
        part = _formants(noise, [(f1, 150, 0.6), (f2, 250, 1.0), (2800, 900, 0.25)])
        for i, v in enumerate(part):
            out[a + i] = v
    out = _lowpass(out, 0.45)
    out = _mix((out, 0.0, 1.0),
               ([0.0] * _n(0.19) + out, 0.0, 0.45),
               ([0.0] * _n(0.41) + out, 0.0, 0.25))
    return _norm(_reverb(_fade(out, 0.5, 1.0), 0.4, tail=1.5), 0.45)


def build_wind(rng):
    """Vent lent et grave, avec un souffle creux aux frontières de l'audible."""
    n = _n(6.0)
    y = 0.0
    raw = []
    low = []
    for i in range(n):
        t = i / RATE
        a = 0.008 + 0.03 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.22 * t + 1.0)) \
            + 0.01 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.6 * t))
        r = rng.uniform(-1, 1)
        raw.append(r)
        y += a * (r - y)
        low.append(y)
    whistle = _resonator(raw, 420, 60, 1.0)
    out = []
    for i in range(n):
        t = i / RATE
        swell = (0.5 + 0.5 * math.sin(2 * math.pi * 0.18 * t - 1.2)) ** 1.5 * 0.7 + 0.3
        hum = 0.05 * (math.sin(2 * math.pi * 110.0 * t) + math.sin(2 * math.pi * 116.5 * t))  # battement
        out.append((low[i] * 7.0 + whistle[i] * 0.22 * (0.5 + 0.5 * math.sin(2 * math.pi * 0.17 * t)) + hum) * swell)
    return _norm(_fade(out, 1.8, 2.2), 0.5)


def _clink(rng, dur=0.6):
    """Maillon de chaîne lointain : plus grave et plus sourd que l'original."""
    base = rng.uniform(900, 1500)
    parts = [(1.0, 1.0, 6), (1.51, 0.6, 8), (2.33, 0.4, 10), (3.1, 0.25, 13)]
    out = []
    for i in range(_n(dur)):
        t = i / RATE
        v = 0.0
        for r, a, d in parts:
            v += a * math.sin(2 * math.pi * base * r * t) * math.exp(-d * t)
        v += rng.uniform(-1, 1) * math.exp(-t * 90) * 0.6
        out.append(v)
    return out


def build_chains(rng):
    """Quelques maillons qui glissent au loin, étouffés et réverbérés."""
    layers = []
    t = 0.0
    for k in range(rng.randint(3, 5)):
        layers.append((_clink(rng), t, rng.uniform(0.3, 0.8) * (1 - 0.1 * k)))
        t += rng.uniform(0.25, 0.6)
    rumble_n = _n(t + 0.6)
    y = 0.0
    rumble = []
    for i in range(rumble_n):
        y += 0.03 * (rng.uniform(-1, 1) - y)
        rumble.append(y * math.sin(math.pi * i / rumble_n) * 3.0)
    layers.append((rumble, 0.0, 0.2))
    mixed = _lowpass(_mix(*layers), 0.22)
    return _norm(_reverb(mixed, 0.4, tail=1.5), 0.5)


def build_laugh_a(rng):
    """Rire grave, lointain, presque un souffle."""
    x = _laugh(rng, 3, 210, 170, 0.22, 0.20, WITCH_FORMANTS_LOW, breath=0.55, amp_end=0.4, fall=0.10)
    return _norm(_reverb(_soft(_norm(x), 0.14), 0.45, tail=1.5), 0.45)


def build_laugh_b(rng):
    """Rire plus aigu, étouffé, comme venu d'une autre pièce."""
    x = _laugh(rng, 4, 330, 270, 0.17, 0.18, WITCH_FORMANTS, breath=0.55, amp_end=0.35, fall=0.10)
    return _norm(_reverb(_soft(_norm(x), 0.14), 0.45, tail=1.5), 0.45)


def build_end_focus(rng):
    """Fin : glas lent, nappe grave, rire démoniaque murmuré, plainte fantomatique. Sans cri."""
    bell_lo = (_bell(98.0, 3.2, ((1.0, 1.0, 1.4), (2.4, 0.4, 2.4), (2.76, 0.3, 3.0), (5.4, 0.1, 5.0))), 0.0, 0.9)
    bell_2 = (_bell(92.5, 3.2, ((1.0, 1.0, 1.4), (2.4, 0.4, 2.4), (2.76, 0.3, 3.0))), 1.7, 0.7)
    drone = (_drone(4.5), 0.0, 0.5)
    lo = _laugh(rng, 4, 100, 78, 0.38, 0.24, DEMON_FORMANTS, breath=0.5, amp_end=0.6, fall=0.10)
    sub = _laugh(rng, 4, 50, 40, 0.38, 0.24, [(180, 80, 1.0), (400, 120, 0.5)], breath=0.1, amp_end=0.6, fall=0.10)
    laugh = _soft(_norm(_drive(_mix((lo, 0.0, 1.0), (sub, 0.0, 0.5)), 1.5)), 0.2)
    wail = _soft(_wail(3.2, 523.3, 440.0), 0.2, 0.8, 1.2)
    mixed = _mix(bell_lo, bell_2, drone, (laugh, 1.3, 0.45), (wail, 2.4, 0.18))
    return _norm(_reverb(_lowpass(mixed, 0.4), 0.4, tail=2.0), 0.55)


def build_break_end(rng):
    """Glas sourd, deux notes qui frottent (demi-ton)."""
    mixed = _mix((_bell(130.8, 2.8, ((1.0, 1.0, 1.6), (2.4, 0.35, 2.8), (2.76, 0.25, 3.5))), 0.0, 1.0),
                 (_bell(123.5, 3.0, ((1.0, 1.0, 1.6), (2.4, 0.35, 2.8), (2.76, 0.25, 3.5))), 0.9, 0.7))
    return _norm(_reverb(_lowpass(mixed, 0.3), 0.35, tail=1.5), 0.5)


SOUND_BUILDERS = {
    "start": build_start,
    "whisper": build_whisper,
    "wind": build_wind,
    "chains": build_chains,
    "laugh_a": build_laugh_a,
    "laugh_b": build_laugh_b,
    "end_focus": build_end_focus,
    "break_end": build_break_end,
}


def write_wav(path, samples):
    arr = array.array("h", (int(max(-1.0, min(1.0, v)) * 32767) for v in samples))
    if sys.byteorder == "big":
        arr.byteswap()
    tmp = path + ".tmp"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(arr.tobytes())
    os.replace(tmp, path)  # jamais de fichier à moitié écrit


class SoundManager:
    """Génère les sons manquants en arrière-plan puis les joue (plusieurs en même temps)."""

    def __init__(self):
        self.effects = {}
        os.makedirs(GENERATED_DIR, exist_ok=True)
        threading.Thread(target=self._generate_missing, daemon=True).start()

    def _generate_missing(self):
        for name, builder in SOUND_BUILDERS.items():
            path = os.path.join(GENERATED_DIR, name + ".wav")
            if os.path.exists(path) or os.path.exists(os.path.join(SOUNDS_DIR, name + ".wav")):
                continue
            try:
                write_wav(path, builder(random.Random(name)))
            except Exception as e:  # pragma: no cover
                print(f"Son « {name} » impossible à générer : {e}")
            time.sleep(0.05)  # laisse respirer l'interface

    def path_for(self, name):
        custom = os.path.join(SOUNDS_DIR, name + ".wav")
        if os.path.exists(custom):
            return custom
        generated = os.path.join(GENERATED_DIR, name + ".wav")
        return generated if os.path.exists(generated) else None

    def play(self, name, volume=1.0):
        path = self.path_for(name)
        if path is None:
            return  # pas encore généré (tout premier lancement)
        try:
            if QSoundEffect is not None:
                eff = self.effects.get(name)
                if eff is None:
                    eff = QSoundEffect()
                    eff.setSource(QUrl.fromLocalFile(path))
                    self.effects[name] = eff
                eff.setVolume(max(0.0, min(1.0, volume)))
                eff.play()
            elif winsound is not None:
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            else:
                QApplication.beep()
        except Exception:
            QApplication.beep()

    def stop_all(self):
        for eff in self.effects.values():
            try:
                eff.stop()
            except Exception:
                pass
        if QSoundEffect is None and winsound is not None:
            try:
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass


# =========================================================
# CHARGEMENT DES IMAGES
# =========================================================

def fallback_witch(stage: int) -> QPixmap:
    """Sorcière dessinée si la planche est introuvable."""
    pix = QPixmap(307, 508)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(45, 25, 55))
    hat = QPainterPath()
    hat.moveTo(153, 40)
    hat.lineTo(70, 220)
    hat.lineTo(240, 220)
    hat.closeSubpath()
    p.drawPath(hat)
    p.drawEllipse(QRectF(30, 200, 247, 50))
    p.setBrush(QColor(max(60, 230 - stage * 17), max(40, 190 - stage * 13), max(70, 175 - stage * 8)))
    p.drawEllipse(QRectF(95, 235, 117, 140))
    p.setBrush(QColor(190, 80, 255))
    p.drawEllipse(QRectF(120, 285, 22, 14))
    p.drawEllipse(QRectF(165, 285, 22, 14))
    p.end()
    return pix


def find_sheet_file():
    """Planche des 10 images : fichier de assets/ (ou du dossier du script) contenant « sorci » / « tamorphose »."""
    for folder in (ASSETS_DIR, SCRIPT_DIR):
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            low = f.lower()
            if low.endswith(VALID_EXTS) and ("sorci" in low or "tamorphose" in low):
                return os.path.join(folder, f)
    return None


def load_witch_pixmaps():
    os.makedirs(ASSETS_DIR, exist_ok=True)
    cells = []
    sheet_path = find_sheet_file()
    sheet = QPixmap(sheet_path) if sheet_path else QPixmap()
    if sheet.isNull():
        print("Planche introuvable : place « sorciere.png » dans le dossier assets -> dessin de secours")
    else:
        w, h = sheet.width(), sheet.height()
        xs = [round(i * w / SHEET_COLS) for i in range(SHEET_COLS + 1)]
        ys = [0, round(h * ROW_SPLIT), h]
        for r in range(2):
            for c in range(SHEET_COLS):
                cells.append(sheet.copy(xs[c], ys[r], xs[c + 1] - xs[c], ys[r + 1] - ys[r]))

    pixmaps = []
    for i in range(10):
        pix = cells[i] if i < len(cells) else fallback_witch(i)
        if pix.width() > BOX_W * 2 or pix.height() > BOX_H * 2:  # réduction seulement (HiDPI x2)
            pix = pix.scaled(
                BOX_W * 2, BOX_H * 2,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        pixmaps.append(pix)
    return pixmaps


def load_custom_font_family():
    """Charge la première police .ttf/.otf du dossier assets (facultatif)."""
    if not os.path.isdir(ASSETS_DIR):
        return None
    for f in sorted(os.listdir(ASSETS_DIR)):
        if f.lower().endswith((".ttf", ".otf")):
            font_id = QFontDatabase.addApplicationFont(os.path.join(ASSETS_DIR, f))
            families = QFontDatabase.applicationFontFamilies(font_id)
            if families:
                return families[0]
    return None


# =========================================================
# BOUTON À ICÔNE VECTORIELLE
# =========================================================

class IconButton(QPushButton):
    """Bouton rond dont l'icône est dessinée au pinceau (même rendu sur tous les systèmes)."""

    def __init__(self, kind, tooltip, slot, checkable=False):
        super().__init__()
        self.kind = kind
        self._hover = False
        self.setFixedSize(30, 30)
        self.setToolTip(tooltip)
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clicked.connect(slot)

    def set_kind(self, kind):
        self.kind = kind
        self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)

        if self.isChecked():
            bg, fg = QColor(170, 90, 230, 240), QColor(28, 19, 29)
        elif self._hover or self.isDown():
            bg, fg = QColor(85, 48, 79, 240), COLOR_TEXT
        else:
            bg, fg = QColor(28, 19, 29, 230), COLOR_TEXT

        p.setPen(QPen(QColor(170, 90, 230, 215), 1.2))
        p.setBrush(bg)
        p.drawEllipse(r)

        c = r.center()
        cx, cy = c.x(), c.y()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)

        if self.kind == "play":
            p.drawPolygon(QPolygonF([QPointF(cx - 3.5, cy - 6), QPointF(cx - 3.5, cy + 6), QPointF(cx + 6, cy)]))
        elif self.kind == "pause":
            p.drawRoundedRect(QRectF(cx - 5, cy - 6, 3.6, 12), 1, 1)
            p.drawRoundedRect(QRectF(cx + 1.4, cy - 6, 3.6, 12), 1, 1)
        elif self.kind == "fast":
            p.drawPolygon(QPolygonF([QPointF(cx - 6.5, cy - 5), QPointF(cx - 6.5, cy + 5), QPointF(cx, cy)]))
            p.drawPolygon(QPolygonF([QPointF(cx, cy - 5), QPointF(cx, cy + 5), QPointF(cx + 6.5, cy)]))
        elif self.kind == "reset":
            radius = 6.0
            pen = QPen(fg, 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            start, span = 100, 250
            p.drawArc(QRectF(cx - radius, cy - radius, 2 * radius, 2 * radius), start * 16, span * 16)
            theta = math.radians(start + span)
            ex, ey = cx + radius * math.cos(theta), cy - radius * math.sin(theta)
            tx, ty = -math.sin(theta), -math.cos(theta)  # tangente (sens antihoraire)
            nx, ny = -ty, tx
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fg)
            p.drawPolygon(QPolygonF([
                QPointF(ex + tx * 4.5, ey + ty * 4.5),
                QPointF(ex + nx * 3.6, ey + ny * 3.6),
                QPointF(ex - nx * 3.6, ey - ny * 3.6),
            ]))
        elif self.kind == "gear":
            path = QPainterPath()
            teeth, r_out, r_in = 8, 7.2, 5.4
            for i in range(teeth):
                base = i * 2 * math.pi / teeth
                for ang, rad in ((-0.26, r_in), (-0.17, r_out), (0.17, r_out), (0.26, r_in)):
                    pt = QPointF(cx + rad * math.cos(base + ang), cy + rad * math.sin(base + ang))
                    if i == 0 and ang == -0.26:
                        path.moveTo(pt)
                    else:
                        path.lineTo(pt)
            path.closeSubpath()
            path.addEllipse(QPointF(cx, cy), 2.4, 2.4)
            path.setFillRule(Qt.FillRule.OddEvenFill)
            p.drawPath(path)
        elif self.kind == "close":
            pen = QPen(fg, 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(cx - 4.5, cy - 4.5), QPointF(cx + 4.5, cy + 4.5))
            p.drawLine(QPointF(cx - 4.5, cy + 4.5), QPointF(cx + 4.5, cy - 4.5))
        elif self.kind == "hide":
            pen = QPen(fg, 2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawLine(QPointF(cx - 5, cy + 3), QPointF(cx + 5, cy + 3))
        p.end()


# =========================================================
# FENÊTRE DE PARAMÈTRES
# =========================================================

class SettingsDialog(QDialog):
    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.setWindowTitle("Paramètres")
        self.setModal(True)
        self.setStyleSheet(
            "QDialog { background: #1c121e; }"
            "QLabel, QCheckBox { color: #ffe9cc; font-size: 13px; }"
            "QLineEdit, QSpinBox { background: #2b1b2d; color: #ffe9cc; border: 1px solid #6a3a8a;"
            " border-radius: 6px; padding: 5px; }"
            "QPushButton { background: #3a2338; color: #ffe9cc; border: 1px solid #aa5ae6;"
            " border-radius: 6px; padding: 6px 14px; }"
            "QPushButton:hover { background: #55304f; }"
        )

        self.name_edit = QLineEdit(cfg["name"])
        self.name_edit.setPlaceholderText("Ton prénom...")
        self.task_edit = QLineEdit(cfg["task"])
        self.task_edit.setPlaceholderText("Ta tâche...")

        def spin(lo, hi, value):
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setSuffix(" min")
            s.setValue(value)
            return s

        self.focus_spin = spin(1, 180, cfg["minutes"])
        self.short_spin = spin(1, 60, cfg["short_minutes"])
        self.long_spin = spin(1, 120, cfg["long_minutes"])
        self.breaks_check = QCheckBox(f"Pauses automatiques (longue après {SESSIONS_BEFORE_LONG} sessions)")
        self.breaks_check.setChecked(cfg["auto_breaks"])
        self.sound_check = QCheckBox("Sons")
        self.sound_check.setChecked(cfg["sound"])
        self.ambience_check = QCheckBox("Ambiance (murmures, vent, chaînes, rires)")
        self.ambience_check.setChecked(cfg["ambience"])
        self.topmost_check = QCheckBox("Toujours au premier plan")
        self.topmost_check.setChecked(cfg["topmost"])

        form = QFormLayout(self)
        form.setContentsMargins(18, 18, 18, 18)
        form.setSpacing(10)
        form.addRow("Prénom", self.name_edit)
        form.addRow("Tâche", self.task_edit)
        form.addRow("Session", self.focus_spin)
        form.addRow("Pause courte", self.short_spin)
        form.addRow("Pause longue", self.long_spin)
        form.addRow("", self.breaks_check)
        form.addRow("", self.sound_check)
        form.addRow("", self.ambience_check)
        form.addRow("", self.topmost_check)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.setMinimumWidth(400)

    def values(self):
        return {
            "name": self.name_edit.text().strip(),
            "task": self.task_edit.text().strip(),
            "minutes": self.focus_spin.value(),
            "short_minutes": self.short_spin.value(),
            "long_minutes": self.long_spin.value(),
            "auto_breaks": self.breaks_check.isChecked(),
            "sound": self.sound_check.isChecked(),
            "ambience": self.ambience_check.isChecked(),
            "topmost": self.topmost_check.isChecked(),
        }


# =========================================================
# WIDGET PRINCIPAL
# =========================================================

class PomodoroMaudit(QWidget):
    def __init__(self):
        super().__init__()

        self.settings = QSettings("PomodoroMaudit", "Widget")
        self.name = self.settings.value("name", "", str)
        self.task = self.settings.value("task", "", str)
        self.minutes = self.settings.value("minutes", DEFAULT_FOCUS, int)
        self.short_minutes = self.settings.value("short_minutes", DEFAULT_SHORT, int)
        self.long_minutes = self.settings.value("long_minutes", DEFAULT_LONG, int)
        self.auto_breaks = self.settings.value("auto_breaks", True, bool)
        self.sound = self.settings.value("sound", True, bool)
        self.ambience = self.settings.value("ambience", True, bool)
        self.topmost = self.settings.value("topmost", True, bool)

        self.pixmaps = load_witch_pixmaps()
        self.sounds = SoundManager()
        custom_family = load_custom_font_family()
        self.timer_family = custom_family or "Consolas"
        self.text_family = custom_family or "Georgia"

        # État du minuteur
        self.phase = "focus"  # focus | short | long
        self.sessions_done = 0
        self.running = False
        self.fast_mode = False
        self.duration = float(self.minutes * 60)
        self.remaining = self.duration
        self.last_stage = -1
        self.t = 0.0
        self.shake_timer = 0.0
        self.hold_final = 0.0          # le démon reste affiché un moment après la fin de la session
        self.ambient_timer = 10.0
        self.last_ambient = None
        self.toast_timer = 0.0
        self.toast_total = TOAST_DURATION
        self.toast_title = ""
        self.toast_message = ""
        self._last_tick = time.monotonic()

        # Fenêtre sans bordure, fond transparent (alpha par pixel)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Pomodoro maudit")
        self.setFixedSize(WIDTH, HEIGHT)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._apply_flags()
        self._restore_position()

        self._build_controls()
        self._build_tray()

        self.timer = QTimer(self)
        self.timer.setInterval(FPS_INTERVAL_MS)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    # ---------- construction de l'interface ----------

    def _apply_flags(self):
        flags = Qt.WindowType.FramelessWindowHint
        if self.topmost:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def _restore_position(self):
        x = self.settings.value("x", None)
        y = self.settings.value("y", None)
        if x is not None and y is not None:
            x, y = int(x), int(y)
            if QGuiApplication.screenAt(QPoint(x + 10, y + 10)):
                self.move(x, y)
                return
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - WIDTH - 30, screen.bottom() - HEIGHT - 30)

    def _build_controls(self):
        self.controls = QWidget(self)
        layout = QHBoxLayout(self.controls)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.btn_start = IconButton("play", "Démarrer / pause (Espace)", self.toggle_start)
        self.btn_reset = IconButton("reset", "Réinitialiser (R)", self.reset)
        self.btn_fast = IconButton("fast", "Mode rapide x30", self.toggle_fast, checkable=True)
        self.btn_settings = IconButton("gear", "Paramètres", self.open_settings)
        self.btn_hide = IconButton("hide", "Réduire dans la barre système", self.hide_to_tray)
        self.btn_close = IconButton("close", "Quitter (Échap)", self.close)
        for b in (self.btn_start, self.btn_reset, self.btn_fast, self.btn_settings, self.btn_hide, self.btn_close):
            layout.addWidget(b)

        self.controls.adjustSize()
        self.controls.move((WIDTH - self.controls.width()) // 2, HEIGHT - 42)

        # Apparition en fondu au survol
        self.effect = QGraphicsOpacityEffect(self.controls)
        self.effect.setOpacity(0.0)
        self.controls.setGraphicsEffect(self.effect)
        self.controls.hide()

        self.fade = QPropertyAnimation(self.effect, b"opacity", self)
        self.fade.setDuration(180)
        self.fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.fade.finished.connect(self._on_fade_finished)

    def _build_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        pix = self.pixmaps[0]
        face = pix.copy(0, 0, pix.width(), int(pix.height() * 0.6))  # le visage et le chapeau
        icon_pix = face.scaled(
            64, 64, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        )
        self.tray = QSystemTrayIcon(QIcon(icon_pix), self)
        self.tray.setToolTip("Pomodoro maudit")

        menu = QMenu()
        act_toggle = QAction("Afficher / masquer", menu)
        act_toggle.triggered.connect(self.toggle_visibility)
        act_start = QAction("Démarrer / pause", menu)
        act_start.triggered.connect(self.toggle_start)
        act_reset = QAction("Réinitialiser", menu)
        act_reset.triggered.connect(self.reset)
        act_quit = QAction("Quitter", menu)
        act_quit.triggered.connect(self.close)
        for a in (act_toggle, act_start, act_reset):
            menu.addAction(a)
        menu.addSeparator()
        menu.addAction(act_quit)
        self._tray_menu = menu  # garder une référence
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_visibility()

    def hide_to_tray(self):
        if self.tray is None:
            self.showMinimized()
        else:
            self.hide()

    def toggle_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def _fade_controls(self, visible: bool):
        self.fade.stop()
        if visible:
            self.controls.show()
        self.fade.setStartValue(self.effect.opacity())
        self.fade.setEndValue(1.0 if visible else 0.0)
        self.fade.start()

    def _on_fade_finished(self):
        if self.effect.opacity() <= 0.01:
            self.controls.hide()

    # ---------- événements ----------

    def enterEvent(self, event):
        self._fade_controls(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._fade_controls(False)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.windowHandle()
            if handle is not None:
                handle.startSystemMove()  # déplacement natif, fluide
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Space:
            self.toggle_start()
        elif key == Qt.Key.Key_R:
            self.reset()
        elif key == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self.settings.setValue("x", self.x())
        self.settings.setValue("y", self.y())
        self._save_settings()
        self.sounds.stop_all()
        if self.tray is not None:
            self.tray.hide()
        super().closeEvent(event)
        QApplication.quit()

    def _save_settings(self):
        s = self.settings
        s.setValue("name", self.name)
        s.setValue("task", self.task)
        s.setValue("minutes", self.minutes)
        s.setValue("short_minutes", self.short_minutes)
        s.setValue("long_minutes", self.long_minutes)
        s.setValue("auto_breaks", self.auto_breaks)
        s.setValue("sound", self.sound)
        s.setValue("ambience", self.ambience)
        s.setValue("topmost", self.topmost)

    # ---------- logique du minuteur ----------

    def name_task(self):
        return (self.name or "Mortel"), (self.task or "ta tâche")

    def phase_seconds(self, phase=None) -> float:
        phase = phase or self.phase
        minutes = {"focus": self.minutes, "short": self.short_minutes, "long": self.long_minutes}[phase]
        return float(minutes * 60)

    def _sync_start_button(self):
        self.btn_start.set_kind("pause" if self.running else "play")

    def set_phase(self, phase: str, start: bool):
        self.phase = phase
        self.duration = self.phase_seconds(phase)
        self.remaining = self.duration
        self.last_stage = 0 if phase != "focus" else -1
        self.running = start
        self.hold_final = 0.0
        self._sync_start_button()

    def toggle_start(self):
        if self.remaining <= 0:
            self.remaining = self.duration
            self.last_stage = -1 if self.phase == "focus" else 0
            self.hold_final = 0.0
        self.running = not self.running
        self._sync_start_button()
        if not self.running:
            self.sounds.stop_all()
        if self.running and self.phase == "focus" and self.last_stage == -1:
            self.last_stage = 0
            self.notify_stage(0)
            if self.sound:
                self.sounds.play("start", 0.6)
            self.ambient_timer = random.uniform(9.0, 14.0)  # laisse finir le son de départ

    def reset(self):
        self.sounds.stop_all()
        self.sessions_done = 0
        self.set_phase("focus", start=False)
        name, task = self.name_task()
        self.show_notification(
            f"Le sablier est retourné, {name}. « {task} » attend à nouveau.",
            "RÉINITIALISATION",
        )

    def toggle_fast(self):
        self.fast_mode = self.btn_fast.isChecked()
        self.show_notification(
            "Le temps s'emballe dans l'ombre !" if self.fast_mode
            else "Le temps reprend son cours normal.",
            "ALTÉRATION TEMPORELLE",
        )

    def open_settings(self):
        cfg = {
            "name": self.name, "task": self.task, "minutes": self.minutes,
            "short_minutes": self.short_minutes, "long_minutes": self.long_minutes,
            "auto_breaks": self.auto_breaks, "sound": self.sound, "ambience": self.ambience,
            "topmost": self.topmost,
        }
        dlg = SettingsDialog(self, cfg)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        v = dlg.values()
        self.name, self.task = v["name"], v["task"]
        self.minutes, self.short_minutes, self.long_minutes = v["minutes"], v["short_minutes"], v["long_minutes"]
        self.auto_breaks, self.sound, self.ambience = v["auto_breaks"], v["sound"], v["ambience"]
        if not (self.sound and self.ambience):
            self.sounds.stop_all()

        # La durée de la phase en cours ne change pas pendant qu'elle tourne.
        if not self.running:
            self.duration = self.phase_seconds()
            self.remaining = self.duration
            self.last_stage = -1 if self.phase == "focus" else 0

        if v["topmost"] != self.topmost:
            self.topmost = v["topmost"]
            pos = self.pos()
            self._apply_flags()
            self.move(pos)
            self.show()
        self._save_settings()

    def tick(self):
        now = time.monotonic()
        real_dt = now - self._last_tick
        self._last_tick = now
        self.t += min(real_dt, 0.05)  # animation : on borne le pas

        if self.shake_timer > 0:
            self.shake_timer = max(0.0, self.shake_timer - real_dt)
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - real_dt)
        if self.hold_final > 0:
            self.hold_final = max(0.0, self.hold_final - real_dt)

        if self.running and self.remaining > 0:
            speed = FAST_FACTOR if self.fast_mode else 1.0
            self.remaining = max(0.0, self.remaining - real_dt * speed)

            if self.phase == "focus":
                stage = get_stage(self.progress())
                if stage != self.last_stage:
                    self.last_stage = stage
                    if stage > 0:
                        self.notify_stage(stage)

                # Ambiance sonore pendant la session (en temps réel, même en mode rapide)
                if self.remaining > 0 and self.sound and self.ambience:
                    self.ambient_timer -= real_dt
                    if self.ambient_timer <= 0:
                        self._play_ambient()
                        self.ambient_timer = random.uniform(18.0, 38.0) * (1.0 - 0.35 * self.progress())

            if self.remaining <= 0:
                self.on_phase_end()

        self.update()

    def _play_ambient(self):
        choices = [c for c in AMBIENT_SOUNDS if c[0] != self.last_ambient]
        name, volume, _w = random.choices(choices, weights=[c[2] for c in choices])[0]
        self.last_ambient = name
        self.sounds.play(name, volume * (0.75 + 0.4 * self.progress()))

    def progress(self) -> float:
        """Avancement de la métamorphose : uniquement pendant une session (sorcière charmeuse en pause)."""
        if self.hold_final > 0:
            return 1.0
        if self.phase != "focus" or self.duration <= 0:
            return 0.0
        return max(0.0, min(1.0, 1.0 - self.remaining / self.duration))

    def on_phase_end(self):
        name, task = self.name_task()
        self.sounds.stop_all()

        if self.phase == "focus":
            self.sessions_done += 1
            if self.sound:
                self.sounds.play("end_focus", 0.7)

            extra = ""
            if self.auto_breaks:
                if self.sessions_done >= SESSIONS_BEFORE_LONG:
                    self.set_phase("long", start=True)
                    extra = f"\n\nPause longue de {self.long_minutes} min, {name}... Je reviendrai."
                else:
                    self.set_phase("short", start=True)
                    extra = f"\n\nRespire {self.short_minutes} min, {name}... Je reviendrai."
            else:
                self.running = False
                self._sync_start_button()

            self.hold_final = FINAL_HOLD  # le démon reste visible pendant la fin
            self.show_notification(WITCH_MESSAGES[9] + extra, "PACTE TERMINÉ • 100 %",
                                   duration=FINAL_TOAST_DURATION)
        else:
            if self.sound:
                self.sounds.play("break_end", 0.55)
            if self.phase == "long":
                self.sessions_done = 0
            self.set_phase("focus", start=False)
            self.show_notification(
                f"Les ombres reviennent, {name}. « {task} » t'attend : relance le pacte quand tu es prêt.",
                "FIN DU RÉPIT",
            )

    # ---------- notifications ----------

    def show_notification(self, message: str, title: str = "POMODORO MAUDIT", duration: float = TOAST_DURATION):
        self.toast_message = message
        self.toast_title = title
        self.toast_total = duration
        self.toast_timer = duration
        self.shake_timer = 0.45
        # Widget masqué : on passe par la notification système
        if self.tray is not None and not self.isVisible():
            self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.NoIcon, 6000)

    def notify_stage(self, stage: int):
        """Messages de la sorcière : 0 %, 10 %, ..., 80 % (le message final arrive à 100 %)."""
        if 0 <= stage <= 8:
            self.show_notification(
                WITCH_MESSAGES[stage],
                STAGE_NAMES[stage].upper(),
            )

    # ---------- dessin ----------

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform
            | QPainter.RenderHint.TextAntialiasing
        )

        # Zone quasi invisible (alpha 1) : permet de saisir le widget à la souris
        # sans bloquer les clics sur le reste du bureau.
        p.fillRect(QRectF(30, 100, WIDTH - 60, HEIGHT - 100), QColor(0, 0, 0, 1))

        progress = self.progress()
        stage = get_stage(progress)

        self._draw_witch(p, progress)
        self._draw_timer_pill(p, stage)
        self._draw_toast(p)
        p.end()

    def _draw_pix(self, p: QPainter, index: int, opacity: float):
        pix = self.pixmaps[index]
        scale = min(BOX_W / pix.width(), BOX_H / pix.height())
        w, h = pix.width() * scale, pix.height() * scale
        p.setOpacity(opacity)
        p.drawPixmap(QRectF(-w / 2, -h / 2, w, h), pix, QRectF(pix.rect()))
        p.setOpacity(1.0)

    def _draw_witch(self, p: QPainter, progress: float):
        cx, cy = CHAR_CENTER

        # Chaque image est centrée sur son propre dixième du temps : le fondu
        # n'a lieu qu'autour des changements d'étape (cohérent avec le libellé).
        n = len(self.pixmaps)
        exact = max(0.0, min(n - 1.0, progress * n - 0.5))
        a = int(exact)
        b = min(n - 1, a + 1)
        blend = exact - a

        pulse = 1.0 + math.sin(self.t * 3.0) * 0.010
        bob = math.sin(self.t * 2.2) * 3
        shake_x = shake_y = 0
        if self.shake_timer > 0:
            shake_x = random.randint(-5, 5)
            shake_y = random.randint(-4, 4)

        p.save()
        p.translate(cx + shake_x, cy + bob + shake_y)
        p.scale(pulse, pulse)
        self._draw_pix(p, a, 1.0)
        if blend > 0.001 and b != a:
            self._draw_pix(p, b, blend)
        p.restore()

    def _draw_timer_pill(self, p: QPainter, stage: int):
        pill = QRectF(40, 488, WIDTH - 80, 72)
        path = QPainterPath()
        path.addRoundedRect(pill, 22, 22)
        border = COLOR_BREAK if self.phase != "focus" else COLOR_BORDER
        p.setPen(QPen(QColor(border.red(), border.green(), border.blue(), 170), 1.2))
        p.setBrush(QColor(COLOR_PANEL.red(), COLOR_PANEL.green(), COLOR_PANEL.blue(), 200))
        p.drawPath(path)

        mins = int(self.remaining) // 60
        secs = int(self.remaining) % 60

        timer_font = QFont(self.timer_family, 24)
        timer_font.setBold(True)
        p.setFont(timer_font)
        p.setPen(COLOR_TEXT)
        p.drawText(QRectF(pill.x(), pill.y() + 4, pill.width(), 32),
                   Qt.AlignmentFlag.AlignCenter, f"{mins:02d}:{secs:02d}")

        if self.phase == "short":
            caption = f"Pause courte · {self.short_minutes} min"
        elif self.phase == "long":
            caption = f"Pause longue · {self.long_minutes} min"
        elif self.remaining <= 0:
            caption = "Pacte terminé"
        else:
            caption = STAGE_NAMES[stage]
        p.setFont(QFont(self.text_family, 9))
        p.setPen(QColor(231, 215, 190, 225))
        p.drawText(QRectF(pill.x(), pill.y() + 35, pill.width(), 18),
                   Qt.AlignmentFlag.AlignCenter, caption)

        # Points de progression des sessions (cycle de 4)
        if self.auto_breaks:
            spacing = 14
            x0 = pill.center().x() - spacing * (SESSIONS_BEFORE_LONG - 1) / 2
            y = pill.bottom() - 10
            for i in range(SESSIONS_BEFORE_LONG):
                center = QPointF(x0 + i * spacing, y)
                if i < self.sessions_done:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(COLOR_ACCENT)
                else:
                    current = self.phase == "focus" and i == self.sessions_done
                    p.setPen(QPen(COLOR_ACCENT if current else QColor(130, 100, 150, 160), 1.2))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(center, 3.2, 3.2)

    def _draw_toast(self, p: QPainter):
        if self.toast_timer <= 0:
            return

        age = self.toast_total - self.toast_timer
        fade_in = min(1.0, age / 0.25)
        fade_out = min(1.0, self.toast_timer / 0.5)
        alpha = min(fade_in, fade_out)
        slide = (1.0 - fade_in) * -14

        margin = 12
        pad = 12
        inner_w = WIDTH - 2 * margin - 2 * pad

        title_font = QFont(self.text_family, 9)
        title_font.setBold(True)
        body_font = QFont(self.text_family, 10)

        title_h = QFontMetricsF(title_font).height()
        body_rect = QFontMetricsF(body_font).boundingRect(
            QRectF(0, 0, inner_w, 1000), TEXT_FLAGS, self.toast_message
        )
        height = pad + title_h + 6 + body_rect.height() + pad

        rect = QRectF(margin, 10 + slide, WIDTH - 2 * margin, height)

        p.save()
        p.setOpacity(alpha)
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)
        p.setPen(QPen(COLOR_BORDER, 1.6))
        p.setBrush(QColor(28, 19, 29, 245))
        p.drawPath(path)

        p.setFont(title_font)
        p.setPen(COLOR_ACCENT)
        p.drawText(QRectF(rect.x() + pad, rect.y() + pad, inner_w, title_h), TEXT_FLAGS, self.toast_title)

        p.setFont(body_font)
        p.setPen(COLOR_TEXT)
        p.drawText(
            QRectF(rect.x() + pad, rect.y() + pad + title_h + 6, inner_w, body_rect.height() + 4),
            TEXT_FLAGS, self.toast_message,
        )
        p.restore()


# =========================================================
# POINT D'ENTRÉE
# =========================================================

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Pomodoro maudit")
    app.setQuitOnLastWindowClosed(False)  # le widget peut vivre dans la barre système
    widget = PomodoroMaudit()
    widget.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()