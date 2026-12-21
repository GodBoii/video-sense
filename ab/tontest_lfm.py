"""Testet ein Ton-Modell in Ollama an den WAV-Dateien in ab/tontest.

Aufruf: python ab/tontest_lfm.py [modell]
Schreibt ab/tontest/<name>.<modell>.txt
"""
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

MODELL = sys.argv[1] if len(sys.argv) > 1 else "lfm3-omni"
ORDNER = Path(__file__).parent / "tontest"
FRAGE = (
    "Listen to this audio from a short video. Describe the sound precisely: "
    "Is there music, speech or both? Genre, tempo, instruments, the character of "
    "the sound (for example dark, warm, harsh, soft), and what changes over time "
    "(drops, breaks, build-ups) with rough timestamps. Do not invent anything."
)


def frage(wav: Path) -> str:
    b64 = base64.b64encode(wav.read_bytes()).decode()
    koerper = {
        "model": MODELL,
        "temperature": 0.2,
        "max_tokens": 400,
        "modalities": ["text"],
        "messages": [{
            "role": "user",
            "content": [
                {"type": "input_audio", "input_audio": {"data": b64, "format": "wav"}},
                {"type": "text", "text": FRAGE},
            ],
        }],
    }
    anfrage = urllib.request.Request(
        "http://localhost:11434/v1/chat/completions",
        data=json.dumps(koerper).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(anfrage, timeout=600) as antwort:
        daten = json.loads(antwort.read())
    return daten["choices"][0]["message"].get("content") or json.dumps(daten)[:800]


for wav in sorted(ORDNER.glob("*.wav")):
    start = time.time()
    try:
        text = frage(wav)
    except Exception as fehler:  # noqa: BLE001
        text = f"FEHLER: {fehler}"
        if hasattr(fehler, "read"):
            text += " " + fehler.read().decode(errors="replace")[:500]
    dauer = time.time() - start
    ziel = ORDNER / f"{wav.stem}.{MODELL.replace(':', '-')}.txt"
    ziel.write_text(text, encoding="utf-8")
    print(f"=== {wav.stem} ({dauer:.0f} s)\n{text}\n")
