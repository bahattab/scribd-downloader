"""Read bounded public HTTPS URL candidates from the Windows clipboard.

No result is fetched or stored. Actual downloads still pin publicly resolved IPs
through documents.fetch and require the user's permission confirmation.
"""
from __future__ import annotations

import os
import re
import time
from urllib.parse import urlsplit

from documents import normalize_input_url, scribd_host, slideshare_host, explicit_file, public_image_url

MAX_CLIPBOARD_BYTES = 256 * 1024
MAX_CLIPBOARD_LINKS = 100
_URL = re.compile(r'(?i)(?<![A-Za-z0-9+.-])https://[^\s<>"\x00-\x1f\x7f`]+')
_NONPUBLIC_SUFFIXES = ('.local', '.localhost', '.localdomain', '.internal', '.intranet',
                       '.lan', '.home.arpa', '.onion', '.invalid', '.test', '.example')


def public_input_url(value):
    if not isinstance(value, str):
        raise ValueError('Use a complete public HTTPS URL.')
    # Normalize references using the exact same document URL validation.
    result = normalize_input_url(value)
    host = urlsplit(result).hostname
    if not host or host.lower().endswith(_NONPUBLIC_SUFFIXES):
        raise ValueError('Use a complete public HTTPS URL.')
    return result


def extract_clipboard_links(text):
    if not isinstance(text, str) or len(text) > MAX_CLIPBOARD_BYTES // 2:
        return []
    unique = {}
    for match in _URL.finditer(text):
        candidate = match.group()
        if len(candidate) > 2048:
            continue
        # Strip ordinary prose delimiters without removing matching URL
        # parentheses or square brackets which may be part of a real link.
        candidate = candidate.rstrip(".,;!?'’”")
        for closing, opening in ((')', '('), (']', '['), ('}', '{')):
            while candidate.endswith(closing) and candidate.count(closing)>candidate.count(opening):
                candidate = candidate[:-1]
        try:
            result = public_input_url(candidate)
        except (TypeError, ValueError):
            continue
        unique.setdefault(result, None)
        if len(unique) >= MAX_CLIPBOARD_LINKS:
            break
    return list(unique)


def supported_clipboard_links(links):
    """Classify recognizable inputs without fetching anything.
    
    Unknown publisher pages/extensionless RSS URLs remain manually addable.
    Never send unrelated clipboard URLs to the automatic dialog.
    """
    result = []
    for value in links[:MAX_CLIPBOARD_LINKS]:
        try:
            url = public_input_url(value)
            p = urlsplit(url)
        except (ValueError, TypeError):
            continue
        if p.hostname in {'everand.com', 'www.everand.com'}:
            kind = 'podcast' if re.fullmatch(r'/(?:podcast-show|podcast|listen/podcast)/[0-9]+(?:/[^/]+)?/?', p.path) else None
        elif re.search(r'\.(?:png|jpe?g)$',p.path,re.I):
            try:public_image_url(url);kind='image'
            except ValueError:kind=None
        elif scribd_host(p.hostname) or slideshare_host(p.hostname) or explicit_file(p.path):
            kind = 'document'
        elif p.path.lower().endswith(('.rss', '.xml')) or re.search(r'/(?:rss|feed)/?$', p.path, re.I):
            kind = 'podcast'
        else:
            kind = None
        if kind and {'kind': kind, 'url': url} not in result:
            result.append({'kind': kind, 'url': url})
    return result


class ClipboardBusy(Exception):
    pass


def windows_clipboard_sequence():
    if os.name != 'nt':
        return None
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.GetClipboardSequenceNumber.argtypes = []
    user.GetClipboardSequenceNumber.restype = wintypes.DWORD
    return int(user.GetClipboardSequenceNumber())


def watch_clipboard(cursor, enabled, *, timeout=8, sequence=windows_clipboard_sequence, read=None):
    """Authenticated UI long poll; no observation of clipboard at startup.
    
    A busy clipboard is retried, and a concurrent copy is never associated
    with the preceding sequence. Nothing is logged or written to disk.
    """
    read = read or (lambda: windows_clipboard_links(strict=True))
    if not enabled():
        return {'supported': os.name == 'nt', 'cursor': None, 'entries': []}
    current = sequence()
    if current is None:
        return {'supported': False, 'cursor': None, 'entries': []}
    if cursor is None:
        return {'supported': True, 'cursor': current, 'entries': []}
    deadline = time.monotonic() + timeout
    while enabled():
        current = sequence()
        if current != cursor:
            try:
                links = read()
            except (ClipboardBusy, OSError):
                pass
            else:
                if sequence() == current and enabled():
                    return {'supported': True, 'cursor': current, 'entries': supported_clipboard_links(links)}
        if time.monotonic() >= deadline:
            return {'supported': True, 'cursor': cursor, 'entries': []}
        time.sleep(.15)
    return {'supported': True, 'cursor': None, 'entries': []}


def windows_clipboard_links(*, strict=False):
    if os.name != 'nt':
        return []
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    user.OpenClipboard.argtypes = [wintypes.HWND]
    user.OpenClipboard.restype = wintypes.BOOL
    user.CloseClipboard.argtypes = []
    user.CloseClipboard.restype = wintypes.BOOL
    user.GetClipboardData.argtypes = [wintypes.UINT]
    user.GetClipboardData.restype = wintypes.HANDLE
    kernel.GlobalSize.argtypes = [wintypes.HANDLE]
    kernel.GlobalSize.restype = ctypes.c_size_t
    kernel.GlobalLock.argtypes = [wintypes.HANDLE]
    kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalUnlock.argtypes = [wintypes.HANDLE]
    kernel.GlobalUnlock.restype = wintypes.BOOL
    if not user.OpenClipboard(None):
        if strict: raise ClipboardBusy()
        return []
    try:
        handle = user.GetClipboardData(13)  # CF_UNICODETEXT
        if not handle:
            return []
        size = kernel.GlobalSize(handle)
        if size < 2 or size > MAX_CLIPBOARD_BYTES or size % 2:
            return []
        ptr = kernel.GlobalLock(handle)
        if not ptr:
            if strict: raise ClipboardBusy()
            return []
        try:
            raw = ctypes.string_at(ptr, size)
        finally:
            kernel.GlobalUnlock(handle)
        # Respect termination only at a UTF-16 code-unit boundary.
        end = next((i for i in range(0, len(raw), 2) if raw[i:i+2] == b'\0\0'), None)
        if end is None:
            return []
        try:
            return extract_clipboard_links(raw[:end].decode('utf-16-le'))
        except UnicodeError:
            return []
    finally:
        user.CloseClipboard()
