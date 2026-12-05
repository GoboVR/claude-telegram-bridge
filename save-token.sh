#!/usr/bin/env bash
# Linux: saves the Telegram bot token + chat ID (hidden input, never goes through Claude).
cd "$(dirname "$0")" || exit 1
PY="$(command -v python3 || command -v python)" || { echo "Python 3 is needed (install python3), then run this again."; exit 1; }
exec "$PY" -I setup/save_token.py
