"""Ping a pad on the deck: its app is done or wants you. Meant for app hooks, so it's quick and never fails loudly.

    pythonw ping_deck.py <pad id>               ping one pad (e.g. claude, chatgpt, terminal)
    pythonw ping_deck.py auto                   for Claude Code hooks: "terminal" when Claude Code runs in a terminal,
                                                "claude" when it runs inside the Claude app
    pythonw ping_deck.py <pad id> -- <command>  run another command first (to keep an app's own notify hook working)

A Claude Code hook also says what happened (on stdin): finished, or needs you, and in which project; the deck's
island shows it. The deck key is read from %USERPROFILE%\\.homedeck\\.deck-key, so it never has to be written into a hook.
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

args = sys.argv[1:]
CODEX = "--" in args  # an app's notify command (Codex): it passes nothing on stdin
if "--" in args:  # an app's own notify command comes first, unchanged, with whatever the app passes after it
    cut = args.index("--")
    try:
        subprocess.Popen(args[cut + 1:])
    except OSError:
        pass
    args = args[:cut]  # the rest was the app's command
pad = args[0] if args else "auto"
if pad == "auto":
    pad = "terminal" if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "cli" else "claude"


def hook_says():
    """What a Claude Code hook passed on stdin, if anything: read for at most half a second, so a ping never waits."""
    if CODEX or sys.stdin is None or sys.stdin.isatty():
        return {}
    got = []
    reader = threading.Thread(target=lambda: got.append(sys.stdin.readline(200000)), daemon=True)
    reader.start(); reader.join(0.5)
    try:
        h = json.loads(got[0]) if got else {}
    except ValueError:
        return {}
    if not isinstance(h, dict):
        return {}
    return {"event": str(h.get("hook_event_name") or "")[:40], "message": str(h.get("message") or "")[:300],
            "project": Path(str(h.get("cwd") or "")).name[:80], "session": str(h.get("session_id") or "")[:40]}


body = json.dumps(hook_says()).encode()
try:
    key = (Path.home() / ".homedeck" / ".deck-key").read_text().strip()
except OSError:
    sys.exit()  # no deck set up here
for attempt in range(2):  # one retry, in case the helper is mid-restart (hooks allow 5 s in all)
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:8765/ping/{pad}?k={key}", data=body, method="POST",
                                                      headers={"Content-Type": "application/json"}), timeout=1.5)
        break
    except urllib.error.HTTPError:
        break  # the helper answered (wrong key or unknown pad): retrying won't change that
    except Exception:
        if attempt == 0:
            time.sleep(1)  # helper not reachable; after the retry, give up quietly so the app is never held up
