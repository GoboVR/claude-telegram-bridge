# Setup prompt for Claude Code

Open Claude Code on the computer that should run the bridge (Linux, macOS or Windows) and paste everything below the line.

---

Set up the Claude Telegram bridge on this computer, so I can text a Telegram bot to start and resume Claude Code sessions here.

Repo: https://github.com/GoboVR/claude-telegram-bridge (public, Python standard library only, no open port).

Rules for you:
- NEVER ask me to paste my bot token into this chat. Never read, print, `cat`, log or commit `~/.config/claude-telegram-token` or the chat-ID file, and never put a token in a command line. A script saves it; I type it hidden in my own terminal window.
- Ask before each step that installs, starts or changes something. Use question popups if you have them.
- This bridge lets my phone start Claude Code jobs that can read and edit files here. Before running anything, read `README.md`, `bridge.py` and `permtool.py` and tell me in a few lines what it can do and what needs my yes/no.

Steps:
1. Detect the OS (Linux, macOS or Windows) and check that Python 3.8+ and the `claude` CLI are installed. If one is missing, tell me how to install it and wait.
2. Clone the repo to a sensible folder (for example `~/claude-telegram-bridge`), unless it is already there.
3. Tell me how to make the bot, since only I can: in Telegram open @BotFather, send `/newbot`, pick a name, and copy the token it gives. Then wait.
4. Ask me to run the token script in my OWN terminal window (or double-click it). It asks for the token hidden, checks it with Telegram, saves it owner-only, then finds my chat ID after I send the bot a message:
   - Linux: `./save-token.sh`
   - macOS: `./save-token.command` (or double-click it in Finder; if macOS blocks it, right-click > Open)
   - Windows: `save-token.bat` (double-click, or run it in Command Prompt)
   Tell me the exact path to run, for my OS. Do not run it yourself: it needs my keyboard. Wait until I say it's done, then only check that both files exist (`ls`/`dir`, never open them).
5. Optional: ask which folders count as projects (default: every folder under my home with `.git` or `CLAUDE.md`), and whether any must be refused on this computer. Put extra projects in `~/.config/claude-telegram-projects` (`name=path` per line) and refusals in `~/.config/claude-telegram-bridge.json` as `"laptop_only": [...]`.
6. Test without Telegram: `python3 -I bridge.py --dry-run` (on Windows `py -3 -I bridge.py --dry-run`). Type a message or two and show me what it would have sent.
7. Install it as a background service for my user (no root/admin): `python3 setup/install_service.py install` (systemd user unit on Linux, launchd agent on macOS, logon task on Windows). Ask first, then start it.
8. Check whether Hearth (a home-server app manager) is installed: `command -v hearth` (Linux/macOS) or `where hearth` (Windows). If it is NOT installed, skip this step silently. If it is, ask me whether to add the bridge to Hearth so it shows in my app list. If I say yes, first run `hearth add service claude-telegram --user <my username> --title "Claude Telegram bridge" --dry-run`, show me what it would change, and only run it for real after I confirm. Read `hearth add service --help` first, since flags may differ between versions, and use the `hearth` skill if you have one. Never change other Hearth apps.
9. Have me send my bot "hello" from my phone and confirm it answers. Then show me, in a short list: how to check it's running, how to stop it, how to turn it off in an emergency (`python3 setup/install_service.py uninstall`, or revoke the token in @BotFather), and what I haven't verified.

Things to report honestly at the end: anything that failed, anything skipped, and anything you couldn't verify on this OS.
