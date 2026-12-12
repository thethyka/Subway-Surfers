#!/bin/bash
# TWO-PLAYER mode. Double-click this file in Finder (or run ./play2p.command in a terminal).
# It runs in Terminal, so Terminal is the app that needs Camera permission.
cd "$(dirname "$0")"
./setup.sh || { read -p "Press Enter to close."; exit 1; }
# Uses your installed Google Chrome; if there isn't one, download a browser for Playwright (once).
if [ ! -d "/Applications/Google Chrome.app" ] && [ ! -f .venv/.chromium-installed ]; then
  echo "Google Chrome not found: downloading a browser for two-player mode (first run only)..."
  .venv/bin/python -m playwright install chromium && touch .venv/.chromium-installed
fi
.venv/bin/python -u twoPlayer.py 2>&1 | grep -v -E '^(W0000|I0000|INFO:|WARNING: All log)'
