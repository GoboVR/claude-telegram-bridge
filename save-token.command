#!/usr/bin/env bash
# macOS: double-click in Finder (or run in Terminal). Saves the Telegram bot token + chat ID
# (hidden input, never goes through Claude). If macOS blocks it: right-click > Open.
cd "$(dirname "$0")" || exit 1
PY="$(command -v python3 || command -v python)"
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
  echo "Python 3 is needed. Run 'xcode-select --install' (or install from python.org), then open this again."
  read -r -p "Press Enter to close. " _; exit 1
fi
"$PY" -I setup/save_token.py
read -r -p "Press Enter to close. " _
