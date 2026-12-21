"""Satz-Paare fuer den Modus "Satz gegen Satz" im A-oder-B-Programm.

  python saetze.py erzeugen       -> ab/saetze.json  (zwei Beschreibungen pro Clip, vom lokalen Videomodell)
  python saetze.py uebernehmen    -> profil/beispiele.json  (die vom Nutzer gewaehlten Saetze)

Die gewaehlten Saetze liest der Erlebnisstrom (strom.py) als Vorbild dafuer, wie der Nutzer ein Video erlebt.
"""
import json
import random
import re
import sys
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent
AB = PROJEKT / "ab"

# Drei Blickwinkel; pro Clip werden zwei davon gegeneinander gestellt.
WINKEL = {
    "tempo": "wie sich Tempo und Rhythmus anfuehlen (Druck, Zug, Ruhe, Stocken)",
    "stimmung": "welche Stimmung der Moment hat (ein Gefuehl, keine Aufzaehlung)",
    "bild": "woran der Moment erinnert (ein Vergleich aus dem Alltag oder ein inneres Bild)",
}


def erzeugen():
    import openvino as ov
    import openvino_genai as ov_genai
    from strom import MODELL, lies_frames, zielgroesse
    import subprocess

    clips = json.loads((AB / "clips.json").read_text(encoding="utf-8"))
    ziel = AB / "saetze.json"
    fertig = json.loads(ziel.read_text(encoding="utf-8")) if ziel.exists() else []
    schon = {s["clip"] for s in fertig}
    pipe = ov_genai.VLMPipeline(str(MODELL), "GPU")
    rnd = random.Random(7)
    for c in clips:
        if c["id"] in schon:
            continue
        pfad = AB / "clips" / f"{c['id']}.mp4"
        b, h = (int(x) for x in re.findall(r"\d+", subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
             "-of", "csv=p=0", str(pfad)], capture_output=True, text=True, check=True).stdout)[:2])
        dauer = c["ende"] - c["start"]
        zb, zh = zielgroesse(b, h, 448)
        frames = lies_frames(pfad, 0, dauer, 24, zb, zh)
        md = ov_genai.VideoMetadata()
        md.fps = len(frames) / dauer
        md.frames_indices = list(range(len(frames)))
        prompt = ("Du siehst einen kurzen Clip aus einem Design-Video. Schreibe drei verschiedene Saetze auf Deutsch, "
                  "jeder hoechstens 16 Woerter, konkret und ohne Floskeln. Jeder Satz beschreibt denselben Clip aus einem anderen Blickwinkel:\n"
                  + "\n".join(f"{k.upper()}: {v}" for k, v in WINKEL.items())
                  + "\nAntworte genau in diesem Format mit den drei Zeilen TEMPO:, STIMMUNG:, BILD:.")
        roh = pipe.generate(prompt, videos=[ov.Tensor(frames)], videos_metadata=[md], max_new_tokens=160,
                            do_sample=True, temperature=0.7, top_p=0.9).texts[0]
        saetze = {}
        for k in WINKEL:
            m = re.search(rf"{k}\s*:\s*(.+)", roh, re.I)
            if m:
                saetze[k] = m.group(1).strip(" *\"")
        if len(saetze) < 2:
            print(f"uebersprungen (Antwort unbrauchbar): {c['id']}")
            continue
        x, y = rnd.sample(sorted(saetze), 2)
        fertig.append({"clip": c["id"], "a": saetze[x], "b": saetze[y], "quelle_a": f"modell:{x}", "quelle_b": f"modell:{y}"})
        ziel.write_text(json.dumps(fertig, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{c['id']}: {x} gegen {y}")
    print(f"{len(fertig)} Satz-Paare in {ziel}")


def uebernehmen():
    pfad = AB / "entscheidungen.jsonl"
    gueltig = []
    if pfad.exists():
        for zeile in pfad.read_text(encoding="utf-8").splitlines():
            try:
                z = json.loads(zeile)
            except json.JSONDecodeError:
                continue
            if z.get("modus") != "satz":
                continue
            if z.get("zurueck"):
                if gueltig:
                    gueltig.pop()
            else:
                gueltig.append(z)
    gewaehlt = []
    for z in gueltig:
        text = {"a": z.get("text_a"), "b": z.get("text_b")}.get(z.get("wahl"))
        if text and text not in gewaehlt:
            gewaehlt.append(text)
    (PROJEKT / "profil").mkdir(exist_ok=True)
    (PROJEKT / "profil" / "beispiele.json").write_text(json.dumps(gewaehlt, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(gewaehlt)} gewaehlte Saetze nach profil/beispiele.json uebernommen")


if __name__ == "__main__":
    befehl = sys.argv[1] if len(sys.argv) > 1 else ""
    if befehl == "erzeugen":
        erzeugen()
    elif befehl == "uebernehmen":
        uebernehmen()
    else:
        sys.exit(__doc__)
