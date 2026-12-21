# Optional extras

- **Helper model** (without `--nur-anker`): adds 30-60 s and needs ~6 GB GPU memory plus `openvino`, `openvino-genai`, `torch`, `transformers` (not in requirements.txt). Use only if the pictures leave unclear what moves where. The extra "Erlebnisstrom" in the report: use only the lines *Wahrgenommen* (perceived) and *Bewegung* (motion); ignore *Gefuehl / Erinnert / Idee*.
- **Listening line "Gehoert"**: needs Ollama running with `ollama pull lfm3-omni`. Variable `OLLAMA_URL` overrides `http://localhost:11434`. Skipped silently if unavailable.
- **Scrolling reels**: only with a browser tool you have. Pre-sort: skip tutorials, talking heads and "comment X" ads; pure design pieces are almost always under 20 s. Do not like, follow or comment. Send only the selection through the tool.
- **A or B taste trainer** (`<ROOT>/ab/`, German instructions in `ab/LIESMICH.md`): learns a person's taste from pairwise choices of short clips; heavy extra dependencies (torch, transformers). Optional; decisions and clips stay local and are not in the repo.
- **Tests** (generated videos, offline): `python <ROOT>/scripts/run.py test` must end with "36 Pruefungen, 0 fehlgeschlagen". More in `<ROOT>/tests/`.
