# VideoErleben

Werkzeuge, mit denen ein Sprachmodell (hier Claude) ein Video **als Ganzes** verstehen kann statt Bild für Bild: Ablauf, Bewegung, Tempo, Schnittrhythmus, Ton und Stimmung. Das Programm misst die Fakten und legt Bilder an, das Deuten macht das Modell selbst.

## Was es misst

- **Schnitte und Rhythmus:** Szenen, Schnittabstände, Bewegungskurve als „Puls“ des Videos (`anker.py`, `erleben.py`)
- **Ton:** Tempo (BPM), Schnitte auf dem Beat, Klang-Messwerte, Transkript mit Wortzeiten (faster-whisper), optional eine grobe Hör-Einordnung über ein lokales Modell in Ollama (`klang.py`)
- **Bilder zum Ansehen:** Zeitachse, Bildfolgen je Szene, Bilder um jeden Schnitt, Bewegungsspuren
- **Versteckte Formen** (`bewegungsbild.py`): Schrift oder Bilder, die nur in der Bewegung oder im Flimmern von Rauschen stecken und in keinem Einzelbild zu sehen sind. Karten für Bewegungsrichtung, Stetigkeit und Flimmern; ein Urteil per Halbierungsprobe (zeigen beide Videohälften dasselbe?) und Sichtbarkeitsprüfung (ist die Fläche im Einzelbild unsichtbar?).

## Benutzen

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python erleben.py <Videodatei oder Link> --nur-anker
```

Am Ende stehen `bericht.md` und `zeitachse.png` im Ausgabeordner. Links von TikTok und Instagram lädt es mit `yt-dlp` (muss im PATH liegen), ebenso braucht es `ffmpeg`.

Schalter: `--ohne-sprache`, `--ohne-klang`, `--ohne-verborgen`, `--song "Titel - Künstler"`.

Versteckte Formen einzeln: `python bewegungsbild.py <video> <ordner> [--ausschnitt x,y,b,h] [--von s] [--bis s] [--verlauf]`

## A oder B

Im Ordner `ab/` liegt ein kleines Programm, das Geschmack lernt: Zwei kurze Clips laufen nebeneinander, man wählt den besseren. Anleitung in [`ab/LIESMICH.md`](ab/LIESMICH.md). Entscheidungen, Clips und Quellvideos sind nicht im Repo.

## Tests

```
.venv\Scripts\python tests\test_anker.py
.venv\Scripts\python tests\test_bewegungsbild.py
.venv\Scripts\python tests\test_wechselbild.py
.venv\Scripts\python tests\test_wandern.py
.venv\Scripts\python tests\test_stufen.py
```

Die Rauschtests erzeugen ihre Videos selbst. Gemessene Treffer (Überdeckung der gefundenen mit der wahren Form): flächige Formen 0,88 bis 0,99; Schrift ab etwa 60 px sicher, 30 px 0,66 bis 0,81; Linien unter 10 px bei Bewegung um 0,6; Flimmern im Gegentakt geht verloren, wenn die Aufnahme weniger Bilder pro Sekunde hat als das Flimmern. An 37 normalen Reels kein Fehlalarm.

## Grenzen

- Entwickelt und getestet unter Windows mit Python 3.10+.
- Das Hilfsmodell (ohne `--nur-anker`) und die A-oder-B-Vektoren brauchen zusätzlich OpenVINO bzw. PyTorch und laden Modelle nach.
- Hören kann das Programm nicht wirklich: Musik ist nur als Takt, Lautstärke und grobe Einordnung bekannt.

Lizenz: MIT
