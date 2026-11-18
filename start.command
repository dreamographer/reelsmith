#!/bin/bash
# macOS: double-click to start Reelsmith.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
exec python3 start.py
