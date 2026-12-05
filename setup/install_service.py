#!/usr/bin/env python3
"""Installs (or removes) the bridge as a background service for the current user.

  python3 setup/install_service.py install     Linux: systemd user unit | macOS: launchd agent | Windows: logon task
  python3 setup/install_service.py uninstall
  python3 setup/install_service.py status
  add --no-start to install without starting it.

It refuses to install until the token and chat ID files exist (run save-token first).
Stdlib only. No root/admin needed: everything is per-user.
"""
import json
import os
import plistlib
import shutil
import subprocess
import sys

HOME = os.path.expanduser("~")
CFG = os.path.join(HOME, ".config")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRIDGE = os.path.join(HERE, "bridge.py")
NAME = "claude-telegram"
LABEL = "com.claude-telegram-bridge"
PY = sys.executable


def run(*cmd, check=True):
    """cmd: words, or ONE ready-made string (Windows: schtasks needs its own quote escaping)."""
    print("$", " ".join(cmd))
    r = subprocess.run(cmd[0] if len(cmd) == 1 and os.name == "nt" else cmd, capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    if out:
        print(out)
    if check and r.returncode:
        sys.exit("command failed (%d)" % r.returncode)
    return r


def record_claude_path():
    """Services start with a minimal PATH, so remember where `claude` is in the bridge config."""
    path = shutil.which("claude")
    if not path:
        print("WARNING: `claude` is not on PATH. Install Claude Code first, or set \"claude\" in %s/claude-telegram-bridge.json" % CFG)
        return
    cf = os.path.join(CFG, "claude-telegram-bridge.json")
    try:
        conf = json.load(open(cf))
    except (OSError, ValueError):
        conf = {}
    if not conf.get("claude"):
        conf["claude"] = path
        with open(cf, "w") as f:
            json.dump(conf, f, indent=1)
        print("Recorded claude at", path)


def linux(action, start):
    d = os.path.join(HOME, ".config", "systemd", "user")
    unit = os.path.join(d, NAME + ".service")
    if action == "install":
        os.makedirs(d, exist_ok=True)
        with open(unit, "w") as f:
            f.write("[Unit]\nDescription=Telegram bridge for Claude Code (start/resume sessions by texting the bot)\n"
                    "After=network-online.target\n\n[Service]\nType=simple\n"
                    "ExecStart=%s -I %s\nRestart=on-failure\nRestartSec=10\nMemoryMax=200M\nNoNewPrivileges=yes\n\n"
                    "[Install]\nWantedBy=default.target\n" % (PY, BRIDGE))
        run("systemctl", "--user", "daemon-reload")
        run("systemctl", "--user", "enable", *(["--now"] if start else []), NAME)
        print("\nTo keep it running when you are logged out: loginctl enable-linger", os.environ.get("USER", ""))
    elif action == "uninstall":
        run("systemctl", "--user", "disable", "--now", NAME, check=False)
        if os.path.exists(unit):
            os.remove(unit)
        run("systemctl", "--user", "daemon-reload", check=False)
    else:
        run("systemctl", "--user", "status", NAME, "--no-pager", check=False)


def macos(action, start):
    plist = os.path.join(HOME, "Library", "LaunchAgents", LABEL + ".plist")
    dom = "gui/%d" % os.getuid()
    logs = os.path.join(HOME, "Library", "Logs")
    if action == "install":
        os.makedirs(os.path.dirname(plist), exist_ok=True)
        with open(plist, "wb") as f:
            plistlib.dump({"Label": LABEL, "ProgramArguments": [PY, "-I", BRIDGE], "RunAtLoad": True,
                           "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 10,
                           "StandardOutPath": logs + "/claude-telegram.out.log",
                           "StandardErrorPath": logs + "/claude-telegram.err.log"}, f)
        run("launchctl", "bootout", dom + "/" + LABEL, check=False)   # replace an older copy
        if start:
            run("launchctl", "bootstrap", dom, plist)
    elif action == "uninstall":
        run("launchctl", "bootout", dom + "/" + LABEL, check=False)
        if os.path.exists(plist):
            os.remove(plist)
    else:
        run("launchctl", "print", dom + "/" + LABEL, check=False)


def windows(action, start):
    if action == "install":
        pyw = os.path.join(os.path.dirname(PY), "pythonw.exe")      # no console window
        pyw = pyw if os.path.exists(pyw) else PY
        # schtasks wants inner quotes written as \" (Python's list quoting would break that)
        tr = r'\"%s\" -X utf8 -I \"%s\"' % (pyw, BRIDGE)
        run('schtasks /Create /F /TN %s /SC ONLOGON /RL LIMITED /TR "%s"' % (NAME, tr))
        if start:
            run("schtasks", "/Run", "/TN", NAME)
    elif action == "uninstall":
        run("schtasks", "/End", "/TN", NAME, check=False)
        run("schtasks", "/Delete", "/F", "/TN", NAME, check=False)
    else:
        run("schtasks", "/Query", "/TN", NAME, "/V", "/FO", "LIST", check=False)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    action = args[0] if args else "status"
    if action not in ("install", "uninstall", "status"):
        sys.exit(__doc__)
    if action == "install":
        for n in ("claude-telegram-token", "claude-telegram-chat"):
            if not os.path.exists(os.path.join(CFG, n)):
                sys.exit("%s is missing. Run save-token (.sh / .command / .bat) first." % n)
        record_claude_path()
    start = "--no-start" not in sys.argv
    {"nt": windows, "darwin": macos}.get(os.name if os.name == "nt" else sys.platform, linux)(action, start)


if __name__ == "__main__":
    main()
