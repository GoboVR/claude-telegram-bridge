# claude-telegram-bridge

![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Platform: Linux | macOS | Windows](https://img.shields.io/badge/platform-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey)
![Python](https://img.shields.io/badge/made%20with-Python%203-3776AB?logo=python&logoColor=white)
![AI-assisted](https://img.shields.io/badge/AI--assisted-Claude%20Code-D97757?logo=claude&logoColor=white)
![Last commit](https://img.shields.io/github/last-commit/GoboVR/claude-telegram-bridge)

> [!WARNING]
> **AI-assisted.** This project was written with an AI coding assistant and only lightly reviewed by a human.
> It lets a Telegram chat start Claude Code sessions that can read and edit files on your machine, so read the code and test it in a VM or sandbox first.

Text your Telegram bot to start and resume headless Claude Code (`claude -p`) sessions on a server. Works on Linux, macOS and Windows. Python standard library only, no open port (long polling).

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

### Easiest: let Claude Code do it
Open Claude Code on the computer that will run the bridge and paste the prompt from [SETUP-PROMPT.md](SETUP-PROMPT.md). It clones the repo, walks you through making the bot, asks you to run the token script yourself (so the token never goes through Claude), tests, and installs the service.

### By hand
1. Make a bot: in Telegram, open @BotFather, send `/newbot`, copy the token.
2. Save the token and your chat ID (hidden input; you then send the bot one message and the script finds your chat ID):

   | OS | Run |
   |---|---|
   | Linux | `./save-token.sh` |
   | macOS | `./save-token.command` (or double-click; if blocked, right-click > Open) |
   | Windows | `save-token.bat` (double-click or Command Prompt) |

   They end up in `~/.config/claude-telegram-token` and `~/.config/claude-telegram-chat` (owner-only; on Windows `C:\Users\<you>\.config\`, restricted with `icacls`). Needs Python 3.8+.
3. Try it: `python3 -I bridge.py --dry-run` (Windows: `py -3 -I bridge.py --dry-run`). Type messages on stdin; nothing is sent and no claude is started.
4. Install as a background service for your user (no root/admin): `python3 setup/install_service.py install` (add `--no-start` to not start it). Linux: systemd user unit. macOS: launchd agent `com.claude-telegram-bridge` (logs in `~/Library/Logs`). Windows: a Task Scheduler task that runs at logon. `status` and `uninstall` work the same way.

Config file `~/.config/claude-telegram-bridge.json` (all keys optional): `timeout` (seconds), `claude` (path to the CLI; the installer fills it in), `laptop_only` (project names to refuse here), `extra_note` (a sentence added to every job's system prompt).

Where things live: Linux/macOS `~/.local/state/claude-telegram/` (Windows `%LOCALAPPDATA%\claude-telegram\`): sessions, log, corrections.

Stop: Linux `systemctl --user stop claude-telegram`; macOS `launchctl bootout gui/$(id -u)/com.claude-telegram-bridge`; Windows `schtasks /End /TN claude-telegram`. Emergency off: `python3 setup/install_service.py uninstall`, or revoke the token in @BotFather.

Optional, if you use Hearth on Linux (the setup prompt checks for `hearth` and offers this): `hearth add service claude-telegram --user <your-user> --title "Claude Telegram bridge"` (try `--dry-run` first).

## Not verified
Exact `Edit(/**)` / `Read(/**)` path-rule semantics depend on the Claude Code version; check with a real run.

**macOS is NOT tested at all.** The `.command` launcher and the `launchctl` service install were written without ever running on a Mac. **Windows was only partly tested**, on a Windows 11 PC that does not have Claude Code installed, with a fake token: the dry run, single-instance lock, process-tree kill (`taskkill /T`), the loopback-TCP approval channel, `icacls` token-file permissions, `save-token.bat` and the logon task (the bridge stays up under `pythonw` with no console window) worked. Never tested on Windows: a real Telegram bot, a real `claude` run (use the native `claude.exe`, not `claude.cmd`), and whether Claude Code honours the `Read(//c/Users/...)` deny-rule form. Linux is the only fully tested platform. Please report what breaks.
