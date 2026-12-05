#!/usr/bin/env python3
"""Saves the Telegram bot token (and your chat ID) for the Claude Telegram bridge.

Run it through save-token.sh (Linux), save-token.command (macOS) or save-token.bat (Windows),
in your own terminal window. The token is typed hidden: it never goes through Claude, a command
line, a log or a chat. Files: ~/.config/claude-telegram-token and ~/.config/claude-telegram-chat
(owner-only). Python standard library only.
"""
import getpass
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

CFG = os.path.join(os.path.expanduser("~"), ".config")
TOKEN_FILE = os.path.join(CFG, "claude-telegram-token")
CHAT_FILE = os.path.join(CFG, "claude-telegram-chat")


def api(token, method, params=None):
    req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (token, method),
                                 json.dumps(params or {}).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def write_private(path, text):
    os.makedirs(CFG, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    if os.name == "nt":   # chmod does nothing on Windows: drop inherited rights, keep only this user
        subprocess.run(["icacls", path, "/inheritance:r", "/grant:r", os.environ.get("USERNAME", "") + ":F"],
                       capture_output=True)
    else:
        os.chmod(path, 0o600)


def ask_token():
    print("Paste your Telegram bot token (from @BotFather), then press Enter.")
    print("Nothing shows as you type or paste: that is normal.")
    token = re.sub(r"\s", "", getpass.getpass("> "))
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]{30,}", token):
        sys.exit("That doesn't look like a bot token (expected 123456:ABC...). Nothing saved.")
    return token


def find_chat(token, username):
    print("\nNow open your bot in Telegram (https://t.me/%s) and send it any message, for example /start." % username)
    input("Press Enter here when you have sent it... ")
    chats = {}
    for attempt in range(6):
        try:
            for u in api(token, "getUpdates", {"timeout": 0}).get("result", []):
                m = u.get("message") or {}
                c = m.get("chat") or {}
                if c.get("type") == "private":
                    chats[c["id"]] = (m.get("from") or {}).get("first_name") or "(no name)"
        except urllib.error.HTTPError as e:
            if e.code == 409:
                sys.exit("The bridge (or a webhook) is already using this bot. Stop the bridge service, then run this again.")
            raise
        if chats:
            break
        print("  nothing yet, waiting...")
        time.sleep(5)
    if not chats:
        sys.exit("No message found. Send your bot a message, then run this script again. (Token is saved.)")
    ids = list(chats)
    if len(ids) > 1:
        print("\nSeveral people messaged the bot:")
        for i, cid in enumerate(ids, 1):
            print("  %d) %s (id %s)" % (i, chats[cid], cid))
        pick = ids[int(input("Which one is you? number: ")) - 1]
    else:
        pick = ids[0]
        if input("\nFound a message from %s (id %s). Is that you? [y/N] " % (chats[pick], pick)).strip().lower() != "y":
            sys.exit("Not saved. Run this again once only you have messaged the bot.")
    write_private(CHAT_FILE, str(pick))
    print("Saved your chat ID to", CHAT_FILE)


def main():
    if os.path.exists(TOKEN_FILE) and input("A token is already saved. Replace it? [y/N] ").strip().lower() != "y":
        token = open(TOKEN_FILE).read().strip()
    else:
        token = ask_token()
    try:
        me = api(token, "getMe")["result"]
    except urllib.error.HTTPError as e:
        sys.exit("Telegram says that token is not valid (HTTP %s). Nothing saved." % e.code)
    except OSError:
        sys.exit("Could not reach Telegram to check the token. Check your internet and try again. Nothing saved.")
    write_private(TOKEN_FILE, token)
    print("\nToken OK: your bot is @%s. Saved to %s" % (me["username"], TOKEN_FILE))
    if os.path.exists(CHAT_FILE) and input("A chat ID is already saved. Keep it? [Y/n] ").strip().lower() != "n":
        print("Kept", CHAT_FILE)
    else:
        find_chat(token, me["username"])
    print("\nAll set. Go back to Claude Code and tell it the token is saved.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nCancelled. Nothing more was saved.")
