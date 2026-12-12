#!/bin/bash
# ONE-PLAYER mode. Double-click this file in Finder (or run ./play.command in a terminal).
# It runs in Terminal, so Terminal is the app that needs Camera + Accessibility permission.
cd "$(dirname "$0")"
./setup.sh || { read -p "Press Enter to close."; exit 1; }
.venv/bin/python -u subwaySurfers.py 2>&1 | grep -v -E '^(W0000|I0000|INFO:|WARNING: All log)'
