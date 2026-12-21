"""Stufenweise schwerere Pruefung von bewegungsbild.py / wechselbild() an erzeugten Rauschvideos.

Stufen:
 1 mehrere Formen gleichzeitig (auch kreuzend)      4 Videokompression, Skalierung, Bildrate, Korn
 2 Schrift und duenne Linien                        5 Grau-/Farbrauschen, Rauschen ueber bewegtem Hintergrund
 3 schwaches Signal                                 6 alles zusammen
Versteck-Arten: "Bewegung" (Punkte innen laufen anders als aussen), "Flimmern" (Punkte innen werden neu gewuerfelt,
aussen stehen), "Gegentakt" (innen und aussen kippen in versetztem Takt).

Die Maske wird NUR aus den Ausgaben des Werkzeugs gewonnen (finde_maske). Die Auswertung kennt weder die Form noch die
Versteck-Art: sie probiert Bewegungs- und Flimmer-Karten und nimmt die mit der groessten Trennschaerfe (Otsu-Anteil).
Bewegte Formen werden je Zeitfenster (0,2 s) gegen die Form zu genau dieser Zeit gemessen.

Aufruf: python tests/test_stufen.py [stufe ...]   -> tests/aus_stufen/stufe_N.png, ergebnis.json
"""
import json
import os
import shutil
import subprocess
import sys
import time

import cv2
import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
sys.path.insert(0, HIER)
from bewegungsbild import versteckt  # noqa: E402
from test_bewegungsbild import B, H, form, ueberdeckung  # noqa: E402

AUS = os.path.join(HIER, "aus_stufen")
SEK = 3
FENSTER_S = 0.2
HINTERGRUND = os.environ.get("VIDEO_SENSE_BG_VIDEO", "")  # optional: any ordinary short video used as moving background


# ---------------------------------------------------------------- Formen

def verschoben(m, dx=0.0, dy=0.0, s=1.0):
    """Form m um (dx, dy) verschoben und um den Bildmittelpunkt mit s skaliert."""
    mat = cv2.getRotationMatrix2D((B / 2, H / 2), 0, s)
    mat[0, 2] += dx
    mat[1, 2] += dy
    return cv2.warpAffine(m.astype(np.uint8) * 255, mat, (B, H), flags=cv2.INTER_NEAREST) > 0


def schrift(hoehe, text="HAUS"):
    """Buchstaben mit Grossbuchstabenhoehe ~hoehe px, mittig."""
    s = 0.2
    while cv2.getTextSize("H", cv2.FONT_HERSHEY_DUPLEX, s, 1)[0][1] < hoehe:
        s += 0.02
    dick = max(1, round(hoehe / 10))
    (w, h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, s, dick)
    m = np.zeros((H, B), np.uint8)
    cv2.putText(m, text, ((B - w) // 2, (H + h) // 2), cv2.FONT_HERSHEY_DUPLEX, s, 255, dick, cv2.LINE_AA)
    return m > 127


def linien(breite):
    m = np.zeros((H, B), np.uint8)
    for a, b in [((140, 260), (340, 260)), ((140, 260), (140, 150)), ((340, 260), (340, 150)),
                 ((140, 150), (240, 70)), ((240, 70), (340, 150)), ((140, 150), (340, 150))]:
        cv2.line(m, a, b, 255, breite)
    return m > 0


def FEST(m):
    """Form bleibt stehen."""
    f = lambda t: m  # noqa: E731
    f.fest = True
    return f


def bahn(m, v, s=0.5, von=(0, 0)):
    """Form zieht mit v (px/s) ab Startversatz von."""
    return lambda t: verschoben(m, von[0] + v[0] * t, von[1] + v[1] * t, s)


# ---------------------------------------------------------------- Video erzeugen

def rauschen(rng, korn, art):
    """Ein Rauschbild (H, B, 3) uint8. art: sw, grau, farbe."""
    gh, gb = H // korn + 2, B // korn + 2
    if art == "sw":
        k = (rng.random((gh, gb, 1)) > 0.5).astype(np.uint8) * 255
        k = np.repeat(k, 3, 2)
    elif art == "grau":
        k = np.repeat(rng.integers(0, 256, (gh, gb, 1), dtype=np.uint8), 3, 2)
    else:
        k = rng.integers(0, 256, (gh, gb, 3), dtype=np.uint8)
    return np.kron(k, np.ones((korn, korn, 1), np.uint8))[:H, :B]


def hintergrund_frames():
    """Liefert einen Generator, der endlos die Bilder des Hintergrundvideos (auf B x H) gibt."""
    while True:
        cap = cv2.VideoCapture(HINTERGRUND)
        while True:
            ok, b = cap.read()
            if not ok:
                break
            yield cv2.resize(b, (B, H), interpolation=cv2.INTER_AREA)
        cap.release()


def erzeuge(pfad, fall, rng):
    """Schreibt das Video. fall: dict mit formen (Liste Bahnen), art, ..., siehe FALL_STANDARD."""
    f = {**FALL_STANDARD, **fall}
    fps, korn, nk = f["fps_roh"], f["korn"], f["rausch"]
    n = int(fps * SEK)
    bahnen = f["formen"]
    # Ebenen: Hintergrund (Index 0) und je Form eine
    grosse = [rauschen(rng, korn, nk) for _ in range(len(bahnen) + 1)]
    stand = rauschen(rng, korn, nk)
    # Kohaerenz je Rauschkoernchen (nicht je Bildpunkt: sonst waere die Feinstruktur innen anders und die Form im Einzelbild sichtbar)
    kohaerent = [np.kron(rng.random((H // korn + 2, B // korn + 2)) < f["koh"], np.ones((korn, korn), bool))[:H, :B] for _ in bahnen]
    bg = hintergrund_frames() if f["hintergrund"] else None

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{B}x{H}",
           "-r", str(fps), "-i", "-"]
    vf = []
    if f["fps_aus"]:
        vf.append(f"fps={f['fps_aus']}")
    if f["halb"]:
        vf += [f"scale={B // 2}:{H // 2}:flags=bilinear", f"scale={B}:{H}:flags=bilinear"]
    if vf:
        cmd += ["-vf", ",".join(vf)]
    crf = f["crf"]
    cmd += ["-c:v", "libx264", "-crf", str(crf), "-pix_fmt", "yuv444p" if crf == 0 else "yuv420p", "-preset", "veryfast", pfad]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for k in range(n):
        t = k / fps
        masken = [b(t) for b in bahnen]
        if f["art"] == "Bewegung":
            va = f["v_aussen"]
            bild = np.roll(grosse[0], (round(va[1] * t), round(va[0] * t)), (0, 1))
            frisch = rauschen(rng, korn, nk)
            for i, (m, (vx, vy)) in enumerate(zip(masken, f["v_innen"])):
                lage = np.roll(grosse[i + 1], (round(vy * t), round(vx * t)), (0, 1))
                # nur ein Teil der Punkte folgt der Bewegung; die uebrigen sind neues Rauschen im selben Raster wie die Ebene
                # (sonst stimmen die Koernchen nicht zusammen und die Form waere im Einzelbild an der Feinstruktur zu sehen)
                sh = (round(vy * t), round(vx * t))
                lage = np.where(np.roll(kohaerent[i], sh, (0, 1))[..., None], lage, np.roll(frisch, sh, (0, 1)))
                bild = np.where(m[..., None], lage, bild)
        elif f["art"] == "Flimmern":
            pk = np.full((H, B), f["p_aussen"], np.float32)
            for m in masken:
                pk[m] = f["p_innen"]
            upd = np.kron(_zellen(rng, pk, korn), np.ones((korn, korn), bool))[:H, :B]
            stand = np.where(upd[..., None], rauschen(rng, korn, nk), stand)
            bild = stand
        else:                                   # Gegentakt: jeder Punkt kippt, innen und aussen im versetzten Takt
            inn = np.zeros((H, B), bool)
            for m in masken:
                inn |= m
            kippt = inn if k % 2 == 0 else ~inn
            stand = np.where(kippt[..., None], 255 - stand, stand)
            bild = stand
        if bg is not None:                      # Rauschen halbtransparent ueber bewegtem Hintergrund
            bild = (f["alpha"] * bild + (1 - f["alpha"]) * next(bg)).astype(np.uint8)
        p.stdin.write(np.ascontiguousarray(bild).tobytes())
    p.stdin.close()
    p.wait()
    return f


def _zellen(rng, pk, korn):
    """Bool-Gitter (je Rauschzelle), ob die Zelle in diesem Bild neu gewuerfelt wird."""
    gh, gb = H // korn + 2, B // korn + 2
    gross = np.pad(pk, ((0, gh * korn - H), (0, gb * korn - B)), mode="edge")
    mitte = gross[korn // 2::korn, korn // 2::korn][:gh, :gb]
    return rng.random((gh, gb)) < mitte


FALL_STANDARD = dict(formen=[], art="Bewegung", v_innen=[], v_aussen=(-40, 0), p_innen=1.0, p_aussen=0.0, koh=1.0,
                     korn=3, rausch="sw", crf=0, fps_roh=30, fps_aus=None, halb=False, hintergrund=False, alpha=0.5)


# ---------------------------------------------------------------- Auswertung (nur aus den Werkzeug-Ausgaben)

def als_bild(k):
    lo, hi = np.percentile(k, 1), np.percentile(k, 99)
    return cv2.cvtColor(np.clip(255 * (k - lo) / (hi - lo + 1e-12), 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


def messe(pfad, ordner, fall):
    """Gibt dict mit Treffer-Liste, eta, Karte, Vorschau-Daten zurueck."""
    bahnen = fall["formen"]
    bewegt = fall.get("fenster", any(not getattr(b, "fest", False) for b in bahnen))
    if not bewegt:
        r = versteckt(pfad, ordner)
        if r is None:
            return None
        wahr = np.zeros((H, B), bool)
        for b in bahnen:
            wahr |= b(0.0)
        m = _anpassen(r["maske"])
        treffer = [ueberdeckung(wahr, m)] if bahnen else []
        return dict(treffer=treffer, eta=[r["zuverlaessigkeit"]], karte=[r["karte"]], vorschau=(wahr, als_bild(r["karte_bild"]), m),
                    flaeche=float(m.mean()), ja=[r["versteckt"]], z=[r["sicht_z"]], kante=[r["sicht_kante"]], korr=[r["sicht_korr"]], korn=[r["korn"]])
    treffer, etas, karten, vor, ja, zz, kk, cc, nn = [], [], [], [], [], [], [], [], []
    t = 0.0
    while t + FENSTER_S <= SEK + 1e-6:
        r = versteckt(pfad, os.path.join(ordner, f"f_{t:05.2f}"), von=t, bis=t + FENSTER_S, max_paare=60)
        if r is not None:
            wahr = np.zeros((H, B), bool)
            for b in bahnen:
                wahr |= b(t + FENSTER_S / 2)
            m = _anpassen(r["maske"])
            if bahnen:
                treffer.append(ueberdeckung(wahr, m))
            etas.append(r["zuverlaessigkeit"])
            karten.append(r["karte"])
            ja.append(r["versteckt"]); zz.append(r["sicht_z"]); kk.append(r["sicht_kante"]); cc.append(r["sicht_korr"]); nn.append(r["korn"])
            vor.append((wahr, als_bild(r["karte_bild"]), m))
        t += FENSTER_S
    if not etas:
        return None
    return dict(treffer=treffer, eta=etas, karte=karten, vorschau=vor[len(vor) // 2], flaeche=float(vor[len(vor) // 2][2].mean()), ja=ja, z=zz, kante=kk, korr=cc, korn=nn)


def _anpassen(m):
    if m.shape != (H, B):
        m = cv2.resize(m.astype(np.uint8), (B, H), interpolation=cv2.INTER_NEAREST) > 0
    return m


# ---------------------------------------------------------------- Faelle

def stufen():
    kreis, stern, pfeil, katze = form("kreis"), form("stern"), form("pfeil"), form("katze")
    S = {}
    # Stufe 1: mehrere Formen
    z2 = [FEST(verschoben(kreis, -120, 0, 0.7)), FEST(verschoben(stern, 120, 0, 0.6))]
    z3 = z2 + [FEST(verschoben(pfeil, 0, 90, 0.4))]
    kreuz = [bahn(kreis, (60, 0), 0.5, (-120, -30)), bahn(stern, (-60, 0), 0.45, (120, 30))]
    kreuz3 = kreuz + [bahn(pfeil, (0, 30), 0.35, (0, -100))]
    vi2, vi3 = [(40, 0), (0, -40)], [(40, 0), (0, -40), (-40, 40)]
    s1 = []
    for art in ("Bewegung", "Flimmern"):
        extra = dict(p_innen=1.0) if art == "Flimmern" else {}
        s1 += [(f"2 Formen fest [{art}]", dict(formen=z2, art=art, v_innen=vi2, **extra)),
               (f"3 Formen fest [{art}]", dict(formen=z3, art=art, v_innen=vi3, **extra)),
               (f"2 Formen kreuzen sich [{art}]", dict(formen=kreuz, art=art, v_innen=vi2, **extra)),
               (f"3 Formen, 2 kreuzen [{art}]", dict(formen=kreuz3, art=art, v_innen=vi3, **extra))]
    s1.append(("Gegenprobe: nichts versteckt [Bewegung]", dict(formen=[], art="Bewegung", fenster=True)))
    s1.append(("Gegenprobe: nichts versteckt [Flimmern]", dict(formen=[], p_aussen=1.0, art="Flimmern", fenster=True)))
    S[1] = s1
    # Stufe 2: Schrift und Linien
    s2 = []
    for art in ("Bewegung", "Flimmern"):
        for h in (120, 60, 30):
            s2.append((f"Schrift {h} px [{art}]", dict(formen=[FEST(schrift(h))], art=art, v_innen=[(40, 0)])))
        for br in (10, 6, 3):
            s2.append((f"Linien {br} px [{art}]", dict(formen=[FEST(linien(br))], art=art, v_innen=[(40, 0)])))
    s2 += [("Gegenprobe: nichts versteckt [Bewegung]", dict(formen=[], art="Bewegung")),
           ("Gegenprobe: nichts versteckt [Flimmern]", dict(formen=[], p_aussen=1.0, art="Flimmern"))]
    S[2] = s2
    # Stufe 3: schwaches Signal
    k = FEST(katze)
    s3 = [(f"{p} % kohaerente Punkte [Bewegung]", dict(formen=[k], v_innen=[(40, 0)], koh=p / 100)) for p in (100, 60, 30, 15)]
    s3 += [(f"Flimmern innen 0,5 / aussen {a} [Flimmern]", dict(formen=[k], art="Flimmern", p_innen=0.5, p_aussen=a))
           for a in (0.4, 0.3)]
    s3 += [("Gegenprobe: 30 % kohaerent, keine Form [Bewegung]", dict(formen=[], koh=0.3)),
           ("Gegenprobe: innen=aussen 0,5 [Flimmern]", dict(formen=[], art="Flimmern", p_innen=0.5, p_aussen=0.5))]
    S[3] = s3
    # Stufe 4: Stoerungen
    s4 = []
    for art in ("Bewegung", "Flimmern"):
        for crf in (23, 32, 40):
            s4.append((f"crf {crf} [{art}]", dict(formen=[k], art=art, v_innen=[(40, 0)], crf=crf)))
        s4.append((f"halbe Groesse und zurueck [{art}]", dict(formen=[k], art=art, v_innen=[(40, 0)], halb=True)))
        for korn in (1, 2, 4):
            s4.append((f"Korn {korn} px [{art}]", dict(formen=[k], art=art, v_innen=[(40, 0)], korn=korn)))
    for fa in (30, 24):
        for art in ("Bewegung", "Flimmern", "Gegentakt"):
            s4.append((f"60 -> {fa} Bilder/s [{art}]", dict(formen=[k], art=art, v_innen=[(40, 0)], fps_roh=60, fps_aus=fa)))
    s4 += [("Gegenprobe: crf 32, 30 Bilder/s [Bewegung]", dict(formen=[], crf=32, fps_roh=60, fps_aus=30)),
           ("Gegenprobe: crf 32, 30 Bilder/s [Flimmern]", dict(formen=[], p_aussen=1.0, art="Flimmern", crf=32, fps_roh=60, fps_aus=30))]
    S[4] = s4
    # Stufe 5: Grau, Farbe, Hintergrund
    s5 = []
    for art in ("Bewegung", "Flimmern"):
        for rn in ("grau", "farbe"):
            s5.append((f"{rn}es Rauschen [{art}]", dict(formen=[k], art=art, v_innen=[(40, 0)], rausch=rn)))
        s5.append((f"ueber bewegtem Hintergrund [{art}]", dict(formen=[k], art=art, v_innen=[(40, 0)], hintergrund=True)))
    s5 += [("Gegenprobe: Farbe, keine Form [Bewegung]", dict(formen=[], rausch="farbe")),
           ("Gegenprobe: Farbe, keine Form [Flimmern]", dict(formen=[], p_aussen=1.0, art="Flimmern", rausch="farbe")),
           ("Hinweis: Hintergrundvideo ohne Form (echte Bewegung darin) [Bewegung]", dict(formen=[], rausch="farbe", hintergrund=True)),
           ("Hinweis: Hintergrundvideo ohne Form (echte Bewegung darin) [Flimmern]", dict(formen=[], p_aussen=1.0, art="Flimmern", rausch="farbe", hintergrund=True))]
    S[5] = s5
    # Stufe 6: alles zusammen
    alles = dict(korn=2, crf=32, fps_roh=60, fps_aus=30)
    s6 = [(f"2 bewegte Formen, Korn 2, crf 32, 30 B/s [{art}]", dict(formen=kreuz, art=art, v_innen=vi2, **alles))
          for art in ("Bewegung", "Flimmern")]
    s6 += [(f"Gegenprobe [{art}]", dict(formen=[], p_aussen=1.0, art=art, fenster=True, **alles)) for art in ("Bewegung", "Flimmern")]
    S[6] = s6
    return S


def main():
    os.makedirs(AUS, exist_ok=True)
    welche = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5, 6]
    S = stufen()
    alle = []
    pfad_json = os.path.join(AUS, "ergebnis.json")
    if os.path.exists(pfad_json):                      # Teilaufrufe behalten die uebrigen Stufen
        alle = [r for r in json.load(open(pfad_json, encoding="utf-8")) if r["stufe"] not in welche]
    rng = np.random.default_rng(2024)
    for nr in welche:
        kacheln = []
        for i, (name, fall) in enumerate(S[nr]):
            t0 = time.time()
            # Formen, die nicht stehen, sind alle ausser den mit FEST erzeugten
            fall = dict(fall)
            pfad = os.path.join(AUS, f"s{nr}_{i:02d}.mp4")
            ordner = os.path.join(AUS, f"s{nr}_{i:02d}")
            zustand = rng.bit_generator.state
            r = None
            for versuch in range(4):          # der Rechner hat zeitweise kaum freien Arbeitsspeicher: bei Fehlern wiederholen
                try:
                    rng.bit_generator.state = zustand      # gleicher Zufall bei jedem Versuch
                    f = erzeuge(pfad, fall, rng)
                    r = messe(pfad, ordner, f)
                    break
                except (cv2.error, MemoryError, SystemError) as e:
                    print(f"  Speicherfehler, neuer Versuch ({versuch + 1}): {str(e)[:60]}", flush=True)
                    time.sleep(10)
            gegen = not fall.get("formen")
            if r is None:
                print(f"S{nr} {name}: keine Auswertung moeglich")
                continue
            mt = float(np.mean(r["treffer"])) if r["treffer"] else None
            mn = float(np.min(r["treffer"])) if r["treffer"] else None
            eta = float(np.mean(r["eta"]))      # Zuverlaessigkeit der gewaehlten Karte (Halbierungsprobe)
            erk = float(np.mean(r["ja"])) >= 0.5          # Urteil von versteckt(): Mehrheit der Fenster
            sz, sk, sc, sn = (float(np.mean(r[x])) for x in ("z", "kante", "korr", "korn"))
            karte = max(set(r["karte"]), key=r["karte"].count)
            alle.append(dict(stufe=nr, fall=name, gegenprobe=gegen, treffer_mittel=mt, treffer_min=mn, zuverlaessigkeit=round(eta, 3),
                             erkannt=bool(erk), sicht_z=round(sz, 3), sicht_kante=round(sk, 3), sicht_korr=round(sc, 3), korn=round(sn, 3), karte=karte, flaeche=round(r["flaeche"], 3), fenster=len(r["treffer"] or r["eta"])))
            print(f"S{nr} {name:52} Treffer {('%.2f' % mt) if mt is not None else '  - '} "
                  f"(min {('%.2f' % mn) if mn is not None else ' - '}) Zuverl. {eta:.2f} {'versteckt' if erk else 'nicht versteckt':15} z {sz:.2f} k {sk:.2f} c {sc:.2f} n {sn:.2f} "
                  f"Karte {karte:14} {time.time() - t0:4.0f}s", flush=True)
            # Kachel: Einzelbild, wahre Form, Karte, gewonnene Flaeche
            cap = cv2.VideoCapture(pfad)
            cap.set(cv2.CAP_PROP_POS_FRAMES, 10)
            ok, einzel = cap.read()
            cap.release()
            if not ok:
                einzel = np.zeros((H, B, 3), np.uint8)
            einzel = cv2.resize(einzel, (B, H))
            wahr, kb, m = r["vorschau"]
            kb = cv2.resize(kb, (B, H))
            soll = cv2.cvtColor(wahr.astype(np.uint8) * 255, cv2.COLOR_GRAY2BGR)
            ist = cv2.cvtColor(m.astype(np.uint8) * 255, cv2.COLOR_GRAY2BGR)
            reihe = np.hstack([einzel, soll, kb, ist])
            kopf = np.full((34, reihe.shape[1], 3), 24, np.uint8)
            text = f"{name}   " + (f"Treffer {mt:.2f} (schlechtestes {mn:.2f})" if mt is not None else
                                   f"Gegenprobe: Zuverl. {eta:.2f} -> {'FEHLALARM' if erk else 'nichts erkannt'}")
            cv2.putText(kopf, text.replace("ue", "u").replace("ae", "a").replace("oe", "o"), (8, 24),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (235, 235, 235), 2, cv2.LINE_AA)
            kacheln.append(np.vstack([kopf, reihe]))
            shutil.rmtree(ordner, ignore_errors=True)       # Zwischenergebnisse wegraeumen
            os.remove(pfad)
        titel = np.full((40, 4 * B, 3), 24, np.uint8)
        for j, tt in enumerate(["Einzelbild", "versteckte Form", "Karte des Werkzeugs", "gewonnene Flaeche"]):
            cv2.putText(titel, tt, (8 + j * B, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (120, 220, 255), 2, cv2.LINE_AA)
        bild = np.vstack([titel] + kacheln)
        cv2.imwrite(os.path.join(AUS, f"stufe_{nr}.png"), cv2.resize(bild, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
        json.dump(alle, open(pfad_json, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    # Tabelle
    print("\nSTUFE  FALL                                                   TREFFER MITTEL / MIN  ZUVERL.  GEGENPROBE")
    for r in sorted(alle, key=lambda r: r["stufe"]):
        t = f"{r['treffer_mittel']:.2f} / {r['treffer_min']:.2f}" if r["treffer_mittel"] is not None else "      -     "
        print(f"{r['stufe']:5}  {r['fall']:54} {t:20} {r['zuverlaessigkeit']:5.2f}  "
              + (("Fehlalarm" if r["erkannt"] else "ok (nichts erkannt)") if r["gegenprobe"] else ""))
    for nr in sorted({r["stufe"] for r in alle}):
        werte = [r["treffer_mittel"] for r in alle if r["stufe"] == nr and r["treffer_mittel"] is not None]
        print(f"Stufe {nr}: Mittel der Treffer {np.mean(werte):.2f} ueber {len(werte)} Faelle")
    print("Ergebnis:", pfad_json)


if __name__ == "__main__":
    main()
