# video-sense

Tools that let a language model (here: Claude) understand a video **as a whole** instead of frame by frame: flow, motion, pacing, cut rhythm, sound and mood. The program measures the facts and prepares images; the interpretation is left to the model.

Code comments and the program's output are in German.

## Install as a skill

video-sense ships as an [Agent Skill](https://agentskills.io) (`skills/video-sense/SKILL.md`), so an AI coding agent can measure and describe videos for you. Prerequisites: Python 3.9+, `ffmpeg` (required), `yt-dlp` (only for links), optionally Ollama with `lfm3-omni`.

**Claude Code (plugin, recommended)**

```
/plugin marketplace add clean09/video-sense
/plugin install video-sense@video-sense
```

**Claude Code (manual)**: clone the whole repository (the skill uses the scripts next to it) and link or copy the skill folder:

```
git clone https://github.com/clean09/video-sense ~/video-sense
ln -s ~/video-sense/skills/video-sense ~/.claude/skills/video-sense      # personal skill (all projects)
# or: .claude/skills/video-sense inside a project; Windows: mklink /D or copy the folder
```

If you copy instead of link, keep the repository where it is and tell the agent its path; the skill finds the scripts at `<skill folder>/../..`.

**Other tools** (OpenAI Codex, GitHub Copilot, Cursor and others that read the open SKILL.md format): clone the repository and point the tool's skills folder at `skills/video-sense`, for example `~/.agents/skills/` or `.agents/skills/` (Codex), `.github/skills/` or `~/.copilot/skills/` (Copilot), `.cursor/skills/` (Cursor). Check your tool's documentation for the current path.

**Setup (once, any of the routes)**

```
python scripts/setup.py          # Windows: py scripts\setup.py   (or scripts\setup.ps1; macOS/Linux: sh scripts/setup.sh)
python scripts/run.py <video file or link> --nur-anker
```

`setup.py` creates `.venv`, installs `requirements.txt` and checks for ffmpeg, yt-dlp and Ollama. `run.py` is the single command on every OS; extra modes: `run.py bewegung ...` (hidden shapes), `run.py echt ...`, `run.py test`. Set `VIDEO_SENSE_OUT` to change the output folder.

## What it measures

- **Cuts and rhythm:** scenes, cut intervals, a motion curve as the video's "pulse" (`anker.py`, `erleben.py`)
- **Sound:** tempo (BPM), cuts on the beat, audio measurements, transcript with word timestamps (faster-whisper), and optionally a rough listening description from a local model in Ollama (`klang.py`)
- **Images to look at:** timeline, frame strips per scene, frames around every cut, motion trails
- **Hidden shapes** (`bewegungsbild.py`): text or images that exist only in the motion or flicker of noise and cannot be seen in any single frame. Maps for motion direction, steadiness and flicker; a verdict based on a split-half test (do both halves of the video show the same thing?) and a visibility check (is the area invisible in a single frame?).

## Usage

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python erleben.py <video file or link> --nur-anker
```

The output folder then contains `bericht.md` (report) and `zeitachse.png` (timeline). TikTok and Instagram links are downloaded with `yt-dlp` (must be on the PATH); `ffmpeg` is required as well.

Options: `--ohne-sprache` (skip transcript), `--ohne-klang` (skip listening model), `--ohne-verborgen` (skip hidden-shape search), `--song "Title - Artist"`.

Hidden shapes on their own: `python bewegungsbild.py <video> <folder> [--ausschnitt x,y,w,h] [--von s] [--bis s] [--verlauf]`

## A or B

The `ab/` folder contains a small program that learns taste: two short clips play side by side and you pick the better one. Instructions (German) in [`ab/LIESMICH.md`](ab/LIESMICH.md). Decisions, clips and source videos are not part of the repository.

## Tests

```
.venv\Scripts\python tests\test_anker.py
.venv\Scripts\python tests\test_bewegungsbild.py
.venv\Scripts\python tests\test_wechselbild.py
.venv\Scripts\python tests\test_wandern.py
.venv\Scripts\python tests\test_stufen.py
```

The noise tests generate their own videos. Measured scores (overlap of the found shape with the true shape, intersection over union): solid shapes 0.88 to 0.99; text reliable from about 60 px letter height, 0.66 to 0.81 at 30 px; lines thinner than 10 px around 0.6 when hidden by motion; flicker in alternating phase is lost when the recording has fewer frames per second than the flicker. No false alarms on 37 ordinary short videos.

## Limitations

- Developed and tested on Windows with Python 3.10+. macOS and Linux are expected to work but have had less testing.
- The helper model (without `--nur-anker`) and the A-or-B embeddings additionally need OpenVINO or PyTorch and download models.
- The program cannot really listen: music is only known as tempo, loudness and a rough category.

License: MIT
