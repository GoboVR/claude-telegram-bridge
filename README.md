# claude-telegram-bridge

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-FCC624?logo=linux&logoColor=black)
![Python](https://img.shields.io/badge/made%20with-Python%203-3776AB?logo=python&logoColor=white)
![AI-assisted](https://img.shields.io/badge/AI--assisted-Claude%20Code-D97757?logo=claude&logoColor=white)
![Last commit](https://img.shields.io/github/last-commit/GoboVR/claude-telegram-bridge)

> [!WARNING]
> **AI-assisted.** This project was written with an AI coding assistant and only lightly reviewed by a human.
> It lets a Telegram chat start Claude Code sessions that can read and edit files on your machine, so read the code and test it in a VM or sandbox first.

Text your Telegram bot to start and resume headless Claude Code (`claude -p`) sessions on a server. Python standard library only, no open port (long polling).

## How it works
- Answers **only one chat ID**; every other sender is ignored (their numeric ID is logged, never their text).
- Safe tools (read, search, edit inside the project, `git status/diff/log`) are pre-approved. Anything else goes through a tiny MCP permission tool (`permtool.py`): the bridge texts you the exact command and waits for `yes` / `no`. Never auto-approved; no answer in 10 minutes = denied.
- One job at a time, 30 min timeout (`BRIDGE_TIMEOUT` or `timeout` in `~/.config/claude-telegram-bridge.json`).
- Sessions (name -> session ID) survive restarts in `~/.local/state/claude-telegram/sessions.json` (chmod 600).

## Automatic routing
Just write normally. A cheap router call (`claude -p`, Haiku 5.5, low effort, no tools) sees only your message, project names, and recent sessions' names and one-line topics, and picks the project and session.
- **Confident (>= 0.75):** it runs and the reply starts with the target, e.g. `→ hearth (hearth-2)`.
- **Unsure:** it asks with inline buttons and runs nothing until you tap.
- **Server questions** ("how much RAM is free?") go to a read-only `server` session in `$HOME`.
- A Telegram *reply* to a bot message goes to that message's session. Short follow-ups (4 words or fewer, within 2 hours) stay in the last session.
- Say `no, that is for X` to stop the job and move it. Corrections are logged (first 100 chars of the message) to `~/.local/state/claude-telegram/corrections.jsonl` and fed back to the router as examples.
- `/route` shows how the last message was routed. Routing only chooses folder and session: the approval rules are identical, so a misroute can't bypass them.

## Commands
`/new <project> <prompt>`, `/resume <name> <prompt>`, `/sessions`, `/projects`, `/use <project>`, `/stop`, `/status`, `/route`, `/help`. Plain text continues the last session.

Projects are the folders under `$HOME` that have `.git` or `CLAUDE.md`, plus optional `~/.config/claude-telegram-projects` (`name=path` per line). Edit `LAPTOP_ONLY` in `bridge.py` to refuse some.

## Setup
1. Put the bot token in `~/.config/claude-telegram-token` and your chat ID in `~/.config/claude-telegram-chat` (chmod 600). The token is read from the file only.
2. Edit the paths at the top of `bridge.py` (written for user `jarvis`).
3. Try it: `python3 -I bridge.py --dry-run` (type messages on stdin; nothing is sent, no claude is started).
4. Install: copy `claude-telegram.service` to `~/.config/systemd/user/`, then `systemctl --user enable --now claude-telegram`.

5. Optional, if you use Hearth: register the unit so it shows in the Hearth app list: `hearth add service claude-telegram --user <your-user> --title "Claude Telegram bridge"` (try `--dry-run` first).

Stop: `systemctl --user stop claude-telegram`. Emergency off: `systemctl --user disable --now claude-telegram`, or revoke the token in @BotFather.

## Not verified
Exact `Edit(/**)` / `Read(/**)` path-rule semantics depend on the Claude Code version; check with a real run.
