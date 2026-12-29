"""Desktop-engine lifecycle helpers. No credentials or browsing history in logs."""
from __future__ import annotations

import hashlib
import hmac
import http.client
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import secrets
import struct
import sys
import tempfile
import threading
import time

WINDOWS_GUI_SUBSYSTEM = 2
RUNTIME_FILE = "runtime.json"
LOG_NAME = "runtime.log"
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_HEX32 = re.compile(r"[0-9a-f]{32}\Z")


# The UI keeps an authenticated streaming loopback request open while its
# page exists. Unlike timer heartbeats this still works when a browser
# window is minimized or its renderer throttles background JavaScript.
DESKTOP_START_TIMEOUT = 60.0
DESKTOP_RELOAD_GRACE = 4.0
MAX_DESKTOP_CONNECTIONS = 8


class DesktopLeases:
    """Stop when the last desktop UI connection disappears; reload is allowed."""
    def __init__(self, startup=DESKTOP_START_TIMEOUT, grace=DESKTOP_RELOAD_GRACE,
                 clock=time.monotonic):
        self.clock, self.grace = clock, grace
        self.deadline = clock() + startup
        self.active = 0
        self.ever_connected = False
        self.lock = threading.Lock()
        self.stopped = threading.Event()

    def acquire(self):
        with self.lock:
            if self.stopped.is_set() or self.active >= MAX_DESKTOP_CONNECTIONS:
                return False
            self.active += 1
            self.ever_connected = True
            return True

    def release(self):
        with self.lock:
            self.active -= 1
            if not self.active:
                self.deadline = self.clock() + self.grace

    def expired(self):
        """Make the final, race-free decision that shutdown can begin."""
        with self.lock:
            if self.stopped.is_set() or self.active or self.clock() < self.deadline:
                return False
            self.stopped.set()
            return True

    def stop(self):
        with self.lock:
            self.stopped.set()

    def watch(self, shutdown, log):
        seen = False
        while not self.stopped.wait(.25):
            if self.ever_connected and not seen:
                seen = True
                log.event('desktop-window-connected')
            if self.expired():
                log.event('last-desktop-window-closed' if self.ever_connected else 'desktop-window-not-connected')
                shutdown()
                return


def pe_subsystem(path: Path) -> int:
    """Read the Windows PE Subsystem field (PE32 and PE32+)."""
    with Path(path).open("rb") as stream:
        if stream.read(2) != b"MZ":
            raise ValueError("Not a Windows PE file.")
        stream.seek(60)
        offset = stream.read(4)
        if len(offset) != 4:
            raise ValueError("Invalid DOS header.")
        pe_offset = struct.unpack("<I", offset)[0]
        if pe_offset < 64 or pe_offset > 16 * 1024 * 1024:
            raise ValueError("Invalid PE offset.")
        stream.seek(pe_offset)
        header = stream.read(24)
        if len(header) != 24 or header[:4] != b"PE\0\0":
            raise ValueError("Invalid PE header.")
        optional_size = struct.unpack_from("<H", header, 20)[0]
        if optional_size < 70:
            raise ValueError("Missing PE subsystem field.")
        optional = stream.read(70)
        if len(optional) != 70 or struct.unpack_from("<H", optional)[0] not in (0x10B, 0x20B):
            raise ValueError("Invalid PE optional header.")
        return struct.unpack_from("<H", optional, 68)[0]


def desktop_evidence() -> dict:
    """Collect evidence from this process, not from packaging options."""
    result = {"frozen": bool(getattr(sys, "frozen", False))}
    if os.name == "nt":
        import ctypes
        handle = ctypes.windll.kernel32.GetConsoleWindow
        handle.restype = ctypes.c_void_p
        result["console_attached"] = bool(handle())
        if result["frozen"]:
            result["pe_subsystem"] = pe_subsystem(Path(sys.executable))
            result["windowless"] = (result["pe_subsystem"] == WINDOWS_GUI_SUBSYSTEM
                                    and not result["console_attached"])
    return result


def prepare_stdio() -> bool:
    """PyInstaller GUI bootloaders have no standard streams; give libraries a sink."""
    windowless = os.name == "nt" and (sys.stdout is None or sys.stderr is None)
    if sys.stdin is None:
        sys.stdin = open(os.devnull, "r", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    return windowless


def notify(message: str, dialog: bool = False) -> None:
    """Report startup/lock errors even when the terminal is intentionally absent."""
    if dialog and os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "Free Scribd Downloader", 0x40)
    else:
        print(message, file=sys.stderr, flush=True)


class RuntimeLog:
    """Small rotating diagnostic log; only local lifecycle events, no remote content."""
    def __init__(self, base: Path):
        self.logger = logging.Logger("fsd.desktop")
        self.handler = RotatingFileHandler(base / LOG_NAME, maxBytes=65536,
                                           backupCount=1, encoding="utf-8")
        self.handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        self.logger.addHandler(self.handler)

    def event(self, name: str, error: Exception | None = None) -> None:
        # Only fixed event names and exception classes, never exception messages,
        # response bodies, source URLs, cookies, paths or the runtime secret.
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", name)[:80]
        if error is not None:
            safe += " error=" + re.sub(r"[^A-Za-z0-9_-]", "_", type(error).__name__)[:60]
        self.logger.info(safe)

    def close(self) -> None:
        self.logger.removeHandler(self.handler)
        self.handler.close()


def prove(secret: str | None, challenge: str) -> str | None:
    if (not isinstance(secret, str) or not _HEX64.fullmatch(secret)
            or not isinstance(challenge, str) or not _HEX32.fullmatch(challenge)):
        return None
    return hmac.new(bytes.fromhex(secret), challenge.encode("ascii"),
                    hashlib.sha256).hexdigest()


def write_endpoint(base: Path, port: int, secret: str) -> None:
    """Atomically publish runtime discovery data in the private queue directory."""
    if type(port) is not int or not 1 <= port <= 65535 or not _HEX64.fullmatch(secret):
        raise ValueError("Invalid local runtime metadata.")
    fd, temporary = tempfile.mkstemp(dir=base, prefix=".runtime-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="ascii") as stream:
            json.dump({"port": port, "secret": secret}, stream)
        os.replace(temporary, base / RUNTIME_FILE)
    finally:
        Path(temporary).unlink(missing_ok=True)


def verified_endpoint(base: Path) -> str | None:
    """Validate lock owner's exact loopback endpoint, never trust stale PID or port."""
    try:
        target = base / RUNTIME_FILE
        if target.is_symlink():
            return None
        with target.open("rb") as stream:
            content = stream.read(513)
        if len(content) > 512:
            return None
        payload = json.loads(content)
        if not isinstance(payload, dict) or set(payload) != {"port", "secret"}:
            return None
        port, secret = payload["port"], payload["secret"]
        if (type(port) is not int or not 1 <= port <= 65535
                or not isinstance(secret, str) or not _HEX64.fullmatch(secret)):
            return None
        challenge = secrets.token_hex(16)
        expected = prove(secret, challenge)
        # No proxy, redirects, external hosts, or disclosure of the runtime secret
        # to a process that may have inherited a stale, now-reused port.
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            conn.request("GET", "/api/runtime-proof",
                         headers={"X-FSD-Challenge": challenge})
            response = conn.getresponse()
            if response.status != 200:
                return None
            content = response.read(513)
            if len(content) > 512:
                return None
            answer = json.loads(content)
            proof = answer.get("proof") if isinstance(answer, dict) else None
            if (isinstance(proof, str) and _HEX64.fullmatch(proof)
                    and expected is not None and hmac.compare_digest(proof, expected)):
                return f"http://127.0.0.1:{port}/"
        finally:
            conn.close()
    except (OSError, ValueError, TypeError, http.client.HTTPException, RecursionError):
        return None
    return None


def raise_clipboard_window():
    """Restore the existing desktop UI, or flash when foreground is denied.

    The app runs its loopback UI in Edge app mode. Windows can reject foreground
    activation by background processes; never simulate input or steal focus by
    attaching threads. Only match the application's exact window title.
    """
    if os.name != 'nt':
        return False
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user.FindWindowW.restype = wintypes.HWND
    user.IsIconic.argtypes = [wintypes.HWND]
    user.IsIconic.restype = wintypes.BOOL
    user.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
    user.ShowWindowAsync.restype = wintypes.BOOL
    user.SetForegroundWindow.argtypes = [wintypes.HWND]
    user.SetForegroundWindow.restype = wintypes.BOOL
    user.FlashWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
    user.FlashWindow.restype = wintypes.BOOL
    for title in ('Free Scribd Downloader', 'Free Scribd Downloader - Microsoft Edge'):
        hwnd = user.FindWindowW('Chrome_WidgetWin_1', title)
        if hwnd:
            if user.IsIconic(hwnd):
                user.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
            if not user.SetForegroundWindow(hwnd):
                user.FlashWindow(hwnd, True)
            return True
    return False
