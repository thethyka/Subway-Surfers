#!/bin/bash
# One-time setup: creates a local Python environment in .venv with everything the game controller needs.
# Safe to run again; it does nothing if setup is already done. Used by play.command and play2p.command.
cd "$(dirname "$0")"

if [ -x .venv/bin/python ] && .venv/bin/python -c "import mediapipe, cv2, pyautogui, playwright" 2>/dev/null; then
  exit 0
fi

echo "First run: setting things up (this takes a minute or two)..."

if command -v uv >/dev/null 2>&1; then
  # uv downloads a compatible Python by itself.
  uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt || exit 1
else
  # MediaPipe (the body tracking library) needs Python 3.9 - 3.12.
  PY=""
  for candidate in python3.12 python3.11 python3.10 python3.9 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && \
       "$candidate" -c 'import sys; sys.exit(0 if (3, 9) <= sys.version_info[:2] <= (3, 12) else 1)' 2>/dev/null; then
      PY="$candidate"; break
    fi
  done
  if [ -z "$PY" ]; then
    echo ""
    echo "[!] You need Python 3.9 - 3.12 (newer versions aren't supported by MediaPipe yet)."
    echo "    Easiest fix: install Python 3.12 from https://www.python.org/downloads/ and run this again."
    echo "    (Or install uv: https://docs.astral.sh/uv/ - it fetches the right Python automatically.)"
    exit 1
  fi
  "$PY" -m venv .venv && .venv/bin/pip install --upgrade pip >/dev/null && .venv/bin/pip install -r requirements.txt || exit 1
fi
echo "Setup complete."
