# -*- coding: utf-8 -*-
"""tonbild.py - Passung von Bild und Ton.

Misst, ob Dinge im Bild (Einsaetze, Blitze, Schnitte, Wort-Einblendungen) zu denselben Zeiten
passieren wie Dinge im Ton (Onsets: Schlaege, Silben, Klicks).

Ablauf:
  1. bild_ereignisse(klein, fps)  -> Zeitpunkte, an denen im Bild etwas einsetzt
  2. ton_ereignisse(y, sr)        -> Onset-Huellkurve + Onset-Zeiten
  3. passung(...)                 -> Versatz (Kreuzkorrelation), Treffer, Zufallsvergleich, Einschaetzung

Alle Zeiten in Sekunden, Bild und Ton auf derselben Zeitbasis (Videostart = 0).
"""
import math

import numpy as np

# ---------------------------------------------------------------- Konstanten
BILD_MAX_HZ = 30.0          # Bilddifferenz hoechstens mit 30 Bildern pro Sekunde
MIN_ABSTAND = 0.12          # Mindestabstand zweier Bild-Ereignisse (s)
TON_MIN_ABSTAND = 0.05      # Mindestabstand zweier Ton-Ereignisse (s)
TON_PROM = 0.35             # Mindest-Prominenz der Onset-Spitzen als Anteil der 99-%-Marke der Huellkurve (0,12 gab 6-8 Ereignisse/s,
                            # dann trifft fast jeder Zufall; 0,35 gibt ca. 4-5/s bei dichter Musik)
BILD_PROM_REL = 0.15        # Mindest-Prominenz der Bild-Spitzen: 15 % der 99-%-Marke der Anstiegskurve, mind. 3 Grauwerte
TON_N_FFT = 512             # kurzes Fenster -> zeitlich genaue Onsets (~12 ms)
TON_HOP = 128               # 5,8 ms bei 22050 Hz
GRID_HZ = 100               # Zeitraster der Kreuzkorrelation (10 ms)
VERSATZ_MAX_MS = 150        # Suchbereich fuer den Versatz
TOLERANZ_S = 0.070          # Treffer, wenn Ton-Ereignis innerhalb +-70 ms (nach Abzug des Versatzes)
# Zufallsvergleich mit dem EINMAL geschaetzten Versatz (False) oder mit neu geschaetztem Versatz je Verschiebung (True).
# Gewaehlt (an synthetischen Videos, vor der Auswertung an Nutzerdaten): False. Mit True wuerde ein streng
# periodischer Beat-auf-Beat-Schnitt (120 BPM, Blitz auf jedem Klick) als "kaum" gelten, weil sich jede
# verschobene Phase ueber +-150 ms Versatz wieder auf den Beat legen laesst. Nachteil von False: Der Versatz ist
# an den echten Daten angepasst, an den Zufallsdaten nicht; bei dichtem, unabhaengigem Ton ist die echte Quote
# dadurch leicht zu hoch (synthetisch dicht-unabhaengig: z ca. 1,6, deshalb locker erst ab z >= 2).
NULL_NEU_SCHAETZEN = False
N_ZUFALL = 300              # zyklische Zufalls-Verschiebungen
MIN_SHIFT_S = 0.3
MIN_BILD_EREIGNISSE = 6
STUMM_SCHWELLE = 0.003      # groesster Betrag im Signal darunter: praktisch kein Ton

# ---------------------------------------------------------------- Schwellen der Einschaetzung
# Festgelegt VOR der Auswertung an den Nutzer-Entscheidungen, danach nicht mehr veraendert.
# d = treffer_anteil - zufall_anteil (Abstand zum Zufall in Anteilspunkten)
#   "eng":    treffer_anteil >= 0.60 und d >= 0.25 und (z >= 3 oder d >= 0.40)
#   "locker": treffer_anteil >= 0.40 und d >= 0.10 und z >= 2.0   (synthetisch unabhaengig + dicht ergibt z ca. 1,6)
#   sonst:    "kaum"
#   weniger als 6 Bild-Ereignisse (oder keine Ton-Ereignisse): "zu wenig Ereignisse"
# Begruendung "d >= 0.40" als Alternative zu z: Streng periodische Muster (Beat auf Beat) koennen
# durch zyklisches Verschieben nur wenige verschiedene Phasen annehmen; z bleibt dort klein, obwohl
# der Abstand zum Zufall gross ist. Der Abstand allein genuegt aber nie ohne Mindest-Trefferanteil.
ENG = {"anteil": 0.60, "d": 0.25, "z": 3.0, "d_allein": 0.40}
LOCKER = {"anteil": 0.40, "d": 0.10, "z": 2.0}


def schwellen_text():
    return ("eng: Treffer >= 60 %, mind. 25 Punkte ueber Zufall und (z >= 3 oder 40 Punkte ueber Zufall); "
            "locker: Treffer >= 40 %, mind. 10 Punkte ueber Zufall und z >= 2; sonst kaum")


# ---------------------------------------------------------------- Bild-Ereignisse
def bild_ereignisse(klein, fps):
    """klein: (n, h, w, 3) uint8 Bilder (alle Bilder des Videos), fps: Bildrate.
    Gibt dict: zeiten (np.array, s), staerke (np.array), kurve (rise-Kurve), hz (effektive Rate)."""
    n = len(klein)
    schritt = max(1, int(math.ceil(fps / BILD_MAX_HZ - 1e-6)))
    hz = fps / schritt
    idx = np.arange(0, n, schritt)
    if len(idx) < 3:
        return {"zeiten": np.zeros(0), "staerke": np.zeros(0), "kurve": np.zeros(0), "hz": hz}
    g = np.empty((len(idx),) + klein.shape[1:3], np.float32)
    for k, i in enumerate(idx):
        grau = klein[i].astype(np.float32).mean(axis=2)
        # kleiner: 64 px lange Seite reicht, ausserdem leicht glaetten gegen Kompressionsrauschen
        g[k] = grau
    d = np.zeros(len(idx), np.float32)
    d[1:] = np.abs(g[1:] - g[:-1]).mean(axis=(1, 2))
    # positiver Anstieg: Einsatz, nicht Dauer
    rise = np.zeros_like(d)
    rise[1:] = np.maximum(0.0, d[1:] - d[:-1])
    # Mindest-Prominenz: relativ zur Staerke der staerksten Einsaetze im Video (die MAD ist bei ruhigen Videos 0)
    prom = max(3.0, BILD_PROM_REL * float(np.percentile(rise, 99)))
    from scipy.signal import find_peaks
    pk, _ = find_peaks(rise, prominence=prom)
    # Mindestabstand 0,12 s: Der FRUEHERE Spitzenwert gewinnt, ausser der spaetere ist deutlich staerker
    # (1,6-fach). So zaehlt bei einem kurzen Blitz (an/aus) der Einsatz, nicht das Ende.
    wahl = []
    for i in pk:
        if wahl and (i - wahl[-1]) / hz < MIN_ABSTAND - 1e-6:
            if rise[i] > 1.6 * rise[wahl[-1]]:
                wahl[-1] = i
            continue
        wahl.append(i)
    pk = np.array(wahl, dtype=int)
    zeiten = idx[pk] / float(fps) if len(pk) else np.zeros(0)
    return {"zeiten": zeiten, "staerke": rise[pk], "kurve": rise, "hz": hz}


# ---------------------------------------------------------------- Ton-Ereignisse
def ist_stumm(y):
    return y is None or len(y) == 0 or float(np.max(np.abs(y))) < STUMM_SCHWELLE


def ton_ereignisse(y, sr):
    """Onset-Huellkurve (librosa) und Onset-Zeiten. Gibt dict oder None (stumm)."""
    import librosa
    from scipy.signal import find_peaks
    if ist_stumm(y):
        return None
    env = librosa.onset.onset_strength(y=y, sr=sr, n_fft=TON_N_FFT, hop_length=TON_HOP, n_mels=40,
                                       center=True)
    if len(env) < 4 or float(env.max()) <= 1e-9:
        return None
    hz = sr / float(TON_HOP)
    p99 = float(np.percentile(env, 99))
    med = float(np.median(env))
    mad = float(np.median(np.abs(env - med))) * 1.4826
    prom = max(TON_PROM * p99, 3.0 * mad)
    dist = max(1, int(round(TON_MIN_ABSTAND * hz)))
    pk, _ = find_peaks(env, prominence=prom, distance=dist)
    zeiten = pk / hz
    return {"zeiten": zeiten, "kurve": env, "hz": hz}


# ---------------------------------------------------------------- Versatz
def _gauss(x, sigma):
    from scipy.ndimage import gaussian_filter1d
    return gaussian_filter1d(x, sigma, mode="constant")


def _grid_len(dauer):
    return int(math.ceil(dauer * GRID_HZ)) + 2 * int(VERSATZ_MAX_MS / 1000.0 * GRID_HZ) + 4


def _bild_huelle(zeiten, staerke, n):
    h = np.zeros(n)
    if len(zeiten):
        w = np.sqrt(np.asarray(staerke, float) / (np.max(staerke) + 1e-9)) if len(staerke) else np.ones(len(zeiten))
        i = np.clip(np.round(np.asarray(zeiten) * GRID_HZ).astype(int), 0, n - 1)
        np.add.at(h, i, w)
    h = _gauss(h, 2.0)                 # 20 ms
    s = h.std()
    return (h - h.mean()) / s if s > 1e-12 else h


def _ton_huelle(ton, n):
    t = np.arange(n) / float(GRID_HZ)
    kurve = np.asarray(ton["kurve"], float)
    kt = np.arange(len(kurve)) / ton["hz"]
    h = np.interp(t, kt, kurve, right=0.0)
    h = np.maximum(0.0, h - np.median(h))
    h = _gauss(h, 2.0)
    s = h.std()
    return (h - h.mean()) / s if s > 1e-12 else h


def schaetze_versatz(bild_h, ton_h):
    """Kreuzkorrelation im Bereich +-VERSATZ_MAX_MS. Positiv = Ton kommt SPAETER als das Bild.
    Gibt (versatz_ms, korrelation)."""
    m = int(VERSATZ_MAX_MS / 1000.0 * GRID_HZ)
    n = len(bild_h)
    werte = []
    for lag in range(-m, m + 1):
        if lag >= 0:
            a, b = bild_h[:n - lag], ton_h[lag:]
        else:
            a, b = bild_h[-lag:], ton_h[:n + lag]
        werte.append(float(np.dot(a, b)) / max(1, len(a)))
    werte = np.array(werte)
    k = int(np.argmax(werte))
    off = float(k - m)
    if 0 < k < len(werte) - 1:                      # parabolische Verfeinerung
        y0, y1, y2 = werte[k - 1], werte[k], werte[k + 1]
        den = y0 - 2 * y1 + y2
        if abs(den) > 1e-12:
            off += 0.5 * (y0 - y2) / den
    return off * 1000.0 / GRID_HZ, float(werte[k])


def _treffer(zeiten, ton_z, versatz_s):
    if len(zeiten) == 0 or len(ton_z) == 0:
        return np.zeros(len(zeiten), bool)
    ton_z = np.sort(ton_z)
    ziel = np.asarray(zeiten) + versatz_s
    i = np.searchsorted(ton_z, ziel)
    links = np.abs(ziel - ton_z[np.clip(i - 1, 0, len(ton_z) - 1)])
    rechts = np.abs(ziel - ton_z[np.clip(i, 0, len(ton_z) - 1)])
    return np.minimum(links, rechts) <= TOLERANZ_S


# ---------------------------------------------------------------- Passung
def einschaetzung(n_bild, n_ton, anteil, zufall, z):
    if n_bild < MIN_BILD_EREIGNISSE or n_ton < 2 or anteil is None:
        return "zu wenig Ereignisse"
    d = anteil - zufall
    if anteil >= ENG["anteil"] and d >= ENG["d"] and (z >= ENG["z"] or d >= ENG["d_allein"]):
        return "eng"
    if anteil >= LOCKER["anteil"] and d >= LOCKER["d"] and z >= LOCKER["z"]:
        return "locker"
    return "kaum"


def passung(bild, ton, dauer, seed=0):
    """bild: Ergebnis bild_ereignisse, ton: Ergebnis ton_ereignisse (oder None), dauer: Videodauer (s).
    Gibt das Feld ton["bild_ton"] (dict) oder None bei stummer Spur."""
    if ton is None:
        return None
    bz, bs = np.asarray(bild["zeiten"], float), np.asarray(bild["staerke"], float)
    tz = np.asarray(ton["zeiten"], float)
    n_b, n_t = len(bz), len(tz)
    res = {"bild_ereignisse": int(n_b), "ton_ereignisse": int(n_t), "treffer_anteil": None, "zufall_anteil": None,
           "z": None, "versatz_ms": None, "korrelation": None, "einschaetzung": "zu wenig Ereignisse",
           "ereignisse": [{"t": round(float(t), 3), "treffer": False} for t in bz]}
    if n_b == 0 or n_t == 0:
        return res
    n = _grid_len(dauer)
    th = _ton_huelle(ton, n)
    bh = _bild_huelle(bz, bs, n)
    versatz_ms, korr = schaetze_versatz(bh, th)
    vs = versatz_ms / 1000.0
    tr = _treffer(bz, tz, vs)
    anteil = float(tr.mean())
    res["treffer_anteil"] = round(anteil, 3)
    res["versatz_ms"] = int(round(versatz_ms))
    res["korrelation"] = round(korr, 3)
    res["ereignisse"] = [{"t": round(float(t), 3), "treffer": bool(h)} for t, h in zip(bz, tr)]
    # Zufallsvergleich: Bild-Ereignisse zyklisch um mindestens 0,3 s verschieben (siehe NULL_NEU_SCHAETZEN).
    T = float(dauer)
    if T < 2 * MIN_SHIFT_S + 0.2:
        res["einschaetzung"] = "zu wenig Ereignisse"
        return res
    rng = np.random.RandomState(seed)
    qs = []
    for _ in range(N_ZUFALL):
        s = rng.uniform(MIN_SHIFT_S, T - MIN_SHIFT_S)
        zz = np.mod(bz + s, T)
        bh2 = _bild_huelle(zz, bs, n)
        if NULL_NEU_SCHAETZEN:
            v2, _k = schaetze_versatz(bh2, th)
        else:
            v2 = versatz_ms
        qs.append(float(_treffer(zz, tz, v2 / 1000.0).mean()))
    qs = np.array(qs)
    zuf, sd = float(qs.mean()), float(qs.std())
    sd_eff = max(sd, 0.02)
    z = (anteil - zuf) / sd_eff
    res["zufall_anteil"] = round(zuf, 3)
    res["zufall_streuung"] = round(sd, 3)
    res["z"] = round(float(z), 2)
    res["einschaetzung"] = einschaetzung(n_b, n_t, anteil, zuf, z)
    return res


def bild_ton_fuer_video(video, wav_ton=None):
    """Komplett fuer eine Videodatei (ohne Bilder/Whisper/CLAP): gibt dict mit hat_ton, dauer, bild_ton,
    bild_zeiten (alle Bild-Ereignisse), ton_zeiten. Fuer ab/passung_pruefen.py."""
    import os
    import subprocess
    import tempfile
    import shutil
    import librosa
    import anker
    info = anker.sonde(video)
    klein, fps, _b, _h = anker.lies_klein(video, info["fps"])
    dauer = len(klein) / fps
    bild = bild_ereignisse(klein, fps)
    out = {"dauer": dauer, "hat_ton": bool(info["hat_ton"]), "bild_ton": None, "bild": bild, "ton": None}
    del klein
    if not info["hat_ton"]:
        return out
    tmp = tempfile.mkdtemp(prefix="tonbild_")
    try:
        wav = os.path.join(tmp, "ton.wav")
        p = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "22050",
                            "-c:a", "pcm_s16le", wav], capture_output=True, text=True, timeout=300)
        if p.returncode != 0 or not os.path.exists(wav) or os.path.getsize(wav) < 100:
            return out
        y, sr = librosa.load(wav, sr=22050, mono=True)
        ton = ton_ereignisse(y, sr)
        out["ton"] = ton
        out["bild_ton"] = passung(bild, ton, dauer)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out
