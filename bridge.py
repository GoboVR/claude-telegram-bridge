#!/usr/bin/python3 -I
"""Telegram bridge for Claude Code on jarvis. Python stdlib only.

Long-polls the Telegram Bot API, answers ONLY the owner's chat, runs headless
`claude -p` jobs, and relays permission requests (via permtool.py) to Telegram.

  bridge.py            run for real
  bridge.py --dry-run  read "messages" from stdin, print what would be sent,
                       never contact Telegram and never start claude
"""
import fcntl
import html
import json
import os
import signal
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid

HOME = "/home/jarvis"
CFG = HOME + "/.config"
STATE = HOME + "/.local/state/claude-telegram"
TMP = HOME + "/tmp/claude-telegram"
HERE = os.path.dirname(os.path.abspath(__file__))
CLAUDE = HOME + "/.local/bin/claude"
SOCK = STATE + "/perm.sock"
DRY = "--dry-run" in sys.argv

LAPTOP_ONLY = {"cleanmyvr", "jellyvr", "pipevr"}
SKIP_DIRS = {"tmp", "node_modules", "snap"}
ALLOWED = ["Read(/**)", "Grep", "Glob", "Edit(/**)", "Write(/**)",
           "Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)"]
DENIED = ["Read(//home/jarvis/.config/claude-telegram-*)", "mcp__claude-in-chrome__*"]
SYSTEM_NOTE = ("You are running headless through the user's Telegram bridge. Their CLAUDE.md rules still apply in full "
               "(no /tmp, builds on the laptop after asking, GoboVR account, no browsers). Anything outside the "
               "pre-approved tools is sent to the user's phone for yes/no, so name the exact command you need. "
               "Keep the final answer short and plain; it is read on a phone.")


def read(path):
    with open(path) as f:
        return f.read().strip()


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    try:
        with open(STATE + "/bridge.log", "a") as f:
            f.write(line + "\n")
    except OSError:
        pass
    if DRY:
        print("[log]", msg)


# ---------------------------------------------------------------- config
def load_conf():
    try:
        with open(CFG + "/claude-telegram-bridge.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


CONF = load_conf()
TIMEOUT = int(os.environ.get("BRIDGE_TIMEOUT") or CONF.get("timeout", 1800))
APPROVAL_WAIT = 600


# ---------------------------------------------------------------- telegram
class TG:
    def __init__(self):
        if DRY:
            self.token, self.chat = "dry", "1"
        else:
            self.token = read(CFG + "/claude-telegram-token")
            self.chat = read(CFG + "/claude-telegram-chat")

    def call(self, method, payload, timeout=45):
        if DRY:
            return {"ok": True, "result": []}
        req = urllib.request.Request(
            "https://api.telegram.org/bot%s/%s" % (self.token, method),
            json.dumps(payload).encode(), {"Content-Type": "application/json"})
        try:
            return json.load(urllib.request.urlopen(req, timeout=timeout))
        except urllib.error.HTTPError as e:   # never log the URL: it has the token
            log("telegram %s HTTP %s" % (method, e.code))
        except Exception as e:
            log("telegram %s failed: %s" % (method, type(e).__name__))
        return None

    def send(self, text, plain=False):
        """text is raw; escaped here unless plain=False and caller pre-escaped via html tags."""
        if DRY:
            print("[send]", text.replace("\n", "\n       "))
            return
        self.call("sendMessage", {"chat_id": self.chat, "text": text[:4096], "parse_mode": "HTML",
                                  "disable_web_page_preview": True})

    def typing(self):
        self.call("sendChatAction", {"chat_id": self.chat, "action": "typing"}, 10)

    def send_file(self, name, data, caption):
        if DRY:
            print("[file] %s (%d bytes) caption=%r" % (name, len(data), caption))
            return
        b = uuid.uuid4().hex
        parts = []
        for k, v in (("chat_id", self.chat), ("caption", caption[:900])):
            parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (b, k, v)).encode())
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"document\"; filename=\"%s\"\r\n"
                      "Content-Type: text/plain\r\n\r\n" % (b, name)).encode() + data + b"\r\n")
        parts.append(("--%s--\r\n" % b).encode())
        req = urllib.request.Request("https://api.telegram.org/bot%s/sendDocument" % self.token, b"".join(parts),
                                     {"Content-Type": "multipart/form-data; boundary=" + b})
        try:
            urllib.request.urlopen(req, timeout=60)
        except Exception as e:
            log("sendDocument failed: " + type(e).__name__)


def esc(s):
    return html.escape(s, quote=False)


def chunks(text, size=3500):
    out = []
    while len(text) > size:
        cut = text.rfind("\n", 0, size)
        cut = cut if cut > size // 2 else size
        out.append(text[:cut])
        text = text[cut:].lstrip("\n")
    out.append(text)
    return out


# ---------------------------------------------------------------- state
class State:
    def __init__(self):
        self.path = (HOME + "/tmp/claude-telegram-dry.json") if DRY else STATE + "/sessions.json"
        self.lock = threading.Lock()
        self.d = {"sessions": {}, "counters": {}, "last": None, "default_project": None, "offset": 0}
        try:
            with open(self.path) as f:
                self.d.update(json.load(f))
        except (OSError, ValueError):
            pass

    def save(self):
        with self.lock:
            tmp = self.path + ".tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(self.d, f, indent=1)
            os.replace(tmp, self.path)


def projects():
    found = {}
    try:
        for n in sorted(os.listdir(HOME)):
            p = os.path.join(HOME, n)
            if n.startswith(".") or n in SKIP_DIRS or not os.path.isdir(p):
                continue
            if os.path.isdir(p + "/.git") or os.path.isfile(p + "/CLAUDE.md"):
                found[n.lower()] = p
    except OSError:
        pass
    try:
        for line in open(CFG + "/claude-telegram-projects"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                n, p = line.split("=", 1)
                found[n.strip().lower()] = os.path.expanduser(p.strip())
    except OSError:
        pass
    return found


def ago(ts):
    s = int(time.time() - ts)
    return "%ds" % s if s < 90 else "%dm" % (s // 60) if s < 5400 else "%dh" % (s // 3600) if s < 172800 else "%dd" % (s // 86400)


# ---------------------------------------------------------------- bridge
class Bridge:
    def __init__(self):
        self.tg = TG()
        self.st = State()
        self.job = None            # dict: name, proc, id, started, stopped
        self.jlock = threading.Lock()
        self.pending = []          # approval requests, oldest first
        self.plock = threading.Lock()
        self.stop = False

    # ---- permission requests arrive here from permtool.py
    def request_approval(self, req):
        tool, inp = str(req.get("tool", "?")), req.get("input") or {}
        job = self.job
        if not job or job["id"] != req.get("job"):
            return False, "no matching job"
        if tool == "Bash" and "command" in inp:
            what = "<pre>%s</pre>" % esc(str(inp["command"])[:2500])
        else:
            what = "<pre>%s %s</pre>" % (esc(tool), esc(json.dumps(inp, indent=1)[:2500]))
        item = {"ev": threading.Event(), "ok": False, "msg": "", "what": what, "job": job["name"]}
        with self.plock:
            self.pending.append(item)
            first = len(self.pending) == 1
        if first:
            self.announce(item)
        if not item["ev"].wait(APPROVAL_WAIT):
            item.update(ok=False, msg="No answer from the user in 10 minutes.")
            self.resolve(item, False, item["msg"], quiet=False)
        return item["ok"], item["msg"]

    def announce(self, item):
        self.tg.send("❓ <b>%s wants to run:</b>\n%s\nReply <b>yes</b> or <b>no</b>." % (esc(item["job"]), item["what"]))

    def resolve(self, item, ok, msg, quiet=True):
        with self.plock:
            if item not in self.pending:
                return
            self.pending.remove(item)
            nxt = self.pending[0] if self.pending else None
        item.update(ok=ok, msg=msg)
        item["ev"].set()
        if not quiet:
            self.tg.send("⏱ Approval timed out, denied.")
        if nxt:
            self.announce(nxt)

    def answer(self, ok):
        with self.plock:
            item = self.pending[0] if self.pending else None
        if not item:
            return False
        self.resolve(item, ok, "" if ok else "The user said no on Telegram.")
        self.tg.send("✅ Approved." if ok else "🚫 Denied.")
        return True

    # ---- commands
    def handle(self, text):
        text = text.strip()
        low = text.lower()
        if low in ("yes", "y", "no", "n") and self.pending:
            self.answer(low[0] == "y")
            return
        if text.startswith("/"):
            cmd, _, rest = text.partition(" ")
            cmd = cmd.split("@")[0].lower()
            rest = rest.strip()
            fn = {"/new": self.c_new, "/resume": self.c_resume, "/sessions": self.c_sessions,
                  "/projects": self.c_projects, "/use": self.c_use, "/stop": self.c_stop,
                  "/status": self.c_status, "/help": self.c_help, "/start": self.c_help}.get(cmd)
            if fn:
                fn(rest)
            else:
                self.tg.send("Unknown command. /help")
            return
        if self.pending:
            self.tg.send("An approval is waiting. Reply <b>yes</b> or <b>no</b> (or /stop).")
            return
        # plain message: continue last session, else start in the default project
        name = self.st.d.get("last")
        if name and name in self.st.d["sessions"]:
            self.start_job(name, text)
        elif self.st.d.get("default_project"):
            self.c_new(self.st.d["default_project"] + " " + text)
        else:
            self.tg.send("No session yet. Use /new &lt;project&gt; &lt;prompt&gt; or /use &lt;project&gt;.")

    def c_help(self, _):
        self.tg.send("/new &lt;project&gt; &lt;prompt&gt;\n/resume &lt;name&gt; &lt;prompt&gt;\n/sessions\n/projects\n/use &lt;project&gt;\n"
                     "/stop\n/status\nPlain text continues the last session. yes/no answers approvals.")

    def c_projects(self, _):
        p = projects()
        self.tg.send("<b>Projects</b>\n" + "\n".join(esc(n) + (" (laptop only)" if n in LAPTOP_ONLY else "") for n in p)
                     + "\nDefault: " + esc(str(self.st.d.get("default_project"))))

    def c_use(self, rest):
        n = rest.lower()
        if n not in projects():
            return self.tg.send("Unknown project. /projects")
        if n in LAPTOP_ONLY:
            return self.tg.send("%s stays on the laptop (needs USB debugging to the headsets)." % esc(n))
        self.st.d["default_project"] = n
        self.st.save()
        self.tg.send("Default project: <b>%s</b>" % esc(n))

    def c_sessions(self, _):
        ss = sorted(self.st.d["sessions"].items(), key=lambda kv: -kv[1]["updated"])[:10]
        if not ss:
            return self.tg.send("No sessions yet.")
        self.tg.send("\n".join("<b>%s</b> %s%s, %s ago\n  %s" % (
            esc(n), esc(s["project"]), " ←last" if n == self.st.d.get("last") else "", ago(s["updated"]),
            esc(s.get("last_line", ""))) for n, s in ss))

    def c_status(self, _):
        j = self.job
        if not j:
            return self.tg.send("Idle." + (" %d approval(s) pending." % len(self.pending) if self.pending else ""))
        self.tg.send("Running <b>%s</b> for %s. Approvals pending: %d" % (esc(j["name"]), ago(j["started"]), len(self.pending)))

    def c_stop(self, _):
        j = self.job
        if not j:
            return self.tg.send("Nothing is running.")
        j["stopped"] = True
        with self.plock:
            items = list(self.pending)
        for it in items:
            self.resolve(it, False, "Stopped by the user.")
        if j.get("proc"):
            try:
                os.killpg(j["proc"].pid, signal.SIGTERM)
            except OSError:
                pass
        self.tg.send("🛑 Stopping %s." % esc(j["name"]))

    def c_new(self, rest):
        parts = rest.split(None, 1)
        if len(parts) < 2:
            return self.tg.send("Usage: /new &lt;project&gt; &lt;prompt&gt;")
        proj, prompt = parts[0].lower(), parts[1]
        if proj in LAPTOP_ONLY:
            return self.tg.send("%s stays on the laptop (needs USB debugging to the headsets). Not run." % esc(proj))
        path = projects().get(proj)
        if not path or not os.path.isdir(path):
            return self.tg.send("Unknown project. /projects")
        if self.job:
            return self.busy()
        n = self.st.d["counters"].get(proj, 0) + 1
        self.st.d["counters"][proj] = n
        name = "%s-%d" % (proj, n)
        self.st.d["sessions"][name] = {"id": str(uuid.uuid4()), "project": proj, "path": path, "created": time.time(),
                                       "updated": time.time(), "last_line": "", "started": False}
        self.st.save()
        self.start_job(name, prompt)

    def c_resume(self, rest):
        parts = rest.split(None, 1)
        if len(parts) < 2:
            return self.tg.send("Usage: /resume &lt;name&gt; &lt;prompt&gt;")
        if parts[0] not in self.st.d["sessions"]:
            return self.tg.send("No such session. /sessions")
        self.start_job(parts[0], parts[1])

    def busy(self):
        self.tg.send("⏳ <b>%s</b> is still running. Wait for it or /stop." % esc(self.job["name"]))

    # ---- jobs
    def start_job(self, name, prompt):
        with self.jlock:
            if self.job:
                return self.busy()
            s = self.st.d["sessions"][name]
            if s["project"] in LAPTOP_ONLY:
                return self.tg.send("That project stays on the laptop.")
            self.job = {"name": name, "id": uuid.uuid4().hex[:12], "started": time.time(), "proc": None, "stopped": False}
        self.st.d["last"] = name
        self.st.save()
        log("job start %s prompt_len=%d" % (name, len(prompt)))
        self.tg.send("⏳ <b>%s</b> working…" % esc(name))
        threading.Thread(target=self.run_job, args=(self.job, s, prompt), daemon=True).start()

    def run_job(self, job, s, prompt):
        cfgfile = None
        try:
            os.makedirs(TMP, exist_ok=True)
            cfgfile = "%s/mcp-%s.json" % (TMP, job["id"])
            with open(cfgfile, "w") as f:
                json.dump({"mcpServers": {"tgperm": {"command": "/usr/bin/python3", "args": ["-I", HERE + "/permtool.py"],
                                                    "env": {"TG_SOCK": SOCK, "TG_JOB": job["id"]}}}}, f)
            sess = ["--resume", s["id"]] if s.get("started") else ["--session-id", s["id"]]
            cmd = [CLAUDE, "-p", "--output-format", "json"] + sess + [
                "--strict-mcp-config", "--mcp-config", cfgfile,
                "--permission-prompt-tool", "mcp__tgperm__approve",
                "--allowedTools", ",".join(ALLOWED), "--disallowedTools", ",".join(DENIED),
                "--append-system-prompt", SYSTEM_NOTE]
            if DRY:
                print("[would run] cwd=%s %s  (prompt via stdin, %d chars)" % (s["path"], " ".join(cmd[:6]), len(prompt)))
                print("            allowed:", ALLOWED)
                self.finish(job, s, "(dry run: no claude started)", False)
                return
            env = dict(os.environ, TG_BRIDGE="1")
            proc = subprocess.Popen(cmd, cwd=s["path"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, start_new_session=True, text=True)
            job["proc"] = proc
            threading.Thread(target=self.typing_loop, args=(job,), daemon=True).start()
            timer = threading.Timer(TIMEOUT, self.timeout, args=(job,))
            timer.start()
            out, err = proc.communicate(prompt)
            timer.cancel()
            if job.get("timedout"):
                return self.finish(job, s, "Timed out after %d min and was stopped." % (TIMEOUT // 60), True)
            if job["stopped"]:
                return self.finish(job, s, "Stopped.", True)
            try:
                d = json.loads(out)
                text = str(d.get("result") or "(empty answer)")
                bad = bool(d.get("is_error")) or proc.returncode != 0
                if d.get("session_id") and d["session_id"] != s["id"]:
                    s["id"] = d["session_id"]
                s["started"] = True
            except ValueError:
                text, bad = "claude exited %s: %s" % (proc.returncode, (err or out or "no output")[-500:]), True
            self.finish(job, s, text, bad)
        except Exception as e:
            log("job error %s: %s" % (job["name"], type(e).__name__))
            self.finish(job, s, "Bridge error: %s" % type(e).__name__, True)
        finally:
            if cfgfile and os.path.exists(cfgfile):
                os.remove(cfgfile)

    def typing_loop(self, job):
        while self.job is job:
            self.tg.typing()
            time.sleep(5)

    def timeout(self, job):
        job["timedout"] = True
        try:
            os.killpg(job["proc"].pid, signal.SIGTERM)
        except OSError:
            pass

    def finish(self, job, s, text, bad):
        with self.plock:
            items = list(self.pending)
        for it in items:
            self.resolve(it, False, "Job ended.")
        s["updated"] = time.time()
        lines = [l for l in text.strip().splitlines() if l.strip()]
        s["last_line"] = (lines[-1] if lines else "")[:80]
        self.st.save()
        self.job = None
        log("job end %s bad=%s chars=%d" % (job["name"], bad, len(text)))
        head = "%s <b>%s</b>\n" % ("❌" if bad else "✅", esc(job["name"]))
        if len(text) > 14000:
            self.tg.send(head + esc(text[:1500]) + "\n… (full answer attached)")
            self.tg.send_file(job["name"] + ".txt", text.encode(), job["name"])
            return
        for i, c in enumerate(chunks(text)):
            self.tg.send((head if i == 0 else "") + esc(c))

    # ---- main loop
    def poll(self):
        while not self.stop:
            r = self.tg.call("getUpdates", {"offset": self.st.d["offset"], "timeout": 30,
                                            "allowed_updates": ["message"]}, 45)
            if not r or not r.get("ok"):
                time.sleep(5)
                continue
            for u in r["result"]:
                self.st.d["offset"] = u["update_id"] + 1
                m = u.get("message") or {}
                chat = m.get("chat") or {}
                if str(chat.get("id")) != self.tg.chat or chat.get("type") != "private":
                    log("ignored sender id=%s" % (m.get("from") or {}).get("id"))
                    continue
                if m.get("text"):
                    self.handle(m["text"])
            self.st.save()


class PermHandler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            req = json.loads(self.rfile.readline().decode())
            ok, msg = BRIDGE.request_approval(req)
        except Exception as e:
            ok, msg = False, "bridge error: " + type(e).__name__
        self.wfile.write((json.dumps({"allow": ok, "message": msg}) + "\n").encode())


class Srv(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main():
    global BRIDGE
    os.makedirs(STATE, mode=0o700, exist_ok=True)
    lock = open(STATE + "/bridge.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("another bridge is already running")
    BRIDGE = Bridge()
    if os.path.exists(SOCK):
        os.remove(SOCK)
    srv = Srv(SOCK, PermHandler)
    os.chmod(SOCK, 0o600)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def bye(*_):
        BRIDGE.stop = True
        j = BRIDGE.job
        if j and j.get("proc"):
            try:
                os.killpg(j["proc"].pid, signal.SIGTERM)
            except OSError:
                pass
        log("stopping")
        os._exit(0)
    signal.signal(signal.SIGTERM, bye)
    signal.signal(signal.SIGINT, bye)
    log("bridge started%s timeout=%ds" % (" dry-run" if DRY else "", TIMEOUT))
    if DRY:
        print("dry-run: type messages; empty line or EOF quits")
        for line in sys.stdin:
            BRIDGE.handle(line.rstrip("\n"))
            time.sleep(0.3)
        time.sleep(1)
        return
    BRIDGE.poll()


if __name__ == "__main__":
    main()
