"""Wertet ein echtes Video mit versteckter Form aus (keine bekannte Wahrheit) und schreibt Bilder.

Aufruf: python tests/auswerten_echt.py <video> <ausgabeordner> <von> <bis> [x,y,b,h] [--verlauf]
Schreibt in den Ordner: karten.png (alle zulaessige Karten nebeneinander, mit Zuverlaessigkeit r und Kontrast k), echt.png
(Einzelbild | beste Karte | daraus gewonnene Flaeche) und bei --verlauf das verlauf.png.
"""
import os
import sys

import cv2
import numpy as np

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HIER))
sys.path.insert(0, HIER)
from bewegungsbild import verlauf, versteckt  # noqa: E402
import test_stufen as T  # noqa: E402


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    video, ordner, von, bis = a[0], a[1], float(a[2]), float(a[3])
    aus = [int(v) for v in a[4].split(",")] if len(a) > 4 else None
    os.makedirs(ordner, exist_ok=True)
    v = versteckt(video, ordner, von, bis, aus, max_paare=120)
    m, name, rel, karte, kon, kand = v["maske"], v["karte"], v["zuverlaessigkeit"], v["karte_bild"], v["kontrast"], v["kandidaten"]
    print(f"Urteil: {'VERSTECKT WAHRSCHEINLICH' if v['versteckt'] else 'nicht versteckt'} ({v['grund']}); "
          f"Sicht z {v['sicht_z']} Kante {v['sicht_kante']}")
    kacheln = []
    for n, k, r, c in kand:
        im = cv2.resize(T.als_bild(k), (480, 270))
        cv2.putText(im, f"{n} r={r:.2f} k={c:.1f}", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2, cv2.LINE_AA)
        kacheln.append(im)
    while len(kacheln) % 3:
        kacheln.append(np.zeros((270, 480, 3), np.uint8))
    cv2.imwrite(os.path.join(ordner, "karten.png"), np.vstack([np.hstack(kacheln[i:i + 3]) for i in range(0, len(kacheln), 3)]))
    beste = (name, karte, rel, kon)
    cap = cv2.VideoCapture(video)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int((von + bis) / 2 * (cap.get(cv2.CAP_PROP_FPS) or 30)))
    ok, einzel = cap.read()
    cap.release()
    if aus and ok:
        x, y, bb, hh = aus
        einzel = einzel[y:y + hh, x:x + bb]
    ziel = (480, 270)
    reihe = np.hstack([cv2.resize(einzel, ziel), cv2.resize(T.als_bild(beste[1]), ziel),
                       cv2.cvtColor(cv2.resize(m.astype(np.uint8) * 255, ziel, interpolation=cv2.INTER_NEAREST), cv2.COLOR_GRAY2BGR)])
    kopf = np.full((30, reihe.shape[1], 3), 24, np.uint8)
    cv2.putText(kopf, f"Einzelbild | beste Karte: {beste[0]} (Zuverl. {beste[2]:.2f}) | gewonnene Flaeche", (8, 21),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (235, 235, 235), 1, cv2.LINE_AA)
    cv2.imwrite(os.path.join(ordner, "echt.png"), np.vstack([kopf, reihe]))
    print(f"beste Karte {beste[0]}  Zuverlaessigkeit {beste[2]:.2f}  Kontrast {beste[3]:.1f}  Flaeche {m.mean():.2f}")
    print({n: (round(r, 2), round(c, 1)) for n, k, r, c in kand})
    if "--verlauf" in sys.argv:
        print(verlauf(video, ordner, ausschnitt=aus, von=von, bis=bis))


if __name__ == "__main__":
    main()
