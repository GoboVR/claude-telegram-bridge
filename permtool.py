#!/usr/bin/env python3
"""Tiny MCP stdio server giving Claude Code a live permission-prompt tool.

Claude Code (headless, --permission-prompt-tool mcp__tgperm__approve) calls the
`approve` tool whenever something is not on the allowed list. We forward the
request to the bridge over a unix socket (TCP on loopback on Windows); the bridge asks the user on Telegram
and answers allow/deny. Fails closed: any error means deny. Stdlib only.
"""
import json
import os
import socket
import sys

SOCK = os.environ.get("TG_SOCK", "")
JOB = os.environ.get("TG_JOB", "")
SECRET = os.environ.get("TG_SECRET", "")
WAIT = int(os.environ.get("TG_APPROVAL_WAIT", "660"))


def ask(tool, tool_input):
    try:
        if SOCK.startswith("127.0.0.1:"):   # TCP on loopback (Windows)
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(WAIT)
            s.connect(("127.0.0.1", int(SOCK.rsplit(":", 1)[1])))
        else:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(WAIT)
            s.connect(SOCK)
        s.sendall((json.dumps({"job": JOB, "tool": tool, "input": tool_input, "secret": SECRET}) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
        s.close()
        r = json.loads(buf.decode() or "{}")
        return bool(r.get("allow")), str(r.get("message") or "")
    except Exception as e:  # fail closed
        return False, "approval channel failed: " + type(e).__name__


def reply(i, result=None, error=None):
    m = {"jsonrpc": "2.0", "id": i}
    if error:
        m["error"] = error
    else:
        m["result"] = result
    sys.stdout.write(json.dumps(m) + "\n")
    sys.stdout.flush()


TOOL = {
    "name": "approve",
    "description": "Ask the user on Telegram whether a tool call may run.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "tool_name": {"type": "string"},
            "input": {"type": "object"},
            "tool_use_id": {"type": "string"},
        },
        "required": ["tool_name", "input"],
    },
}


def main():
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")   # Windows: no \r\n in the JSON lines
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except ValueError:
            continue
        method, i = req.get("method"), req.get("id")
        if i is None:  # notification
            continue
        if method == "initialize":
            reply(i, {
                "protocolVersion": req.get("params", {}).get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "tgperm", "version": "1.0"},
            })
        elif method == "tools/list":
            reply(i, {"tools": [TOOL]})
        elif method == "tools/call":
            args = (req.get("params") or {}).get("arguments") or {}
            tool_input = args.get("input") if isinstance(args.get("input"), dict) else {}
            ok, msg = ask(str(args.get("tool_name", "?")), tool_input)
            if ok:
                out = {"behavior": "allow", "updatedInput": tool_input}
            else:
                out = {"behavior": "deny", "message": msg or "The user said no on Telegram."}
            reply(i, {"content": [{"type": "text", "text": json.dumps(out)}]})
        elif method == "ping":
            reply(i, {})
        else:
            reply(i, error={"code": -32601, "message": "method not found"})


if __name__ == "__main__":
    main()
