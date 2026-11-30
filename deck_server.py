r"""Home Deck helper.

Opens apps on this PC when a PC pad on the Echo is tapped. The deck pages
themselves live on the Echo (sync_echo.py copies them there), so the Echo
works with this PC off. It only opens what is listed in pads.json, and only
for requests that carry the secret key in %USERPROFILE%\.homedeck\.deck-key.

Run:  python deck_server.py
(At login it starts hidden via a Startup shortcut; its log is then %USERPROFILE%\.homedeck\deck.log.)
"""
import ctypes
import io
import json
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import threading
import unicodedata
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

HERE = Path(__file__).parent
PORT = 8765

# The deck key, the Spotify sign-in, Claude usage, the log and the cover picture live in a folder on this PC only
# (%USERPROFILE%\.homedeck), not next to the code, which may be in a folder OneDrive or Dropbox uploads.
# (Not AppData\Local: Python from the Microsoft Store / Python Install Manager gets a private copy of that folder,
# so files put there by other programs can be invisible to it.)
DATA = Path.home() / ".homedeck"
DATA.mkdir(parents=True, exist_ok=True)
for _name in (".deck-key", ".spotify-token", "usage.json", "deck.log", "nowplaying-art.bin"):
    if (HERE / _name).exists() and not (DATA / _name).exists():  # move them from where older versions kept them
        try:
            shutil.move(str(HERE / _name), str(DATA / _name))
        except OSError:
            pass

PADS = json.loads((HERE / "pads.json").read_text(encoding="utf-8"))
# your own settings (weather place, calendar links, adb); settings.example.json is the template. settings.json can sit
# in %USERPROFILE%\.homedeck (best if this folder is synced to the cloud: it holds your calendar links) or here.
SETTINGS_FILE = next((f for f in (DATA / "settings.json", HERE / "settings.json") if f.exists()), HERE / "settings.example.json")
SETTINGS = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
ALL = PADS["left"] + PADS["right"]
PC_PADS = [p for p in ALL if "pc" in p]
ACTIONS = {p["id"]: p["pc"] for p in PC_PADS}
WINDOWS = {p["id"]: p["window"].lower() for p in PC_PADS if p.get("window")}  # program to bring to the front
REUSE = {p["id"] for p in PC_PADS if p.get("reuse") and p.get("window")}  # bring back the open window instead of opening another
assert len(ACTIONS) == len(PC_PADS), "every PC pad needs its own unique id"
assert all(p["url"].startswith("https://") or (HERE / p["url"]).is_file() for p in ALL if "pc" not in p), "Echo pads need an https:// link or a page in this folder"

# Windows virtual-key codes for the media buttons under the clock
MEDIA_KEYS = {"prev": 0xB1, "play": 0xB3, "next": 0xB0, "voldown": 0xAE, "volup": 0xAF, "mute": 0xAD}


def press(vk):
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, 2, 0)  # 2 = key up


# Bringing an opened app to the front. Windows doesn't let a background program (this helper) put another app's
# window in front, so apps opened from the deck could appear behind whatever you were using. After opening one,
# the helper finds its window (by the pad's "window": the program name, like "Obsidian.exe") and pulls it forward.
from ctypes import wintypes as _wt
_u32, _k32 = ctypes.windll.user32, ctypes.windll.kernel32
_EnumProc = ctypes.WINFUNCTYPE(_wt.BOOL, _wt.HWND, _wt.LPARAM)
for _f, _args in {"GetWindowThreadProcessId": [_wt.HWND, ctypes.c_void_p], "IsWindowVisible": [_wt.HWND], "GetWindowTextLengthW": [_wt.HWND],
                  "GetWindow": [_wt.HWND, _wt.UINT], "GetWindowLongW": [_wt.HWND, ctypes.c_int], "IsIconic": [_wt.HWND],
                  "ShowWindow": [_wt.HWND, ctypes.c_int], "BringWindowToTop": [_wt.HWND], "SetForegroundWindow": [_wt.HWND],
                  "SetWindowPos": [_wt.HWND, _wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, _wt.UINT],
                  "AttachThreadInput": [_wt.DWORD, _wt.DWORD, _wt.BOOL], "EnumWindows": [_EnumProc, _wt.LPARAM],
                  "SendMessageTimeoutW": [_wt.HWND, _wt.UINT, _wt.WPARAM, _wt.LPARAM, _wt.UINT, _wt.UINT, ctypes.c_void_p]}.items():
    getattr(_u32, _f).argtypes = _args  # 64-bit window handles must not be cut down to 32 bits
_u32.GetWindowThreadProcessId.restype = _wt.DWORD
_k32.OpenProcess.argtypes, _k32.OpenProcess.restype = [_wt.DWORD, _wt.BOOL, _wt.DWORD], _wt.HANDLE
_k32.QueryFullProcessImageNameW.argtypes = [_wt.HANDLE, _wt.DWORD, _wt.LPWSTR, ctypes.POINTER(_wt.DWORD)]
_k32.CloseHandle.argtypes = [_wt.HANDLE]


class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", _wt.UINT), ("dwTime", _wt.DWORD)]


def last_input():
    """When the last key or click happened (any program's), in ms since Windows started."""
    li = _LastInput(ctypes.sizeof(_LastInput), 0)
    _u32.GetLastInputInfo(ctypes.byref(li))
    return li.dwTime
_u32.GetForegroundWindow.restype = _wt.HWND
_u32.GetWindow.restype = _wt.HWND


def _exe_of(hwnd):
    pid = _wt.DWORD()
    _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = _k32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(32768), _wt.DWORD(32768)  # room for very long install paths
        ok = _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
        return buf.value.rsplit("\\", 1)[-1].lower() if ok else ""
    finally:
        _k32.CloseHandle(h)


def app_windows(exe):
    """The app's main windows, frontmost first (visible, titled, not tool windows)."""
    found = []

    def each(hwnd, _):
        if _u32.IsWindowVisible(hwnd) and _u32.GetWindowTextLengthW(hwnd) and not _u32.GetWindow(hwnd, 4) \
                and not (_u32.GetWindowLongW(hwnd, -20) & 0x80) and _exe_of(hwnd) == exe:  # no owner, not WS_EX_TOOLWINDOW
            found.append(hwnd)
        return True
    _u32.EnumWindows(_EnumProc(each), 0)
    return found


def to_front(hwnd):
    if _u32.IsIconic(hwnd):
        # un-minimise the way the taskbar does (WM_SYSCOMMAND, SC_RESTORE), then let the animation finish
        _u32.SendMessageTimeoutW(hwnd, 0x0112, 0xF120, 0, 0x2, 1000, None)
        time.sleep(0.3)
    me, fg = _k32.GetCurrentThreadId(), _u32.GetWindowThreadProcessId(_u32.GetForegroundWindow(), None)
    target = _u32.GetWindowThreadProcessId(hwnd, None)
    # joining the input of the app in front lets this helper hand the focus over (the usual way around the rule)
    for t in {fg, target} - {me}:
        _u32.AttachThreadInput(me, t, True)
    # Windows only lets the program that sent the last key or click choose the front window, so the helper
    # "presses" key 0xE8, which no keyboard has and no app reacts to (unlike the usual trick, Alt, which opens menus)
    _u32.keybd_event(0xE8, 0, 0, 0)
    _u32.keybd_event(0xE8, 0, 2, 0)
    _u32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x3)   # HWND_TOPMOST for a moment (SWP_NOMOVE | SWP_NOSIZE)...
    _u32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x43)  # ...then back to normal, now on top (| SWP_SHOWWINDOW)
    _u32.BringWindowToTop(hwnd)
    _u32.SetForegroundWindow(hwnd)
    for t in {fg, target} - {me}:
        _u32.AttachThreadInput(me, t, False)
    return _u32.GetForegroundWindow() == hwnd


def keep_in_front(hwnd, was_front):
    """Bring hwnd to the front. For 2.5 s, if the window that was in front before takes the focus back on its own
    (Brave does this), put hwnd back. The moment you press a key or click anything, it stops and leaves you alone.
    Returns True (in front), False (couldn't) or None (you did something else meanwhile)."""
    for _ in range(3):
        if to_front(hwnd):
            break
        time.sleep(0.2)
    else:
        return False
    mark, fixes, end = last_input(), 0, time.time() + 2.5  # to_front's own key press is the last input now
    while time.time() < end and fixes < 2:
        time.sleep(0.15)
        if last_input() != mark:  # you typed or clicked: your choice wins
            return None
        if _u32.GetForegroundWindow() == was_front:
            fixes += 1
            to_front(hwnd)
            mark = last_input()
    return _u32.GetForegroundWindow() == hwnd


# Pings: when a PC pad's app wants you (it flashes its taskbar button, the way Windows apps say "done" or "your turn"),
# its pad on the deck shows a small silent animation until you open that app. Apps or scripts can also ping a pad
# themselves with POST /ping/<pad id> (for example from a Claude Code hook).
# A ping counts as seen when you open that app from the deck, switch to it, or press a key or click in it 3 s or more
# after the ping arrived (one app, like Claude, holds many chats, so "it's in front" alone isn't enough).
PINGS = {}  # pad id -> {"at": time.monotonic() when it pinged}
PING_LOCK = threading.Lock()
CLEARED = {}  # pad id -> time.monotonic() its ping was last cleared
PING_LIFE = 6 * 3600  # a ping fades after 6 hours unseen
HOOK = {"hwnd": None}  # the hidden window that hears Windows' messages


def _listen():
    """Tell the hidden window the pings changed: it listens for keys and clicks only while a ping waits."""
    if HOOK["hwnd"]:
        _u32.PostMessageW(HOOK["hwnd"], 0x8001, 0, 0)


def set_ping(pad):  # call with PING_LOCK held
    PINGS[pad] = {"at": time.monotonic()}
    _listen()


def clear_ping(pad, rec=None):  # call with PING_LOCK held; with rec, only if that same ping is still the current one
    if pad in PINGS and (rec is None or PINGS[pad] is rec):
        del PINGS[pad]
        CLEARED[pad] = time.monotonic()
        _listen()


def live_pings():  # call with PING_LOCK held
    now = time.monotonic()
    for p in [p for p, r in PINGS.items() if now - r["at"] > PING_LIFE]:
        clear_ping(p)
    return list(PINGS)


def ping_exe(hwnd, on):
    exe = _exe_of(hwnd)
    now = time.monotonic()
    with PING_LOCK:
        for pad, want in WINDOWS.items():
            if want != exe:
                continue
            # Windows' messages can arrive a moment late: a flash from just before a clear, or a switch from just
            # before a ping, is old news and mustn't undo the newer state
            if on and now - CLEARED.get(pad, float("-inf")) > 1:
                set_ping(pad)
            elif not on and pad in PINGS and now - PINGS[pad]["at"] > 1:
                clear_ping(pad)


class _RawDevice(ctypes.Structure):
    _fields_ = [("usUsagePage", _wt.USHORT), ("usUsage", _wt.USHORT), ("dwFlags", _wt.DWORD), ("hwndTarget", _wt.HWND)]


class _RawHeader(ctypes.Structure):
    _fields_ = [("dwType", _wt.DWORD), ("dwSize", _wt.DWORD), ("hDevice", _wt.HANDLE), ("wParam", _wt.WPARAM)]


_u32.GetRawInputData.argtypes = [_wt.HANDLE, _wt.UINT, ctypes.c_void_p, ctypes.POINTER(_wt.UINT), _wt.UINT]
_u32.GetRawInputData.restype = _wt.UINT
_u32.RegisterRawInputDevices.argtypes = [ctypes.c_void_p, _wt.UINT, _wt.UINT]
_u32.PostMessageW.argtypes = [_wt.HWND, _wt.UINT, _wt.WPARAM, _wt.LPARAM]
_RAW_BUF = ctypes.create_string_buffer(64)


def real_press(handle):
    """Was this raw input a person pressing a key or a mouse button? Never reads which key: only that one went down.
    Mouse moves and the wheel don't count, and nor does input a program made up (like this helper's own key press)."""
    size = _wt.UINT(len(_RAW_BUF))
    if _u32.GetRawInputData(handle, 0x10000003, _RAW_BUF, ctypes.byref(size), ctypes.sizeof(_RawHeader)) in (0, 0xFFFFFFFF):
        return False
    head = _RawHeader.from_buffer(_RAW_BUF)
    if not head.hDevice:  # no device behind it: made by software (keybd_event, SendInput)
        return False
    at = ctypes.sizeof(_RawHeader)
    if head.dwType == 0:  # mouse: usButtonFlags, any button going down
        return bool(struct.unpack_from("<H", _RAW_BUF, at + 4)[0] & 0x155)
    return head.dwType == 1 and not struct.unpack_from("<H", _RAW_BUF, at + 2)[0] & 1  # keyboard: Flags, key down


def seen_input():
    if not PINGS:
        return
    fg, now = _exe_of(_u32.GetForegroundWindow()), time.monotonic()
    with PING_LOCK:
        for p in [p for p, r in PINGS.items() if WINDOWS.get(p) == fg and now - r["at"] >= 3]:
            clear_ping(p)


def shell_hook_loop():
    """Hears Windows' shell messages: a taskbar button flashing (an app asking for you) or a window coming forward."""
    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(LRESULT, _wt.HWND, _wt.UINT, _wt.WPARAM, _wt.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", _wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                    ("hInstance", _wt.HINSTANCE), ("hIcon", _wt.HICON), ("hCursor", _wt.HANDLE), ("hbrBackground", _wt.HBRUSH),
                    ("lpszMenuName", _wt.LPCWSTR), ("lpszClassName", _wt.LPCWSTR)]
    _u32.DefWindowProcW.argtypes, _u32.DefWindowProcW.restype = [_wt.HWND, _wt.UINT, _wt.WPARAM, _wt.LPARAM], LRESULT
    _u32.CreateWindowExW.restype = _wt.HWND
    _u32.CreateWindowExW.argtypes = [_wt.DWORD, _wt.LPCWSTR, _wt.LPCWSTR, _wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, _wt.HWND, _wt.HMENU, _wt.HINSTANCE, _wt.LPVOID]
    _u32.RegisterShellHookWindow.argtypes = _u32.DeregisterShellHookWindow.argtypes = _u32.DestroyWindow.argtypes = [_wt.HWND]
    _u32.RegisterShellHookWindow.restype = _u32.DeregisterShellHookWindow.restype = _wt.BOOL
    _u32.RegisterClassW.restype = _wt.ATOM
    _u32.UnregisterClassW.argtypes = [_wt.LPCWSTR, _wt.HINSTANCE]
    shell_msg = _u32.RegisterWindowMessageW("SHELLHOOK")

    _u32.RegisterRawInputDevices.restype = _wt.BOOL
    listening = [False]

    def listen(hwnd):
        want = bool(PINGS)
        if want != listening[0]:  # RIDEV_INPUTSINK: hear it while in the background; RIDEV_REMOVE: stop
            flags, target = (0x100, hwnd) if want else (0x1, None)
            dev = (_RawDevice * 2)(_RawDevice(1, 2, flags, target), _RawDevice(1, 6, flags, target))  # mouse, keyboard
            if _u32.RegisterRawInputDevices(dev, 2, ctypes.sizeof(_RawDevice)):
                listening[0] = want

    def proc(hwnd, msg, wparam, lparam):
        if msg == 0x8001:  # pings changed
            listen(hwnd)
            return 0
        if msg == 0x00FF:  # WM_INPUT: a key or the mouse, somewhere
            if real_press(lparam):
                seen_input()
        elif msg == shell_msg:
            code = wparam & 0xFFFF
            if code == 0x8006:          # HSHELL_FLASH: an app's taskbar button is flashing
                ping_exe(lparam, True)
            elif code in (4, 0x8004):   # HSHELL_WINDOWACTIVATED / RUDEAPPACTIVATED: you opened it, so it's seen
                ping_exe(lparam, False)
        return _u32.DefWindowProcW(hwnd, msg, wparam, lparam)
    keep = WNDPROC(proc)  # held until the window and class are gone, or Windows could call freed memory
    wc = WNDCLASSW(lpfnWndProc=keep, lpszClassName="HomeDeckShellHook")
    if not _u32.RegisterClassW(ctypes.byref(wc)):
        print("Pings from apps not available (couldn't set up a listener)")
        return
    hwnd, hooked = None, False
    try:
        hwnd = _u32.CreateWindowExW(0, "HomeDeckShellHook", "Home Deck", 0, 0, 0, 0, 0, None, None, None, None)
        hooked = bool(hwnd) and bool(_u32.RegisterShellHookWindow(hwnd))
        if not hooked:
            print("Pings from apps not available (couldn't listen to the taskbar)")
            return
        HOOK["hwnd"] = hwnd
        listen(hwnd)  # a ping may have come in before this window existed
        msg = _wt.MSG()
        while _u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _u32.TranslateMessage(ctypes.byref(msg)); _u32.DispatchMessageW(ctypes.byref(msg))
    finally:  # undo it all while `keep` still exists, so nothing can call into a freed callback
        HOOK["hwnd"] = None
        if listening[0]:
            _u32.RegisterRawInputDevices((_RawDevice * 2)(_RawDevice(1, 2, 1, None), _RawDevice(1, 6, 1, None)), 2, ctypes.sizeof(_RawDevice))
        if hooked:
            _u32.DeregisterShellHookWindow(hwnd)
        if hwnd:
            _u32.DestroyWindow(hwnd)
        _u32.UnregisterClassW("HomeDeckShellHook", None)


BUSY, BUSY_LOCK = set(), threading.Lock()  # pads being opened right now: a second quick tap doesn't open another


def start_pad(pad, target):
    """Open a pad's app. Returns False if Windows couldn't open it; bringing it forward carries on in the background."""
    exe, reuse = WINDOWS.get(pad), pad in REUSE
    with BUSY_LOCK:
        if pad in BUSY:
            return True
        BUSY.add(pad)
    try:
        was_front = _u32.GetForegroundWindow()
        before = app_windows(exe) if exe else []
        if not (reuse and before):  # "reuse": bring back the open window instead (Terminal opens a new one each time)
            os.startfile(target)  # Windows: opens the app, URI or link like double-clicking it
    except OSError as e:
        print(f"Couldn't open {pad}: {e.strerror or type(e).__name__}")
        with BUSY_LOCK:
            BUSY.discard(pad)
        return False
    threading.Thread(target=bring_forward, args=(pad, exe, reuse, before, was_front), daemon=True).start()
    return True


def bring_forward(pad, exe, reuse, before, was_front):
    try:
        if not exe:
            return
        if reuse and before:
            if keep_in_front(before[0], was_front) is False:
                print(f"Couldn't bring {exe} to the front (in front: {_exe_of(_u32.GetForegroundWindow()) or 'unknown'})")
            return
        before, end = set(before), time.time() + 6
        while time.time() < end:
            time.sleep(0.2)
            wins = app_windows(exe)
            new = [w for w in wins if w not in before]
            # a brand-new window wins; an app that was already open (it just shows itself) uses its front window
            pick = new[0] if new else (wins[0] if wins and time.time() > end - 4.5 else None)
            if pick:
                got = keep_in_front(pick, was_front)
                if got is not False:  # in front, or you moved on to something else: done either way
                    return
        print(f"Couldn't bring {exe} to the front (in front: {_exe_of(_u32.GetForegroundWindow()) or 'unknown'})")
    finally:
        with BUSY_LOCK:
            BUSY.discard(pad)


KEY_FILE = DATA / ".deck-key"
if not KEY_FILE.exists() or len(KEY_FILE.read_text().strip()) < 16:
    # a missing, empty or too-short key would let anyone in, so make a fresh one (then run sync_echo.py again)
    KEY_FILE.write_text(secrets.token_urlsafe(18))
KEY = KEY_FILE.read_text().strip()
assert len(KEY) >= 16, "the deck key in .deck-key is too short"


# Claude usage for the deck: every 5 minutes, ask Anthropic for this account's plan usage using the
# sign-in Claude Code saved on this PC, and keep the numbers in usage.json (served at /usage).
# The sign-in is only read here and only sent to api.anthropic.com; usage.json holds just the numbers.
# shortcut: this is the unofficial endpoint Claude Code's own usage screen uses, so it may change.
# If it can't update (PC asleep, signed out), the deck shows the last numbers and "Last checked ... ago".
CLAUDE_LOGIN = Path.home() / ".claude" / ".credentials.json"


CLAUDE_CLI = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude.exe")


def claude_login():
    login = json.loads(CLAUDE_LOGIN.read_text(encoding="utf-8"))["claudeAiOauth"]
    if login["expiresAt"] / 1000 < time.time() + 600:
        # the sign-in lasts about 8 hours; "claude auth status" renews it (no model call, uses no Claude usage)
        # without Claude's own settings: started from a Claude session, they tell it "the host renews", so it never does
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
        subprocess.run([CLAUDE_CLI, "auth", "status"], capture_output=True, timeout=60, env=env,
                       stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        login = json.loads(CLAUDE_LOGIN.read_text(encoding="utf-8"))["claudeAiOauth"]
    return login["accessToken"]


def refresh_usage():
    token = claude_login()
    req = urllib.request.Request("https://api.anthropic.com/api/oauth/usage", headers={
        "Authorization": "Bearer " + token, "anthropic-beta": "oauth-2025-04-20", "User-Agent": "home-deck"})
    with urllib.request.urlopen(req, timeout=20) as r:
        u = json.load(r)
    pick = lambda w: w and {"percent": w.get("utilization") or 0, "resets_at": w.get("resets_at")}
    now = datetime.now(timezone.utc)
    extra = u.get("extra_usage") or {}
    out = {"updated": now.isoformat(), "five_hour": pick(u.get("five_hour")), "weekly": pick(u.get("seven_day")),
           # the in-depth usage screen: every limit (model-specific ones like Fable or Opus appear here when your plan
           # has them), where this week's usage went, and usage credits (cents)
           "limits": [{k: x.get(k) for k in ("kind", "group", "scope", "percent", "severity", "resets_at", "is_active")} for x in u.get("limits") or []],
           "breakdown": [{k: x.get(k) for k in ("key", "display_name", "percent", "percent_of_limit")} for x in (u.get("seven_day_breakdown") or {}).get("rows") or []],
           "credits": {k: extra.get(k) for k in ("is_enabled", "used_credits", "monthly_limit", "currency", "decimal_places", "spend_limit_reached")} if extra else None}
    spend = u.get("spend") or {}
    if out["credits"] is not None:  # a prepaid balance, a spending cap and auto-reload, when the account has them
        out["credits"].update(balance=spend.get("balance"), cap=spend.get("cap"), auto_reload=spend.get("auto_reload"))
    tmp = DATA / "usage.json.tmp"  # written aside, then swapped in whole, so /usage never reads half a file
    tmp.write_text(json.dumps(out), encoding="utf-8")
    os.replace(tmp, DATA / "usage.json")
    with USAGE_CHANGED:  # wake the live links to the deck
        USAGE_VER[0] += 1
        USAGE_CHANGED.notify_all()
    try:
        add_history(now, out)
    except Exception as e:  # the chart's history must never stop the numbers above from updating
        print(f"Usage history not updated: {type(e).__name__}")
    return out


def add_history(now, out):
    """One point per update for the 7-day chart, kept for 8 days. Rows that don't look right are dropped."""
    hist_file = DATA / "usage-history.json"
    try:
        hist = json.loads(hist_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        hist = []
    cutoff = now.timestamp() - 8 * 86400
    ok = lambda h: isinstance(h, dict) and isinstance(h.get("t"), (int, float)) and h["t"] > cutoff
    hist = [h for h in (hist if isinstance(hist, list) else []) if ok(h)]
    row = {"t": round(now.timestamp()), "s": (out["five_hour"] or {}).get("percent"), "w": (out["weekly"] or {}).get("percent")}
    if hist and row["t"] - hist[-1]["t"] < 300 and (row["s"], row["w"]) == (hist[-1].get("s"), hist[-1].get("w")):
        return  # checked every minute, but a point only when it moved or 5 min passed, so the file stays small
    hist.append(row)
    tmp = DATA / "usage-history.json.tmp"
    tmp.write_text(json.dumps(hist), encoding="utf-8")
    os.replace(tmp, hist_file)


USAGE_NOW = threading.Event()  # a Claude chat just finished (its hook pinged): check usage now
USAGE_CHANGED, USAGE_VER = threading.Condition(), [0]  # bumped each time usage.json is rewritten
CHATS = Path.home() / ".claude" / "projects"  # Claude Code writes each chat here as it works


def newest_chat():
    """When any Claude Code chat file last changed. Only file times are read, never what's in them."""
    best, todo = 0.0, [str(CHATS)]
    while todo:
        try:
            with os.scandir(todo.pop()) as found:
                for e in found:
                    if e.is_dir(follow_symlinks=False):
                        todo.append(e.path)
                    elif e.name.endswith(".jsonl"):
                        best = max(best, e.stat().st_mtime)
        except OSError:
            pass  # a folder removed meanwhile, or no Claude Code here
    return best


def usage_loop():
    """Checks every 2 min while Claude Code is working (a chat file changed in the last minute), every 5 min otherwise.
    Anthropic refuses this address when it's asked more often: tested 2026-11-28, 10, 30 and 60 s apart were refused,
    2 min apart ran 40 min with no refusal."""
    last, seen, busy_until, hold_until, backoff, fast = float("-inf"), newest_chat(), 0.0, 0.0, 60, 120
    while True:
        now = time.monotonic()
        changed = newest_chat()
        if changed > seen:
            seen, busy_until = changed, now + 60
        if now < hold_until:
            USAGE_NOW.clear()  # backing off: early checks wait too
        elif (USAGE_NOW.is_set() and now - last >= 20) or now - last >= (fast if now < busy_until else max(fast, 300)):
            USAGE_NOW.clear()
            last = now
            try:
                refresh_usage()
                backoff = 60
            except Exception as e:  # logs the kind of problem only, never the sign-in
                print(f"{time.strftime('%H:%M:%S')} Claude usage not updated: {type(e).__name__} {getattr(e, 'code', '')}")
                if getattr(e, "code", None) == 429:  # asked too often: wait, doubling up to 15 min
                    backoff = min(backoff * 2, 900)
                    hold_until = time.monotonic() + backoff
                    fast = min(fast + 30, 300)  # and check less often from now on: it learns the limit
        time.sleep(2) if USAGE_NOW.is_set() else USAGE_NOW.wait(2)  # a finished chat: checked once 20 s have passed


# What the PC is playing, for the deck's now-playing card: nowplaying.ps1 reads Windows' media controls
# (the same info as the volume pop-up) and prints a line about every second. Its cover picture goes to ART.
NOW = {"playing": False}
NP_PROC = None  # the running nowplaying.ps1; the deck's skip keys and progress line send it commands
NP_LOCK = threading.Lock()  # one command at a time, so two taps can't mix their lines
ART = DATA / "nowplaying-art.bin"


# Covers and lengths for songs Windows knows nothing about (Spotify read from its window title), found with
# Deezer's or Apple's free search. Only the artist and song name are sent.
# SONGS: {"artist|song": {"no": cover number or 0, "len": seconds or 0, "tried": when}}; COVER_IMG: {cover number: image}.
# The deck asks /art?v=<id>, so it always gets the picture that belongs to the song it shows. Ids are "c<n>" for
# covers kept here and "w<n>" for the one Windows gave (nowplaying.ps1's file), so the two can never be mixed up.
SONGS, COVER_IMG = OrderedDict(), OrderedDict()  # both bounded: oldest dropped first
COVER_NO = iter(range(1, 10**12))
CACHE_LOCK = threading.Lock()


def keep_cover(img):
    """Store a cover picture and return its id. Only the 80 newest are kept."""
    with CACHE_LOCK:
        cid = f"c{next(COVER_NO)}"
        COVER_IMG[cid] = img
        while len(COVER_IMG) > 80:
            COVER_IMG.popitem(last=False)
        return cid


def song_info(artist, title):
    """What's known about this song so far. Searched in the background; a miss is tried again after 5 minutes."""
    key = f"{artist}|{title}"
    info = SONGS.get(key) or {"no": 0, "len": 0, "tried": 0}
    if info["no"] and info["no"] not in COVER_IMG:  # its picture was dropped from the cache: fetch it again
        info = {"no": 0, "len": info["len"], "tried": 0}
    if not info["no"] and time.time() - info["tried"] > 300:
        info = SONGS[key] = {"no": 0, "len": info["len"], "tried": time.time()}
        while len(SONGS) > 300:  # misses are remembered too, but not forever
            SONGS.popitem(last=False)
        threading.Thread(target=fetch_song, args=(key, artist, title), daemon=True).start()
    return info


def plain(text):
    """For comparing names: no accents, case, punctuation, "(feat. ...)" or " - Remastered" style extras."""
    text = unicodedata.normalize("NFKD", text.split(" - ")[0])
    text = re.sub(r"[\(\[].*?[\)\]]", "", "".join(c for c in text if not unicodedata.combining(c)))
    return re.sub(r"[^a-z0-9]", "", text.lower())


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "home-deck"}), timeout=10) as r:
        return json.load(r)


def look_up(artist, title):
    """(cover address, length in seconds) of this exact song, or None. A wrong cover is worse than none, so names must match."""
    want, who = plain(title), plain(artist.split(",")[0])
    def same(t, a):
        return plain(t) == want and bool(who) and (who in plain(a) or plain(a) in who)
    who_name = artist.split(",")[0]
    short = re.sub(r"\s*[\(\[].*?[\)\]]", "", title).strip()  # searches often miss "Song (Lunch Break Freestyle)" but find "Song"
    for term in dict.fromkeys([f"{who_name} {title}", f"{who_name} {short}"]):
        # Deezer first (its catalogue is close to Spotify's), then Apple's iTunes search; both free with no key
        for x in get_json("https://api.deezer.com/search?" + urlencode({"q": term, "limit": 10})).get("data", []):
            if same(x.get("title", ""), x.get("artist", {}).get("name", "")) and x.get("album", {}).get("cover_xl"):
                return x["album"]["cover_xl"], x.get("duration") or 0
        for x in get_json("https://itunes.apple.com/search?" + urlencode({"term": term, "entity": "song", "limit": 10})).get("results", []):
            if same(x.get("trackName", ""), x.get("artistName", "")) and x.get("artworkUrl100"):
                return x["artworkUrl100"].replace("100x100bb", "600x600bb"), (x.get("trackTimeMillis") or 0) / 1000
    return None


def fetch_song(key, artist, title):
    try:
        found = look_up(artist, title)
        if found:
            with urllib.request.urlopen(found[0], timeout=10) as r:
                img = r.read()
            SONGS[key] = {"no": keep_cover(img), "len": found[1], "tried": time.time()}
    except Exception as e:
        print(f"No cover found: {type(e).__name__}")


# Spotify read from its window title gives no position, so the helper keeps its own clock: time played since the
# song first showed up, paused while Spotify is paused. It's an estimate: it can't see jumps made inside Spotify.
CLOCK = {"key": None, "played": 0.0, "since": None, "paused_at": 0.0}


def spotify_position(key, playing):
    now = time.time()
    if CLOCK["key"] != key and key is not None:
        CLOCK.update(key=key, played=0.0, since=now if playing else None)
    elif playing and CLOCK["since"] is None:
        CLOCK["since"] = now
    elif not playing and CLOCK["since"] is not None:
        CLOCK["played"] += now - CLOCK["since"]; CLOCK["since"] = None; CLOCK["paused_at"] = now
    if CLOCK["since"] is None and CLOCK["key"] and now - CLOCK["paused_at"] > 1800:
        CLOCK["key"] = None  # paused for half an hour: start fresh next time
    return CLOCK["played"] + (now - CLOCK["since"] if CLOCK["since"] is not None else 0)


# Spotify's official Web API (optional; set up with spotify_login.py). When connected, a Spotify song gets its
# exact position, length and cover from Spotify itself, and the deck can jump in it (that needs Premium).
# Only a renewal token is kept, in .spotify-token; nothing is stored in settings.json but the app's public Client ID.
SP_ID = (SETTINGS.get("spotify_client_id") or "").strip()
SP_TOKEN_FILE = DATA / ".spotify-token"
SP = {"access": None, "until": 0.0, "state": None, "at": 0.0, "seek_ok": True, "art": {}, "device": None, "dead": False}
SP_LOCK = threading.Lock()  # one token renewal at a time


def sp_access():
    with SP_LOCK:
        if SP["access"] and time.time() < SP["until"] - 60:
            return SP["access"]
        if SP["dead"]:
            raise RuntimeError("Spotify needs signing in again")
        refresh = json.loads(SP_TOKEN_FILE.read_text(encoding="utf-8"))["refresh_token"]
        req = urllib.request.Request("https://accounts.spotify.com/api/token", data=urlencode({
            "grant_type": "refresh_token", "refresh_token": refresh, "client_id": SP_ID}).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                t = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (400, 401) and b"invalid_grant" in e.read():  # removed, or unused for months: retrying won't help
                SP["dead"] = True
                print("Spotify's sign-in has expired or was removed. Run: python spotify_login.py, then restart the helper.")
            raise
        if t.get("refresh_token"):  # Spotify may hand out a new renewal token; keep the newest (written whole)
            tmp = SP_TOKEN_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps({"refresh_token": t["refresh_token"]}), encoding="utf-8")
            os.replace(tmp, SP_TOKEN_FILE)
        SP["access"], SP["until"] = t["access_token"], time.time() + t.get("expires_in", 3600)
        return SP["access"]


def sp_call(method, path, query=None):
    url = "https://api.spotify.com/v1" + path + ("?" + urlencode(query) if query else "")
    req = urllib.request.Request(url, method=method, data=b"" if method != "GET" else None,
                                 headers={"Authorization": "Bearer " + sp_access()})
    with urllib.request.urlopen(req, timeout=8) as r:
        body = r.read()
    try:
        return json.loads(body) if body else None
    except ValueError:  # playback commands answer with a bare id or nothing, not JSON
        return None


def sp_cover(url):
    """A number for Spotify's cover picture (fetched once), for /art?v=."""
    cid = SP["art"].get(url)
    if not cid or cid not in COVER_IMG:  # new, or dropped from the cache since
        with urllib.request.urlopen(url, timeout=10) as r:
            cid = keep_cover(r.read())
        SP["art"][url] = cid
        if len(SP["art"]) > 200:
            SP["art"] = {u: c for u, c in SP["art"].items() if c in COVER_IMG}
    return cid


def spotify_loop():
    """While Spotify is the one playing, ask it every 1.5 s what it's doing."""
    while True:
        if SP["dead"]:  # signed out: nothing to ask until spotify_login.py is run again
            time.sleep(60)
            continue
        if NOW.get("keys"):
            try:
                SP["state"], SP["at"] = sp_call("GET", "/me/player"), time.time()
            except Exception as e:
                SP["state"] = None
                print(f"Spotify not reached: {type(e).__name__} {getattr(e, 'code', '')}")
                time.sleep(10)
        time.sleep(1.5)


def from_spotify(now):
    """Fill a window-title Spotify reading with Spotify's own exact details, when connected."""
    st = SP["state"]
    if not st or time.time() - SP["at"] > 5 or not st.get("item"):
        return False
    item = st["item"]
    # only the same song (name and artist) playing on this computer: not your phone, say
    def same(a, b):
        pa, pb = plain(a), plain(b)
        return (pa == pb) if pa and pb else a.strip().lower() == b.strip().lower()  # names with no Latin letters
    artists = [x.get("name", "") for x in item.get("artists") or []]
    window_artist = now.get("artist", "").split(",")[0]
    if not same(item.get("name", ""), now.get("title", "")) or not any(same(a, window_artist) for a in artists):
        return False
    device = st.get("device") or {}
    if device.get("type") != "Computer":
        return False
    SP["device"] = device.get("id")
    pos = (st.get("progress_ms") or 0) / 1000 + ((time.time() - SP["at"]) if st.get("is_playing") else 0)
    images = item.get("album", {}).get("images") or []
    try:
        art = sp_cover(images[0]["url"]) if images else 0
    except Exception:
        art = 0
    seekable = SP["seek_ok"] and not st.get("actions", {}).get("disallows", {}).get("seeking")
    now.update(position=round(pos, 1), length=round(item.get("duration_ms", 0) / 1000, 1), art=art or now.get("art", 0),
               seek=bool(seekable), estimated=False, via="spotify")
    return True


def sp_seek(seconds):
    try:
        query = {"position_ms": int(seconds * 1000)}
        if SP["device"]:
            query["device_id"] = SP["device"]  # this PC, so a phone that just took over isn't moved
        sp_call("PUT", "/me/player/seek", query)
        SP["at"] = 0  # ask again soon, so the card shows the new spot
    except Exception as e:
        if getattr(e, "code", 0) == 403:  # Spotify allows jumping only with Premium
            SP["seek_ok"] = False
            print("Spotify said no to jumping (it needs Premium)")
        else:
            print(f"Spotify jump failed: {type(e).__name__} {getattr(e, 'code', '')}")


def now_playing_loop():
    global NOW, NP_PROC
    while True:
        try:
            NP_PROC = p = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "nowplaying.ps1"), "-ArtFile", str(ART)],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=subprocess.CREATE_NO_WINDOW)
            for line in p.stdout:
                try:
                    now = json.loads(line)
                except ValueError:
                    continue
                if now.get("keys"):  # Spotify read from its window title
                    # exact details straight from Spotify when connected; otherwise look up the cover and length
                    # (Deezer/iTunes only see the song's name when Spotify can't tell us) and keep time ourselves
                    if not from_spotify(now):
                        info = song_info(now.get("artist", ""), now.get("title", ""))
                        pos = spotify_position(f"{now.get('artist')}|{now.get('title')}", True)
                        if info["len"]:
                            pos %= info["len"]  # on repeat, the same song starts over
                        now.update(art=info["no"], length=round(info["len"], 1), position=round(pos, 1), estimated=True)
                else:
                    spotify_position(None, False)  # Spotify paused or gone: stop its clock
                    if now.get("art"):
                        now["art"] = f"w{now['art']}"  # Windows' own picture
                NOW = now  # swapped whole, so a request never sees half of it
            print("Now playing reader stopped; restarting it")
        except Exception as e:
            print(f"Now playing not available: {type(e).__name__}")
        NOW = {"playing": False}
        time.sleep(10)


# Lyrics for the deck's lyrics page, from LRCLIB (lrclib.net: free, no key). Only the artist, song name and length are
# sent. Timed lyrics are preferred, so the deck can light up the line being sung.
LYRICS = OrderedDict()  # "artist|title" -> {"answer": ..., "at": when}; bounded


def parse_lrc(text):
    """'[01:23.45] words' lines -> [[83.45, "words"], ...]"""
    out = []
    for line in text.splitlines():
        m = re.match(r"((?:\[\d+:\d+(?:[.:]\d+)?\])+)(.*)", line.strip())
        if m:  # a line sung more than once carries all its times: "[00:12.00][00:45.00] chorus"
            for mm, ss, cc in re.findall(r"\[(\d+):(\d+)(?:[.:](\d+))?\]", m[1]):
                out.append([round(int(mm) * 60 + int(ss) + (int(cc) / 10 ** len(cc) if cc else 0), 2), m[2].strip()])
    return sorted(out, key=lambda x: x[0])


def find_lyrics(artist, title, length):
    tries = [(artist, title)]
    if " - " in title:  # a music video: "Artist - Song (Official Video)" posted by a channel
        tries.append(tuple(title.split(" - ", 1)))
    for a, t in tries:
        a = a.split(",")[0].strip()
        t = re.sub(r"\s*[\(\[][^\)\]]*\b(official|video|audio|lyrics?|visuali[sz]er|hd|4k|mv)\b[^\)\]]*[\)\]]", "", t, flags=re.I).strip()
        if not a or not t:
            continue
        want, who = plain(t), plain(a)
        found = get_json("https://lrclib.net/api/search?" + urlencode({"track_name": t, "artist_name": a}))
        good = [x for x in found if isinstance(x, dict) and plain(x.get("trackName") or "") == want and who
                and (who in plain(x.get("artistName") or "") or plain(x.get("artistName") or "") in who)]
        # closest length first (a video's intro makes it longer), and timed lyrics before plain ones
        off = lambda x: abs((x.get("duration") or 0) - length) if length else 0
        good.sort(key=lambda x: (off(x) > 4, not x.get("syncedLyrics"), off(x)))
        if good:
            x = good[0]
            return {"instrumental": bool(x.get("instrumental")), "synced": parse_lrc(x.get("syncedLyrics") or ""),
                    "plain": x.get("plainLyrics") or ""}
    return {"none": True}


def lyrics_for(artist, title, length):
    key = f"{artist}|{title}"
    hit = LYRICS.get(key)
    if hit and ("none" not in hit["answer"] or time.time() - hit["at"] < 600):  # a miss is tried again after 10 min
        return hit["answer"]
    answer = find_lyrics(artist, title, length)  # errors go to the caller: nothing is remembered, the deck asks again
    LYRICS[key] = {"answer": answer, "at": time.time()}
    while len(LYRICS) > 100:
        LYRICS.popitem(last=False)
    return answer


# The deck's window page: a PC window "moved" onto the deck. The helper parks it just past the right edge of the
# screen with one pixel left showing (Chromium apps like Claude stop drawing when fully covered, and a minimised window
# draws nothing), takes pictures of it and streams them to the deck. Sending it back puts it exactly where it was.
# It also goes back by itself when you switch to it on the PC, a minute after the deck stops watching, or when the
# helper starts again after a crash (parked.json remembers where it was).
try:
    from PIL import Image  # shortcut: the window page needs Pillow (pip install pillow); the rest of the deck doesn't
except ImportError:
    Image = None


class _Placement(ctypes.Structure):
    _fields_ = [("length", _wt.UINT), ("flags", _wt.UINT), ("showCmd", _wt.UINT), ("ptMin", _wt.POINT),
                ("ptMax", _wt.POINT), ("rc", _wt.RECT)]


_g32 = ctypes.windll.gdi32
for _f, _args in {"GetWindowPlacement": [_wt.HWND, ctypes.POINTER(_Placement)], "SetWindowPlacement": [_wt.HWND, ctypes.POINTER(_Placement)],
                  "GetWindowRect": [_wt.HWND, ctypes.POINTER(_wt.RECT)], "PrintWindow": [_wt.HWND, _wt.HDC, _wt.UINT],
                  "GetWindowDC": [_wt.HWND], "ReleaseDC": [_wt.HWND, _wt.HDC], "IsWindow": [_wt.HWND], "GetDpiForWindow": [_wt.HWND],
                  "GetWindowTextW": [_wt.HWND, _wt.LPWSTR, ctypes.c_int], "SetThreadDpiAwarenessContext": [ctypes.c_void_p]}.items():
    getattr(_u32, _f).argtypes = _args
_u32.GetWindowDC.restype = _wt.HDC
_u32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
for _f, _args, _res in [("CreateCompatibleDC", [_wt.HDC], _wt.HDC), ("CreateCompatibleBitmap", [_wt.HDC, ctypes.c_int, ctypes.c_int], _wt.HBITMAP),
                        ("SelectObject", [_wt.HDC, _wt.HGDIOBJ], _wt.HGDIOBJ), ("GetBitmapBits", [_wt.HBITMAP, ctypes.c_long, ctypes.c_void_p], ctypes.c_long),
                        ("DeleteObject", [_wt.HGDIOBJ], _wt.BOOL), ("DeleteDC", [_wt.HDC], _wt.BOOL)]:
    getattr(_g32, _f).argtypes, getattr(_g32, _f).restype = _args, _res
APP_NAMES = {"claude.exe": "Claude", "chatgpt.exe": "ChatGPT", "brave.exe": "Brave", "chrome.exe": "Chrome", "msedge.exe": "Edge",
             "firefox.exe": "Firefox", "windowsterminal.exe": "Terminal", "obsidian.exe": "Obsidian", "code.exe": "VS Code",
             "explorer.exe": "File Explorer", "spotify.exe": "Spotify", "discord.exe": "Discord", "notepad.exe": "Notepad"}
APP_ICONS = {"brave.exe": "logos/brave", "chrome.exe": "logos/chrome", "msedge.exe": "logos/microsoft-edge", "firefox.exe": "logos/firefox",
             "code.exe": "logos/visual-studio-code", "spotify.exe": "logos/spotify-icon", "discord.exe": "logos/discord-icon",
             "explorer.exe": "flat-color-icons/folder"}  # for apps that aren't pads (pads use their own icon)
SKIP_EXES = {"textinputhost.exe", "pythonw.exe", "python.exe"}  # the touch keyboard host, and this helper
PARK = {"hwnd": None, "place": None, "rect": None, "exe": "", "watchers": 0, "left": 0.0, "was_front": False, "topmost": False}
PARK_LOCK = threading.Lock()
PARK_FILE = DATA / "parked.json"
PARK_W, PARK_H = 1120, 700  # the deck's shape (16:10), a little smaller than the screen so the text comes out bigger


def _dpi_aware():
    _u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # this thread works in real pixels, whatever the scaling


def _cloaked(hwnd):
    v = ctypes.c_int(0)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(_wt.HWND(hwnd), 14, ctypes.byref(v), 4)  # DWMWA_CLOAKED: hidden store apps
    return bool(v.value)


def _title(hwnd):
    n = _u32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    _u32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def pc_windows():
    """Windows you could move to the deck: the ones on the taskbar, frontmost first."""
    icons = {exe: f"https://api.iconify.design/{name}.svg" for exe, name in APP_ICONS.items()}
    icons.update({p["window"].lower(): p["icon"] for p in PC_PADS if p.get("window") and p.get("icon")})
    found = []

    def each(hwnd, _):
        if _u32.IsWindowVisible(hwnd) and _u32.GetWindowTextLengthW(hwnd) and not _u32.GetWindow(hwnd, 4) \
                and not (_u32.GetWindowLongW(hwnd, -20) & 0x80) and not _cloaked(hwnd):
            exe = _exe_of(hwnd)
            if exe and exe not in SKIP_EXES:
                found.append({"id": hwnd, "app": APP_NAMES.get(exe, exe.removesuffix(".exe").capitalize()),
                              "title": _title(hwnd), "icon": icons.get(exe, ""), "min": bool(_u32.IsIconic(hwnd))})
        return True
    _u32.EnumWindows(_EnumProc(each), 0)
    return found


def _save_park():
    p, r = PARK["place"], PARK["rect"]
    PARK_FILE.write_text(json.dumps({"hwnd": PARK["hwnd"], "exe": PARK["exe"], "show": p.showCmd, "flags": p.flags,
                                     "min": [p.ptMin.x, p.ptMin.y], "max": [p.ptMax.x, p.ptMax.y],
                                     "rc": [p.rc.left, p.rc.top, p.rc.right, p.rc.bottom],
                                     "rect": [r.left, r.top, r.right, r.bottom], "topmost": PARK["topmost"]}), encoding="utf-8")


# shortcut: moving a window waits for its app, so a frozen ("Not responding") app holds up this page (only this page)
# until it recovers; use SWP_ASYNCWINDOWPOS if that ever matters
def park(hwnd):
    """Moves a window to the deck. Call with PARK_LOCK held."""
    _dpi_aware()
    if PARK["hwnd"] == hwnd:
        return
    unpark()
    place, rect = _Placement(), _wt.RECT()
    place.length = ctypes.sizeof(_Placement)
    _u32.GetWindowPlacement(hwnd, ctypes.byref(place))
    _u32.GetWindowRect(hwnd, ctypes.byref(rect))  # a snapped window's real spot (its placement holds its pre-snap size)
    PARK.update(hwnd=hwnd, place=place, rect=rect, exe=_exe_of(hwnd), topmost=bool(_u32.GetWindowLongW(hwnd, -20) & 0x8),
                left=time.monotonic())
    _save_park()  # written first: if anything below goes wrong, the next start still puts it back
    was_front = _u32.GetForegroundWindow() == hwnd
    scale = (_u32.GetDpiForWindow(hwnd) or 96) / 96
    w, h = round(PARK_W * scale), round(PARK_H * scale)
    right = _u32.GetSystemMetrics(76) + _u32.GetSystemMetrics(78)  # right edge of all screens
    # shortcut: parks against the right edge of all screens at y=40; a screen further right sitting lower would show it
    to = _Placement.from_buffer_copy(place)
    to.showCmd, to.flags = 4, 0  # SW_SHOWNOACTIVATE: normal size (not maximised), without taking focus
    to.rc = _wt.RECT(right - 1, 40, right - 1 + w, 40 + h)
    _u32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x13)  # always on top first (so its pixel isn't covered), while still where it was
    _u32.SetWindowPlacement(hwnd, ctypes.byref(to))  # un-minimised straight into the parking spot: it never shows on screen
    _u32.SetWindowPos(hwnd, -1, right - 1, 40, w, h, 0x10)  # exact spot, whatever the taskbar's side
    if was_front:  # typing must never go into a window you can't see: the next window gets the keyboard
        nxt = next((x["id"] for x in pc_windows() if x["id"] != hwnd and not x["min"]), None)
        if nxt:
            to_front(nxt)
    PARK["was_front"] = _u32.GetForegroundWindow() == hwnd


def unpark(show=False):
    """Puts the parked window back where it was, without taking the keyboard from what you're using. With show
    (you switched to it on the PC), it opens even if it had been minimised. Call with PARK_LOCK held."""
    hwnd, place, rect = PARK["hwnd"], PARK["place"], PARK.get("rect")
    PARK.update(hwnd=None, place=None)
    if hwnd and _u32.IsWindow(hwnd):
        _dpi_aware()
        if not PARK.get("topmost"):
            _u32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x13)  # no longer always on top
        normal = place.showCmd not in (2, 3, 6, 7)  # was neither minimised nor maximised
        place = _Placement.from_buffer_copy(place)
        if show and not normal and place.showCmd != 3:  # was minimised: open it at its last size (maximised if it was)
            place.showCmd = 3 if place.flags & 2 else 1  # WPF_RESTORETOMAXIMIZED -> SW_SHOWMAXIMIZED, else SW_SHOWNORMAL
        elif not show:  # the deck sent it back: don't steal focus (a window that can't take it flashes, a fake ping)
            # shortcut: a maximised window still takes focus (Windows has no "maximise quietly")
            place.showCmd = {1: 4, 2: 7, 6: 7}.get(place.showCmd, place.showCmd)  # SW_SHOWNOACTIVATE, SW_SHOWMINNOACTIVE
        _u32.SetWindowPlacement(hwnd, ctypes.byref(place))
        if normal and rect:  # back to its exact spot, snapped or not
            _u32.SetWindowPos(hwnd, 0, rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top, 0x14 | (0 if show else 0x10))
    PARK_FILE.unlink(missing_ok=True)


def unpark_left_over():
    """After a crash: put back a window that was still parked (if that window is still the same program's)."""
    try:
        d = json.loads(PARK_FILE.read_text(encoding="utf-8"))
        p = _Placement(); p.length = ctypes.sizeof(_Placement)
        p.showCmd, p.flags = d["show"], d["flags"]
        p.ptMin, p.ptMax, p.rc = _wt.POINT(*d["min"]), _wt.POINT(*d["max"]), _wt.RECT(*d["rc"])
        rect, hwnd, exe, topmost = _wt.RECT(*d["rect"]), int(d["hwnd"]), d["exe"], bool(d["topmost"])
    except (OSError, ValueError, KeyError, TypeError):
        PARK_FILE.unlink(missing_ok=True)
        return
    if not _u32.IsWindow(hwnd) or _exe_of(hwnd) != exe:  # gone (after a restart, its number may now be another window's)
        PARK_FILE.unlink(missing_ok=True)
        return
    with PARK_LOCK:
        PARK.update(hwnd=hwnd, place=p, rect=rect, topmost=topmost)
        unpark()


def park_check():
    """Sends the window back when it becomes the active window on the PC (you clicked it on the taskbar or Alt-Tabbed
    to it, or Windows handed it the keyboard after you closed something: either way you should see it), or a minute
    after the deck stopped watching."""
    with PARK_LOCK:
        hwnd = PARK["hwnd"]
        if not hwnd:
            return
        front = _u32.GetForegroundWindow() == hwnd
        if not _u32.IsWindow(hwnd):
            PARK.update(hwnd=None, place=None); PARK_FILE.unlink(missing_ok=True)  # it was closed
        elif front and not PARK["was_front"]:
            before, until = PARK.get("grace") or (0, 0)
            if time.monotonic() < until:  # it took the focus because of a tap on the deck, not because you switched to it
                hand_back(before)
            if _u32.GetForegroundWindow() == hwnd:
                unpark(show=True)
        elif not PARK["watchers"] and time.monotonic() - PARK["left"] > 60:
            unpark()
        else:
            PARK["was_front"] = front


def park_watch_loop():
    while True:
        time.sleep(1)
        try:
            park_check()
        except Exception as e:  # one bad moment must not stop windows coming back for the rest of the run
            print(f"Window check failed: {type(e).__name__}")


def grab(hwnd):
    """A picture of the window, even while it's covered (but not while minimised)."""
    r = _wt.RECT()
    _u32.GetWindowRect(hwnd, ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    if w <= 0 or h <= 0:
        return None
    wdc = _u32.GetWindowDC(hwnd)
    mdc = _g32.CreateCompatibleDC(wdc)
    bmp = _g32.CreateCompatibleBitmap(wdc, w, h)
    old = _g32.SelectObject(mdc, bmp)
    try:
        _u32.PrintWindow(hwnd, mdc, 2)  # PW_RENDERFULLCONTENT: works for Chromium and other GPU-drawn apps
        buf = ctypes.create_string_buffer(w * h * 4)
        _g32.GetBitmapBits(bmp, w * h * 4, buf)
    finally:
        _g32.SelectObject(mdc, old); _g32.DeleteObject(bmp); _g32.DeleteDC(mdc); _u32.ReleaseDC(hwnd, wdc)
    return Image.frombuffer("RGBX", (w, h), buf, "raw", "BGRX", 0, 1).convert("RGB")


def _at(hwnd, fx, fy):
    """A point given as 0..1 across the window's picture, in screen pixels."""
    r = _wt.RECT()
    _u32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left + round(fx * (r.right - r.left - 1)), r.top + round(fy * (r.bottom - r.top - 1)), r


# shortcut: assumes the app is DPI-aware (Chromium, Electron and modern apps are); an old app on a scaled screen
# would get the click off by the scale factor. Use PhysicalToLogicalPointForPerMonitorDPI if one ever matters
def touch_click(hwnd, fx, fy):
    """A tap on the deck: a left click at that spot, sent straight to the window (it's off the screen, so the real
    mouse can't reach it). Apps like Claude make themselves the active window when clicked, which would take the
    keyboard from whatever you're using on the PC, so it's handed straight back. Call with PARK_LOCK held."""
    _dpi_aware()
    before = _u32.GetForegroundWindow()
    x, y, _ = _at(hwnd, fx, fy)
    pt = _wt.POINT(x, y)
    _u32.ScreenToClient(hwnd, ctypes.byref(pt))
    if pt.x < 0 or pt.y < 0:
        return  # the frame's edge, not inside the window
    lp = (pt.y & 0xFFFF) << 16 | (pt.x & 0xFFFF)
    for msg, keys in ((0x0200, 0), (0x0201, 1), (0x0202, 0)):  # WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP
        _u32.PostMessageW(hwnd, msg, keys, lp)
    PARK["grace"] = (before, time.monotonic() + 2)  # a slow app that takes the focus later: park_check hands it back
    end = time.monotonic() + 0.6
    while time.monotonic() < end:  # the window takes the focus a moment after the click, if it's going to
        time.sleep(0.03)
        if _u32.GetForegroundWindow() == hwnd:
            hand_back(before)
            break  # done: the next tap needn't wait
    if _u32.GetForegroundWindow() == hwnd:  # couldn't hand it back (an admin window, say): rather than let your
        unpark(show=True)                    # typing go into a window you can't see, it comes back onto the PC
    else:
        PARK["was_front"] = False


def hand_back(before):
    """Gives the keyboard back to the window you were using, if there is one."""
    if before and before != PARK["hwnd"] and _u32.IsWindow(before):
        to_front(before)


def touch_scroll(hwnd, fx, fy, dx, dy):
    """A swipe on the deck: mouse-wheel turns at that spot. dx, dy: how far the finger moved, as parts of the picture's
    width and height (down/right positive), so the page moves with the finger. Call with PARK_LOCK held."""
    _dpi_aware()
    x, y, r = _at(hwnd, fx, fy)
    lp = (y & 0xFFFF) << 16 | (x & 0xFFFF)  # wheel messages carry screen coordinates
    v = max(-2400, min(2400, round(dy * (r.bottom - r.top) * 1.2)))  # 120 per notch, ~100 px a notch
    h = max(-2400, min(2400, round(-dx * (r.right - r.left) * 1.2)))
    if v:
        _u32.PostMessageW(hwnd, 0x020A, (v & 0xFFFF) << 16, lp)  # WM_MOUSEWHEEL
    if h:
        _u32.PostMessageW(hwnd, 0x020E, (h & 0xFFFF) << 16, lp)  # WM_MOUSEHWHEEL


class Deck(BaseHTTPRequestHandler):
    timeout = 15  # seconds to send the request; idle or stuck connections are closed
    def _authorized(self, query):
        given = query.get("k", [""])[0]
        return bool(given) and secrets.compare_digest(given, KEY)  # a missing or empty key never matches

    # keep the key out of deck.log
    def log_request(self, code="-", size="-"):
        if code == 200 and self.path.startswith(("/nowplaying", "/art", "/windows")):
            return  # asked often
        if self.path.startswith("/lyrics"):
            return  # the song's name is in the address
        if code == 204 and self.path.startswith("/ping/"):
            return  # which app pinged and when is nobody's business, not even the log's
        self.log_message('"%s" %s %s', self.requestline, code, size)

    def log_message(self, fmt, *args):
        super().log_message(fmt, *(re.sub(r"k=[^ &]*", "k=***", str(x)) for x in args))

    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if not self._authorized(parse_qs(url.query)):
            return self._send(403, b"Wrong key")
        if url.path == "/usage":  # Claude usage for the deck's middle panel
            f = DATA / "usage.json"
            return self._send(200, f.read_bytes() if f.exists() else b"{}", "application/json")
        if url.path == "/usagestream":  # a live link: sends the usage each time it changes, so the deck needn't ask
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.close_connection = True
            ver = -1  # sends the current numbers straight away
            try:
                while True:
                    with USAGE_CHANGED:
                        USAGE_CHANGED.wait_for(lambda: USAGE_VER[0] != ver, timeout=25)
                        new = USAGE_VER[0]
                    if new != ver:
                        ver, f = new, DATA / "usage.json"
                        self.wfile.write(b"data: " + (f.read_bytes() if f.exists() else b"{}").replace(b"\n", b"") + b"\n\n")
                    else:
                        self.wfile.write(b": still here\n\n")  # so a dropped link is noticed within 25 s on both ends
                    self.wfile.flush()
            except OSError:
                return  # the deck went to another page or the Wi-Fi dropped; it reconnects by itself
        if url.path == "/usagehistory":  # only the usage screen asks for this (it's the biggest answer here)
            f = DATA / "usage-history.json"
            return self._send(200, f.read_bytes() if f.exists() else b"[]", "application/json")
        if url.path == "/nowplaying":
            with PING_LOCK:
                pings = live_pings()
            return self._send(200, json.dumps({**NOW, "pings": pings}).encode(), "application/json")
        if url.path == "/lyrics":
            q = parse_qs(url.query)
            try:
                answer = lyrics_for(q.get("artist", [""])[0], q.get("title", [""])[0], float(q.get("len", ["0"])[0] or 0))
            except Exception as e:
                print(f"Lyrics not found: {type(e).__name__}")
                return self._send(502, b"Lyrics site not reached")
            return self._send(200, json.dumps(answer).encode(), "application/json")
        if url.path in ("/windows", "/window/stream") and not SETTINGS.get("pc_windows", False):
            return self._send(403, b'The PC windows page is off. Set "pc_windows": true in settings.json, then restart the helper.')
        if url.path == "/windows":  # what you could move to the deck, and which one is there now
            if Image is None:
                return self._send(501, b"Install Pillow on the PC: pip install pillow")
            with PARK_LOCK:
                here = PARK["hwnd"]
            return self._send(200, json.dumps({"windows": pc_windows(), "here": here}).encode(), "application/json")
        if url.path == "/window/stream":
            return self._stream_window(parse_qs(url.query).get("id", [""])[0])
        if url.path == "/art":
            v = parse_qs(url.query).get("v", [""])[0]
            try:
                if v.startswith("c"):
                    img = COVER_IMG[v]
                elif v.startswith("w") and v[1:].isdigit():  # Windows' picture: each one has its own numbered file
                    img = ART.with_name(f"{ART.name}.{int(v[1:])}").read_bytes()
                else:
                    raise KeyError(v)
            except (KeyError, OSError):
                return self._send(404, b"No picture")
            return self._send(200, img, "image/png" if img[:4] == b"\x89PNG" else "image/jpeg")
        self._send(404, b"Not found")

    def _stream_window(self, wid):
        """Moves the window to the deck and sends it as a live picture (MJPEG): a new frame only when it changed,
        at most 4 a second, so a still window costs nothing on the Wi-Fi."""
        if Image is None:
            return self._send(501, b"Install Pillow on the PC: pip install pillow")
        hwnd = int(wid) if wid.isdigit() else 0
        if not any(w["id"] == hwnd for w in pc_windows()):  # only real taskbar windows, never anything else
            return self._send(404, b"That window is gone")
        with PARK_LOCK:
            park(hwnd)
            PARK["watchers"] += 1
        _dpi_aware()
        self.close_connection = True
        last, sent = None, 0.0
        try:
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"--frame\r\n")
            while PARK["hwnd"] == hwnd:
                t = time.monotonic()
                img = grab(hwnd)
                look = img and img.reduce(8).tobytes()  # 8x8 averages: catches new text, not a stray pixel
                if img and (look != last or t - sent > 20):  # resent every 20 s, so a dropped deck is noticed
                    out = io.BytesIO()
                    img.save(out, "JPEG", quality=72)
                    # each frame ends with the next boundary: browsers only show a frame once that arrives
                    self.wfile.write(b"Content-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % out.tell()
                                     + out.getvalue() + b"\r\n--frame\r\n")
                    self.wfile.flush()
                    last, sent = look, t
                time.sleep(max(0.05, 0.25 - (time.monotonic() - t)))
        except OSError:
            pass  # the deck left the page or the Wi-Fi dropped
        finally:
            with PARK_LOCK:
                PARK["watchers"] -= 1
                PARK["left"] = time.monotonic()

    def do_POST(self):
        url = urlparse(self.path)
        if not self._authorized(parse_qs(url.query)):
            return self._send(403, b"Wrong key")
        if url.path.startswith("/key/"):
            vk = MEDIA_KEYS.get(url.path.removeprefix("/key/"))
            if vk is None:
                return self._send(404, b"Unknown key")
            press(vk)
            return self._send(204)
        if url.path in ("/np/next", "/np/prev", "/np/seek"):  # skip or jump in what's playing
            cmd = url.path.removeprefix("/np/")
            if cmd == "seek" and NOW.get("via") == "spotify":  # Spotify connected: it jumps itself
                try:
                    to = max(0.0, float(parse_qs(url.query).get("to", [""])[0]))
                except ValueError:
                    return self._send(400, b"Bad time")
                threading.Thread(target=sp_seek, args=(to,), daemon=True).start()
                return self._send(204)
            if cmd == "seek":
                try:
                    cmd = f"seek {max(0.0, float(parse_qs(url.query).get('to', [''])[0])):.1f}"
                except ValueError:
                    return self._send(400, b"Bad time")
            try:
                with NP_LOCK:
                    proc = NP_PROC  # one reference, in case the reader restarts meanwhile
                    proc.stdin.write(cmd + "\n"); proc.stdin.flush()
            except (AttributeError, OSError):
                return self._send(503, b"Now playing isn't running")
            return self._send(204)
        if url.path in ("/window/click", "/window/scroll"):  # a tap or swipe on the window shown on the deck
            if not SETTINGS.get("pc_windows", False):
                return self._send(403, b"The PC windows page is off")
            q = parse_qs(url.query)
            try:
                wid = int(q["id"][0])
                fx, fy = (min(1.0, max(0.0, float(q[k][0]))) for k in ("x", "y"))
                dx, dy = (max(-1.0, min(1.0, float(q.get(k, ["0"])[0]))) for k in ("dx", "dy"))
            except (KeyError, ValueError):
                return self._send(400, b"Bad spot")
            with PARK_LOCK:
                if PARK["hwnd"] != wid or not _u32.IsWindow(wid):  # only ever the window that's on the deck
                    return self._send(409, b"That window isn't on the deck")
                if url.path == "/window/click":
                    touch_click(wid, fx, fy)
                else:
                    touch_scroll(wid, fx, fy, dx, dy)
            return self._send(204)
        if url.path == "/window/back":  # the deck's "Send back": the window returns to where it was on the PC
            with PARK_LOCK:
                unpark()
            return self._send(204)
        if url.path.startswith("/ping/"):  # an app or script asking for a pad's ping (?clear=1 takes it off)
            pad = url.path.removeprefix("/ping/")
            if pad not in ACTIONS:
                return self._send(404, b"Unknown pad")
            with PING_LOCK:  # checked and set in one step, so opening the app at that moment can't be undone
                if parse_qs(url.query).get("clear"):
                    clear_ping(pad)
                else:  # always kept: one app (Claude) holds many chats, so "it's in front" doesn't mean you saw this one
                    set_ping(pad)
            if pad in ("claude", "terminal") and not parse_qs(url.query).get("clear"):
                USAGE_NOW.set()  # a Claude chat finished, so its usage just changed
            return self._send(204)
        pad = url.path.removeprefix("/run/")
        target = ACTIONS.get(pad)
        if target is None:
            return self._send(404, b"Unknown pad")
        with PING_LOCK:
            rec = PINGS.get(pad)  # the ping you saw when you tapped
        if not start_pad(pad, target):
            return self._send(502, b"Couldn't open it")  # the deck then says so, instead of "Opened" (and the ping stays)
        with PING_LOCK:
            if rec:
                clear_ping(pad, rec)  # opening the app counts as seeing that ping; a newer one that came meanwhile stays
        self._send(204)


def lan_ip():
    # connecting a UDP socket sends nothing; it just picks the Wi-Fi address
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]


def lan_ip_or_none():
    try:
        return lan_ip()
    except OSError:  # no network yet (e.g. right after login): still start; the Echo connects once Wi-Fi is up
        return None


if __name__ == "__main__":
    if sys.stderr is None:  # started hidden with pythonw at login: log to a file instead
        log = DATA / "deck.log"
        if log.exists() and log.stat().st_size > 5_000_000:  # keep it from growing forever: one old copy is kept
            os.replace(log, DATA / "deck.log.1")
        sys.stdout = sys.stderr = open(log, "a", buffering=1, encoding="utf-8")
    ip = lan_ip_or_none()
    print(f"Home Deck helper is running at http://{ip}:{PORT} (the Echo's PC pads call it)." if ip
          else f"Home Deck helper is running on port {PORT} (no network yet).")
    print("Keep this window open. Press Ctrl+C to stop.")
    if SETTINGS.get("claude_usage", True):
        threading.Thread(target=usage_loop, daemon=True).start()
    threading.Thread(target=shell_hook_loop, daemon=True).start()
    unpark_left_over()
    threading.Thread(target=park_watch_loop, daemon=True).start()
    if SETTINGS.get("now_playing", True):
        threading.Thread(target=now_playing_loop, daemon=True).start()
        if SP_ID and SP_TOKEN_FILE.exists():
            threading.Thread(target=spotify_loop, daemon=True).start()
    try:
        ThreadingHTTPServer(("0.0.0.0", PORT), Deck).serve_forever()
    finally:  # Ctrl+C or a crash: a parked window goes back (if the helper is killed, the next start does it)
        with PARK_LOCK:
            unpark()
