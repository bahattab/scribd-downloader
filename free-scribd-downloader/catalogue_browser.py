"""Bounded, anonymous rendering of the ordinary public Everand search page.

Use a fresh profile in an installed Chromium browser, with its normal sandbox,
then wait in real wall-clock time for the visible search controls and result
cards. The browser is never attached to an existing user session. The only
DevTools data collected is the current page's *visible* public result links,
titles, pagination and interstitial indicators. No network interception, hidden
page state, private APIs, account credentials, media URLs or challenge bypass.
"""
from __future__ import annotations

import html
import http.client
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from urllib.parse import parse_qs, urlencode, urlsplit

from websockets.sync.client import connect
from websockets.exceptions import WebSocketException

from documents import checked_url
from everand_discovery import route, public_catalogue_url


MAX_PAGE = 1000
MAX_CARDS = 100
MAX_WIRE_BYTES = 512 * 1024
BROWSER_SECONDS = 35
POLL_SECONDS = .45
# Limit simultaneous isolated browsers even if the local HTTP API is called
# repeatedly. Never block a request indefinitely waiting for a browser slot.
_BROWSER_SLOTS = threading.BoundedSemaphore(2)
# API searches can be running on a daemon request thread when the desktop
# window closes. Track only processes this module starts with private profiles.
_OWNED_BROWSERS = set()
_OWNED_LOCK = threading.Lock()
_OWNED_CLOSING = False
_HOSTS = {'www.everand.com', 'everand.com'}
_PORT_PATH = re.compile(r'/devtools/browser/[A-Za-z0-9_-]{8,100}')
_PAGE_ID = re.compile(r'[A-Za-z0-9_-]{8,100}')
_COUNT = re.compile(r'(?P<start>[\d,]+)\s*[-–—]\s*(?P<end>[\d,]+)\s+of\s+(?P<total>[\d,]+)\s+results?\b', re.I)
_TOTAL_ONLY = re.compile(r'^\s*(?P<total>[\d,]+)\s+results?\b', re.I)


def _url_parts(value):
    """Return (query,page,all_language) for an allowlisted public navigation."""
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError('Invalid public search URL.')
    try:
        # checked_url removes fragments. Reject those instead of silently
        # accepting or navigating an alternative client-side route.
        checked = checked_url(value)
        p = urlsplit(checked)
        q = parse_qs(p.query, strict_parsing=True, keep_blank_values=True, max_num_fields=5)
        core = {'query', 'content_type', 'page'}
        all_language = set(q) == core | {'ct_lang', 'filters'}
        valid_params = (set(q) == core or (all_language and q.get('ct_lang') == ['0']
                        and q.get('filters') == ['{"language":["0"]}']))
        if (checked != value or p.hostname not in _HOSTS or p.netloc not in _HOSTS
                or p.path != '/search' or not valid_params
                or any(len(v) != 1 for v in q.values()) or q['content_type'] != ['podcasts']):
            raise ValueError
        name, page = q['query'][0], q['page'][0]
        if (not 2 <= len(name) <= 200 or name != ' '.join(name.split())
                or any(unicodedata.category(c) in {'Cc', 'Cf'} for c in name)
                or not any(c.isalnum() for c in name)
                or re.search(r'(?i)(?:://|^\s*(?:https?|ftp|file|data|javascript):|\bwww\.|\b(?:everand|scribd|slideshare|itunes|podcasts\.apple)\.com\b)', name)
                or re.fullmatch(r'(?i)[\w-]+(?:\.[\w-]+)+(?::\d+)?(?:[/#?].*)?', name)
                or any(c in '<>{}\\' for c in name) or not re.fullmatch(r'[1-9][0-9]{0,3}', page)
                or not 1 <= int(page) <= MAX_PAGE):
            raise ValueError
        return name, int(page), all_language
    except (TypeError, ValueError, UnicodeError):
        raise ValueError('Invalid public Everand search URL.') from None


def _browser_paths():
    """Standard installed binaries, including ordinary Playwright cached Chromium.

    Do not trust page-provided paths, PATH executables, or arbitrary environment
    binary overrides. Playwright Chromium is a real browser and needs no driver
    when using the standard loopback debugging endpoint.
    """
    paths, caches = [], []
    if os.name == 'nt':
        for key in ('ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432', 'LOCALAPPDATA'):
            root = os.environ.get(key)
            if root:
                paths.extend(Path(root) / p for p in (
                    'Google/Chrome/Application/chrome.exe', 'Microsoft/Edge/Application/msedge.exe'))
        if os.environ.get('LOCALAPPDATA'):
            caches.append((Path(os.environ['LOCALAPPDATA']) / 'ms-playwright',
                           ('chrome-win64/chrome.exe', 'chrome-win/chrome.exe')))
    elif sys.platform == 'darwin':
        paths = [Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
                 Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'),
                 Path('/Applications/Chromium.app/Contents/MacOS/Chromium')]
        caches.append((Path.home() / 'Library/Caches/ms-playwright',
                       ('chrome-mac-arm64/Chromium.app/Contents/MacOS/Chromium',
                        'chrome-mac-x64/Chromium.app/Contents/MacOS/Chromium',
                        'chrome-mac/Chromium.app/Contents/MacOS/Chromium')))
    else:
        paths = [Path(p) for p in ('/usr/bin/google-chrome', '/usr/bin/microsoft-edge',
                                   '/usr/bin/chromium', '/usr/bin/chromium-browser')]
        caches.append((Path.home() / '.cache/ms-playwright', ('chrome-linux64/chrome', 'chrome-linux/chrome')))
    for root, relatives in caches:
        try:
            folders = sorted((p for p in root.glob('chromium-*')
                              if re.fullmatch(r'chromium-[0-9]+', p.name)),
                             key=lambda p: int(p.name.split('-')[-1]), reverse=True)
            for folder in folders[:2]:
                paths.extend(folder / rel for rel in relatives)
        except OSError:
            pass
    unique = {}
    for p in paths:
        try:
            if p.is_file():
                # Preserve installed wrappers where necessary while avoiding
                # duplicate launch attempts for the same actual executable.
                unique.setdefault(os.path.normcase(str(p.resolve())), str(p))
        except OSError:
            pass
    return list(unique.values())[:6]


def _chrome_paths():
    """Installed stable Google Chrome only; no stealth, profile reuse or substitute."""
    paths=[]
    if os.name=='nt':
        for key in ('ProgramFiles','ProgramFiles(x86)','ProgramW6432','LOCALAPPDATA'):
            root=os.environ.get(key)
            if root:paths.append(Path(root)/'Google/Chrome/Application/chrome.exe')
    elif sys.platform=='darwin':
        paths=[Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')]
    else:
        paths=[Path('/usr/bin/google-chrome'),Path('/usr/bin/google-chrome-stable'),Path('/opt/google/chrome/google-chrome')]
    unique={}
    for path in paths:
        try:
            if path.is_file():unique.setdefault(os.path.normcase(str(path.resolve())),str(path))
        except OSError:pass
    return list(unique.values())


def _native_visible_browser_window(pid):
    """Observe a non-minimized native Chrome top-level window owned by this PID.

    Does not enumerate titles, other browser data, other sessions or user
    profiles. None means native Windows evidence is not applicable.
    """
    if os.name!='nt':return None
    try:
        import ctypes
        from ctypes import wintypes
        user32=ctypes.WinDLL('user32',use_last_error=True)
        callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        user32.EnumWindows.argtypes=[callback_type,wintypes.LPARAM]
        user32.EnumWindows.restype=wintypes.BOOL
        user32.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype=wintypes.DWORD
        user32.IsWindowVisible.argtypes=[wintypes.HWND];user32.IsWindowVisible.restype=wintypes.BOOL
        user32.IsIconic.argtypes=[wintypes.HWND];user32.IsIconic.restype=wintypes.BOOL
        user32.GetClassNameW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
        user32.GetClassNameW.restype=ctypes.c_int
        user32.GetWindowRect.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.RECT)]
        user32.GetWindowRect.restype=wintypes.BOOL
        found=False
        @callback_type
        def examine(hwnd,_):
            nonlocal found
            owner=wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
            if owner.value!=pid or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):return True
            cls=ctypes.create_unicode_buffer(128);rect=wintypes.RECT()
            if (user32.GetClassNameW(hwnd,cls,len(cls)) and cls.value=='Chrome_WidgetWin_1'
                    and user32.GetWindowRect(hwnd,ctypes.byref(rect))
                    and rect.right-rect.left>=100 and rect.bottom-rect.top>=100):
                found=True;return False
            return True
        user32.EnumWindows(examine,0)
        return found
    except (OSError,ValueError,AttributeError):return False


def _browser_args(browser, profile, visible):
    argv = [browser, '--user-data-dir=' + str(profile), '--remote-debugging-address=127.0.0.1',
            '--remote-debugging-port=0', '--no-first-run', '--no-default-browser-check',
            '--disable-extensions', '--disable-sync', '--disable-background-mode',
            '--window-size=1280,900']
    if not visible:
        argv.append('--headless=new')
    return argv + ['about:blank']


def _stop_browser(proc):
    """Stop only our own temporary browser process tree/group."""
    try:
        if os.name == 'nt':
            if proc.poll() is None:
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=2, check=False,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        else:
            # Child was created in a new session. The process group belongs
            # only to the browser instance we launched, not the user's browser.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    except (OSError, subprocess.SubprocessError):
        pass
    finally:
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        try:
            proc.wait(timeout=1)
        except (OSError, subprocess.SubprocessError):
            pass


def _start_owned_browser(argv, **kwargs):
    with _OWNED_LOCK:
        if _OWNED_CLOSING:
            raise OSError('Desktop engine is shutting down.')
        proc = subprocess.Popen(argv, **kwargs)
        _OWNED_BROWSERS.add(proc)
        return proc


def _release_owned_browser(proc):
    with _OWNED_LOCK:
        if proc in _OWNED_BROWSERS:
            try:
                _stop_browser(proc)
            finally:
                _OWNED_BROWSERS.discard(proc)


def stop_owned_catalogue_browsers():
    """Shutdown only our isolated browser trees, with no later launches."""
    global _OWNED_CLOSING
    with _OWNED_LOCK:
        _OWNED_CLOSING = True
        for proc in list(_OWNED_BROWSERS):
            try:
                _stop_browser(proc)
            finally:
                _OWNED_BROWSERS.discard(proc)


def _port_from_profile(profile):
    try:
        with (profile / 'DevToolsActivePort').open('rb') as f:
            lines = f.read(512).decode('ascii').splitlines()
        if (len(lines) != 2 or not re.fullmatch(r'[0-9]{1,5}', lines[0])
                or not _PORT_PATH.fullmatch(lines[1])):
            return None
        port = int(lines[0])
        return port if 1024 <= port <= 65535 else None
    except (OSError, UnicodeError, ValueError):
        return None


def _local_page_socket(port, timeout):
    # http.client connects directly to loopback (no system HTTP proxy). Only
    # the page target created by our isolated browser can be selected; never
    # follow service-provided hosts or arbitrary ws URLs.
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    try:
        conn.request('GET', '/json/list', headers={'Connection': 'close'})
        res = conn.getresponse()
        if res.status != 200:
            return None
        raw = res.read(MAX_WIRE_BYTES + 1)
        if len(raw) > MAX_WIRE_BYTES:
            return None
        targets = json.loads(raw)
        if not isinstance(targets, list):
            return None
        for t in targets:
            if not isinstance(t, dict) or t.get('type') != 'page' or t.get('url') != 'about:blank':
                continue
            identifier = t.get('id')
            if not isinstance(identifier, str) or not _PAGE_ID.fullmatch(identifier):
                continue
            expected = f'ws://127.0.0.1:{port}/devtools/page/{identifier}'
            if t.get('webSocketDebuggerUrl') == expected:
                return expected
        return None
    finally:
        conn.close()


class _CDPError(Exception):
    pass


class _PageCDP:
    def __init__(self, ws, end):
        self.ws = ws
        self.end = end
        self.serial = 0
        self.document_url = None
        self.http_status = None
        self.read_counts = {'successful': 0, 'timeouts': 0, 'errors': 0}
        self.last_read_error = ''
        self.last_probe = {}
        self.check = None  # raises when the user cancels a long command

    def command(self, method, params=None, seconds=2):
        self.serial += 1
        identifier = self.serial
        deadline = min(self.end, time.monotonic() + seconds)
        if deadline <= time.monotonic():
            raise TimeoutError
        self.ws.send(json.dumps({'id': identifier, 'method': method, 'params': params or {}}))
        while time.monotonic() < deadline:
            wait = max(.01, deadline - time.monotonic())
            if self.check and seconds > 2:
                self.check()
                wait = min(wait, 1)
            try:
                reply = json.loads(self.ws.recv(timeout=wait))
            except TimeoutError:
                if time.monotonic() < deadline:
                    continue
                raise TimeoutError(f'no answer in {seconds:g} s') from None
            if not isinstance(reply, dict):
                continue
            if reply.get('id') != identifier:
                self._event(reply)
                continue  # browser event, or delayed response to an older call
            if 'error' in reply:
                raise _CDPError(method)
            return reply.get('result', {})
        raise TimeoutError

    def _event(self, event):
        # Only the status of the exact ordinary search document is evidence.
        # Do not retain other resources, headers, bodies or private endpoints.
        if event.get('method') != 'Network.responseReceived' or self.document_url is None:
            return
        params = event.get('params', {})
        if not isinstance(params, dict) or params.get('type') != 'Document':
            return
        response = params.get('response', {})
        if not isinstance(response, dict):
            return
        try:
            if not _same_search(response.get('url'), self.document_url):
                return
            status = response.get('status')
            if type(status) in (int, float) and status == int(status) and 100 <= status <= 599:
                self.http_status = int(status)
        except (ValueError, OverflowError, TypeError):
            pass

    def read(self):
        try:
            result = self.command('Runtime.evaluate', {
                'expression': _VISIBLE_SEARCH,
                'returnByValue': True,
                'awaitPromise': False,
            })
            if not isinstance(result, dict) or 'exceptionDetails' in result:
                raise _CDPError('Visible search page not ready.')
            remote = result.get('result')
            if not isinstance(remote, dict) or not isinstance(remote.get('value'), dict):
                raise _CDPError('Visible search page not ready.')
            self.read_counts['successful'] += 1
            return remote['value']
        except TimeoutError:
            self.read_counts['timeouts'] += 1
            self.last_read_error = 'runtime-timeout'
            raise
        except (_CDPError, ValueError, TypeError, WebSocketException, OSError):
            self.read_counts['errors'] += 1
            self.last_read_error = 'runtime-evaluation-error'
            raise

    def diagnostics(self):
        return {'runtimeReads': dict(self.read_counts), 'lastReadError': self.last_read_error,
                'finalProbe': dict(self.last_probe)}


# This constant script is evaluated only on the isolated page. Return a small,
# JSON-safe projection of public visible controls/cards, not document HTML,
# script text, page runtime state, or request information. No HTML injection or
# query-dependent JavaScript is generated. Scroll is deliberately not needed:
# rendered result cards below the fold remain visible ordinary page elements.
_VISIBLE_SEARCH = r'''(() => {
    const visible = e => {
        if (!e || !(e instanceof HTMLElement)) return false;
        if (e.closest('[hidden],[inert],[aria-hidden="true"],.visually_hidden,.visually-hidden,.sr-only')) return false;
        const r = e.getBoundingClientRect();
        if (!r.width || !r.height) return false;
        for (let a=e; a; a=a.parentElement) {
            const s=getComputedStyle(a);
            if (s.display === 'none' || s.visibility === 'hidden' || s.visibility === 'collapse' || s.opacity === '0') return false;
        }
        return true;
    };
    const clean = (v,n) => (v || '').replace(/\s+/g,' ').trim().slice(0,n);
    const direct = u => u.protocol === 'https:' &&
        (u.hostname === 'www.everand.com' || u.hostname === 'everand.com') &&
        !u.port && !u.username && !u.password && /^\/(podcast-show|podcast)\/[0-9]+(?:\/[^/]+)?\/?$/.test(u.pathname);
    const cards = [];
    const allArticles = Array.from(document.querySelectorAll('article[data-e2e="cell"]'));
    const visibleCards = allArticles.filter(visible).slice(0,100);
    let visibleTitles=0, directLinks=0, visibleDirectLinks=0;
    for (const card of visibleCards) {
        const titles = Array.from(card.querySelectorAll('[data-e2e="title"]')).filter(visible).map(e=>clean(e.innerText,500)).filter(Boolean);
        const links = [];
        const labels = [];
        for (const e of card.querySelectorAll('a[href]')) {
            try {
                const u=new URL(e.href);
                if (!direct(u)) continue;
                directLinks++;
                if (!visible(e)) continue;
                visibleDirectLinks++;
                u.search='';u.hash='';
                links.push(u.href.slice(0,2048));
                // The public overlay anchor's accessible name is ordinary
                // UI metadata (screen readers); never inspect arbitrary
                // hidden text or page state. Use only explicit aria-label or
                // its observed direct visually_hidden accessibility span.
                const label = clean(e.getAttribute('aria-label') ||
                     Array.from(e.children).filter(x=>
                         x.matches('span.visually_hidden') &&
                         !x.closest('[hidden],[inert],[aria-hidden="true"]') &&
                         getComputedStyle(x).display !== 'none' &&
                         getComputedStyle(x).visibility === 'visible'
                     ).map(x=>x.innerText).join(' '),500);
                if (label) labels.push(label);
            } catch (_) {}
        }
        visibleTitles += titles.length;
        const t = Array.from(new Set(titles));
        const l = Array.from(new Set(links));
        const a = Array.from(new Set(labels));
        if (t.length===1 && l.length===1) {
            // Prefer a verified accessible title when the visible title has
            // its exact prefix plus synopsis/truncation. Never invent it from
            // a slug, and reject unrelated/conflicting labels.
            const isPrefix = (full,prefix) => full === prefix ||
                (full.startsWith(prefix) && /^[:\s.?!—–-]/.test(full.slice(prefix.length)));
            const best = (a.length === 1 && isPrefix(t[0],a[0])) ? a[0] : t[0];
            cards.push({title:best,url:l[0]});
        }
    }
    const body = (document.body && document.body.innerText || '').slice(0,120000);
    const lines = body.split(/\r?\n/).map(x=>clean(x,350)).filter(Boolean);
    const count = lines.find(x=>/[0-9][0-9,]*\s*[-–—]\s*[0-9][0-9,]*\s+of\s+[0-9][0-9,]*\s+results?\b/i.test(x)) ||
                  lines.find(x=>/^\s*[0-9][0-9,]*\s+results?\b/i.test(x)) || '';
    const empty = lines.some(x=>/^(?:no results(?: found)?|no search results|we couldn['’]?t find any results|we couldn['’]?t find what you(?: are|'re|’re) looking for)[.!]?(?:\s+for\s+["“].{1,230}["”])?$/i.test(x));
    // A regular page also has global Sign In controls. Do not confuse those
    // with a browser challenge/login interstitial. Require a challenge page
    // title, unambiguous standalone message, or visible dedicated challenge
    // control with no rendered catalogue cards.
    const title = clean(document.title,160);
    const challengeTitle = /^(?:just a moment(?:\.\.\.)?|attention required!?|client challenge|access denied|request blocked|verify (?:you are|that you're) human|sign in(?: to everand)?|log in(?: to everand)?)(?:\s*\|.*)?$/i.test(title);
    const challengeLine = lines.slice(0,25).some(x=>/^(?:please )?(?:verify (?:you are|that you are|that you're|you're) human|checking your browser(?: before accessing.*)?|access denied|request blocked|unusual traffic|your request has been blocked|you have been blocked|enable javascript and cookies to continue)[.!]?$/i.test(x));
    const challengeControl = Array.from(document.querySelectorAll('iframe[title*="challenge" i],iframe[title*="captcha" i],#challenge-running,#challenge-stage')).some(visible);
    const next = Array.from(document.querySelectorAll('nav[aria-label="Pagination"] button[aria-label="next" i]')).filter(visible);
    const nextEnabled = next.length === 1 ?
        !next[0].disabled && next[0].getAttribute('aria-disabled') !== 'true' : null;
    const controls = Array.from(document.querySelectorAll('button,a,[role="button"],[role="tab"],[role="option"]')).filter(visible);
    const hasControl = re => controls.some(e=>re.test(clean(e.getAttribute('aria-label') || e.innerText,100)));
    const searchControl = Array.from(document.querySelectorAll('input[type="search"],input[placeholder*="search" i],input[aria-label*="search" i]')).some(visible);
    // Only counts/boolean markers and the already verified pagination text
    // are retained as diagnostics. Never export arbitrary page text or DOM.
    const markers = {searchControl, podcastsControl:hasControl(/^podcasts$/i),
        languageControl:hasControl(/^language(?:s|\s*\(\d+\))?$/i),
        consentControl:hasControl(/^(?:accept all(?: cookies)?|reject all(?: cookies)?|manage cookies|cookie settings|decline optional cookies)$/i),
        loadingControl:Array.from(document.querySelectorAll('[aria-busy="true"],[role="progressbar"]')).some(visible)};
    return {url:location.href.slice(0,2048), ready:document.readyState, cards,
        articleCount:Math.min(allArticles.length,10000), visibleCards:visibleCards.length, visibleTitles,
        directLinks, visibleDirectLinks, markers, paginationText:count, nextEnabled,
        empty, challenge:!cards.length && (challengeTitle||challengeLine||challengeControl)};
})()'''


def _clean_text(v, limit):
    if not isinstance(v, str):
        return ''
    clean = ''.join(' ' if unicodedata.category(c) in {'Cc', 'Cf'} else c for c in v)
    return ' '.join(clean.split())[:limit].strip()


def _pagination(text, page):
    text = _clean_text(text, 350)
    try:
        m = _COUNT.search(text)
        if m:
            start, end, total = (int(m[k].replace(',', '')) for k in ('start', 'end', 'total'))
            if 0 <= start <= end <= total <= 10**9 and (start > 0 or total == 0):
                return text, total, end < total
        m = _TOTAL_ONLY.match(text)
        if m:
            total = int(m['total'].replace(',', ''))
            if 0 <= total <= 10**9:
                return text, total, False if total == 0 else None
    except ValueError:
        pass
    # Do not retain arbitrary unverified page content as diagnostic data.
    return '', None, None


def _project_cards(raw):
    found = {}
    conflicted = set()
    if not isinstance(raw, list):
        return []
    for entry in raw[:MAX_CARDS]:
        if not isinstance(entry, dict):
            continue
        title, url = _clean_text(entry.get('title'), 500), entry.get('url')
        if not title or not isinstance(url, str):
            continue
        try:
            p = urlsplit(checked_url(url))
            key = route(url)
            if (not key or p.hostname not in _HOSTS or p.netloc not in _HOSTS
                    or p.path.startswith('/listen/') or public_catalogue_url(url) != url):
                continue
        except (TypeError, ValueError):
            continue
        if key in found and found[key]['title'] != title:
            conflicted.add(key)
        else:
            found[key] = {'title': title, 'url': url}
    return [v for k, v in found.items() if k not in conflicted]


def _safe_html(cards):
    # Existing catalogue parser expects these public markers. This synthetic
    # projection contains no page source, hidden text or active content.
    return ('<html><body>' + ''.join(
        '<article data-e2e="cell"><a href="' + html.escape(c['url'], quote=True) +
        '"></a><p data-e2e="title">' + html.escape(c['title']) + '</p></article>'
        for c in cards) + '</body></html>').encode('utf-8')


def _final_url_parts(value):
    """Recognize documented public route normalization without widening input navigation.
    Everand's observed Language > Clear all action omits page=1 from its
    resulting public URL. Missing page therefore means only the first page;
    never accept it as a later page or lose the all-language requirement.
    """
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError('Invalid final public search route.')
    try:
        checked = checked_url(value)
        p = urlsplit(checked)
        q = parse_qs(p.query, strict_parsing=True, keep_blank_values=True, max_num_fields=5)
        if checked != value or p.hostname not in _HOSTS or p.netloc not in _HOSTS or p.path != '/search':
            raise ValueError
        if any(len(v) != 1 for v in q.values()):
            raise ValueError
        core = {'query', 'content_type'}
        supplied_page = 'page' in q
        keys = set(q) - {'page'}
        if keys not in (core, core | {'ct_lang', 'filters'}):
            raise ValueError
        all_language = keys != core
        if all_language:
            # Pair-list preserves duplicate keys, so only the single known
            # language key/value is accepted (different JSON whitespace is
            # harmless serialization; arbitrary additional filters are not).
            language = json.loads(q['filters'][0], object_pairs_hook=list)
            if q['ct_lang'] != ['0'] or language != [('language', ['0'])]:
                raise ValueError
        normalized = {'query': q['query'][0], 'content_type': q['content_type'][0],
                      'page': q.get('page', ['1'])[0]}
        if all_language:
            normalized.update(ct_lang='0', filters='{"language":["0"]}')
        actual = _url_parts('https://www.everand.com/search?' + urlencode(normalized))
        return (*actual, supplied_page)
    except (TypeError, ValueError, KeyError, UnicodeError):
        raise ValueError('Invalid final public search route.') from None


def _same_search(value, wanted):
    try:
        actual = _final_url_parts(value)
        return (actual[0].casefold(), *actual[1:3]) == (wanted[0].casefold(), *wanted[1:])
    except (TypeError, ValueError):
        return False


def _probe_diagnostics(raw, wanted):
    """Bounded public DOM counts/state, no raw URL, result metadata or page text."""
    def count(key):
        value = raw.get(key)
        return min(value, 10000) if type(value) is int and value >= 0 else None
    current = raw.get('url')
    info = {'routeRecognized': False, 'queryMatches': False, 'pageMatches': False,
            'allLanguageMatches': False, 'explicitPageParameter': None}
    try:
        name, page, language, explicit = _final_url_parts(current)
        info.update(routeRecognized=True, queryMatches=name.casefold() == wanted[0].casefold(),
                    pageMatches=page == wanted[1], allLanguageMatches=language == wanted[2],
                    explicitPageParameter=explicit)
    except ValueError:
        pass
    markers = raw.get('markers')
    flags = ('searchControl', 'podcastsControl', 'languageControl', 'consentControl', 'loadingControl')
    cards = raw.get('cards')
    ready = raw.get('ready')
    total = _pagination(raw.get('paginationText'), wanted[1])[1]
    return {**info, 'routeMatches': _same_search(current, wanted),
            'readyState': ready if isinstance(ready, str) and ready in {'loading', 'interactive', 'complete'} else 'unknown',
            'articleCount': count('articleCount'), 'visibleCards': count('visibleCards'),
            'visibleTitles': count('visibleTitles'), 'directLinks': count('directLinks'),
            'visibleDirectLinks': count('visibleDirectLinks'),
            'projectedCards': min(len(cards), MAX_CARDS) if isinstance(cards, list) else None,
            'validatedCards': len(_project_cards(cards)), 'recognizedTotal': total,
            'challengeMarker': raw.get('challenge') is True, 'emptyMarker': raw.get('empty') is True,
            'controls': {k: markers.get(k) is True for k in flags} if isinstance(markers, dict) else {}}


def _state(raw, wanted):
    if not isinstance(raw, dict):
        return 'pending', [], '', None, None
    current = raw.get('url')
    if not _same_search(current, wanted):
        # A navigation can briefly be about:blank. Never consume cards from a
        # different page/query. Return a fixed reason for a visible challenge;
        # don't retain a redirect URL or any potentially sensitive tokens.
        if raw.get('challenge') is True:
            return 'challenge', [], '', None, None
        return 'pending', [], '', None, None
    cards = _project_cards(raw.get('cards'))
    text, total, has_next = _pagination(raw.get('paginationText'), wanted[1])
    button = raw.get('nextEnabled')
    if type(button) is bool:
        has_next = button if has_next is None or has_next == button else None
    if cards:
        return 'success', cards, text, total, has_next
    if raw.get('challenge') is True:
        return 'challenge', [], '', None, None
    if ((raw.get('empty') is True or total == 0) and raw.get('ready') == 'complete'
            and raw.get('visibleCards') == 0):
        return 'empty', [], text, total if total is not None else 0, False
    return 'pending', [], text, total, has_next


def _result(status, started, detail, browser='', cards=None, pagination='', total=None, has_next=None, http_status=None, diagnostics=None):
    return {'status': status, 'detail': detail, 'browser': browser,
            'elapsedSeconds': round(max(0, time.monotonic() - started), 3),
            'html': _safe_html(cards or []) if status in {'success', 'empty'} else None,
            'publicCardCount': len(cards or []), 'paginationText': pagination,
            'reportedTotal': total, 'hasNextPage': has_next, 'httpStatus': http_status,
            'diagnostics': diagnostics or {}}


def _wait_for_results(page, wanted, start):
    previous = None
    stable_since = 0.0
    saw_cards = None
    while time.monotonic() < page.end:
        try:
            raw = page.read()
            page.last_probe = _probe_diagnostics(raw, wanted)
            state = _state(raw, wanted)
            if not _same_search(raw.get('url'), wanted):
                saw_cards = None
        except (TimeoutError, _CDPError, ValueError, TypeError):
            state = ('pending', [], '', None, None)
        status, cards, text, total, has_next = state
        if page.http_status in {401, 403, 429}:
            return 'challenge', [], '', None, None
        if status == 'challenge':
            return state
        if status in {'success', 'empty'}:
            # A rendering shell or loading indicator is NOT an empty page.
            # Let hydration settle and require a consistent visible snapshot;
            # a positively observed set may survive a late transient context
            # reset, but never return data on a challenge.
            if status == 'success':
                saw_cards = state
            fingerprint = (status, tuple((c['title'], c['url']) for c in cards), text, total, has_next)
            if fingerprint != previous:
                previous, stable_since = fingerprint, time.monotonic()
            elif (time.monotonic() - stable_since >= .8 and time.monotonic() - start >= 2):
                return state
        else:
            previous = None
        time.sleep(min(POLL_SECONDS, max(0, page.end - time.monotonic())))
    return saw_cards or ('timeout', [], '', None, None)


def _attempt(browser, url, wanted, start, deadline, visible):
    """Return (result, navigated); only try another installed browser on startup failure."""
    label = Path(browser).name
    proc = None
    page = None
    navigated = False
    with tempfile.TemporaryDirectory(prefix='fsd-everand-public-', ignore_cleanup_errors=True) as td:
        profile = Path(td) / 'profile'
        try:
            flags = ({'creationflags': getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) |
                       (0 if visible else getattr(subprocess, 'CREATE_NO_WINDOW', 0))} if os.name == 'nt'
                     else {'start_new_session': True})
            proc = _start_owned_browser(_browser_args(browser, profile, visible),
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, **flags)
            ws_url = None
            startup = min(deadline, time.monotonic() + 8)
            while time.monotonic() < startup and proc.poll() is None:
                port = _port_from_profile(profile)
                if port:
                    try:
                        ws_url = _local_page_socket(port, min(.7, max(.05, startup - time.monotonic())))
                    except (OSError, http.client.HTTPException, ValueError, TypeError):
                        pass
                    if ws_url:
                        break
                time.sleep(min(.15, max(0, startup - time.monotonic())))
            if not ws_url:
                return _result('browser-error', start, 'Browser did not expose its isolated local page.', label), False
            # proxy=None and verified ws://127.0.0.1 URL ensure debugging
            # commands never travel over external proxies. No Origin is set;
            # no --remote-allow-origins, stealth or sandbox disabling required.
            with connect(ws_url, proxy=None, compression=None, max_size=MAX_WIRE_BYTES,
                         open_timeout=min(2, max(.05, deadline - time.monotonic())),
                         close_timeout=.2, ping_interval=None) as ws:
                page = _PageCDP(ws, deadline)
                try:
                    page.document_url = wanted
                    # A passive event listener records only the exact public
                    # document status code. No request headers or responses
                    # of other resources are retained or inspected.
                    try:
                        page.command('Network.enable', seconds=1)
                    except (TimeoutError, _CDPError):
                        pass
                    navigated = True
                    try:
                        nav = page.command('Page.navigate', {'url': url}, seconds=8)
                        if isinstance(nav, dict) and nav.get('errorText') and nav['errorText'] != 'net::ERR_ABORTED':
                            denied = page.http_status in {401, 403, 429}
                            return _result('challenge' if denied else 'browser-error', start,
                                           'Public search access was denied; stopped without bypass.' if denied else
                                           'Public search navigation did not load.', label, http_status=page.http_status, diagnostics=page.diagnostics()), True
                    except TimeoutError:
                        # Page.navigate may wait for its network commit; it is
                        # safe to read the public DOM after the pending reply.
                        pass
                    status, cards, pagination, total, has_next = _wait_for_results(page, wanted, time.monotonic())
                    # A denied/rate-limited document without visible cards
                    # is an access challenge, not a missing name or retry cue.
                    if status == 'timeout' and page.http_status in {401, 403, 429}:
                        status = 'challenge'
                    detail = {
                        'success': 'Rendered public catalogue result cards.',
                        'empty': 'Public page explicitly reported no results.',
                        'challenge': 'Public page displayed an access or sign-in challenge; stopped without bypass.',
                        'timeout': 'Public page did not expose readable result cards before the time limit.',
                    }[status]
                    return _result(status, start, detail, label, cards, pagination, total, has_next,
                                   page.http_status, page.diagnostics()), True
                finally:
                    # Graceful close normally shuts down the full isolated
                    # browser tree. Final process cleanup is still mandatory.
                    try:
                        if deadline - time.monotonic() > .15:
                            page.command('Browser.close', seconds=.3)
                    except (WebSocketException, OSError, _CDPError, ValueError, TypeError):
                        pass
        except (OSError, subprocess.SubprocessError, WebSocketException, _CDPError, ValueError, TypeError):
            return _result('browser-error', start, 'Installed browser could not finish the public search.', label,
                           http_status=page.http_status if page else None,
                           diagnostics=page.diagnostics() if page else {}), navigated
        finally:
            if proc is not None:
                _release_owned_browser(proc)


def render_public_catalogue(url, visible=False):
    """Render one page of anonymous public search results, with bounded diagnostics.

    Default is no visible windows. Explicit opt-in may display one ordinary
    temporary window; it does not reuse the user's profile, sign in, submit any
    challenge or change access rules. Never infer availability from a timeout.
    """
    start = time.monotonic()
    try:
        wanted = _url_parts(url)
    except ValueError:
        return _result('invalid-url', start, 'Only a public Everand podcast search page is allowed.')
    if type(visible) is not bool:
        return _result('invalid-url', start, 'Invalid rendering mode.')
    if not _BROWSER_SLOTS.acquire(blocking=False):
        return _result('browser-error', start, 'Public search browser is busy. Try again.')
    try:
        paths = _browser_paths()
        if not paths:
            return _result('no-browser', start, 'No installed Chromium, Chrome or Edge browser was found.')
        deadline = start + BROWSER_SECONDS
        last = None
        for browser in paths:
            if time.monotonic() >= deadline - 1:
                break
            try:
                last, navigated = _attempt(browser, url, wanted, start, deadline, visible)
            except (OSError, subprocess.SubprocessError):
                # A temporary-profile / launch failure cannot be evidence of
                # a successful search or of an empty catalogue.
                last = _result('browser-error', start, 'Could not initialize an isolated browser profile.', Path(browser).name)
                navigated = False
            if navigated or last['status'] != 'browser-error':
                last['elapsedSeconds'] = round(time.monotonic() - start, 3)
                last['pageUrl'] = url
                return last
        if last is not None:
            last['elapsedSeconds'] = round(time.monotonic() - start, 3)
            last['pageUrl'] = url
            return last
        return _result('timeout', start, 'Public search browser could not be started before the time limit.')
    finally:
        _BROWSER_SLOTS.release()
