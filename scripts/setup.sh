#!/usr/bin/env sh
# video-sense setup for macOS / Linux: finds a system Python and runs setup.py
here="$(cd "$(dirname "$0")" && pwd)"
for p in python3 python; do
  if command -v "$p" >/dev/null 2>&1; then exec "$p" "$here/setup.py" "$@"; fi
done
echo "Python 3.9+ not found. Install it first (e.g. brew install python / sudo apt install python3 python3-venv)." >&2
exit 1
