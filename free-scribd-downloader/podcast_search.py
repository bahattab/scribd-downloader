"""Anonymous podcast name search using ordinary public directory metadata.

Search results are unconfirmed public-directory candidates, not evidence of
membership in Everand's catalogue. Only a selected server-side result is
resolved against its publisher RSS. Never request directory preview/media URLs.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urljoin

from documents import checked_url, fetch, Unavailable, TemporaryFailure
from everand_discovery import (apple_rows, apple_candidates, normal, parsed_date, publisher_agrees,
                               route, public_catalogue_url)
from podcasts import MUSIC_TITLE, public_podcast_url, read_feed, list_feed


MAX_RESULTS = 30
PROVIDER = 'Apple Podcasts'
QUERY_ERROR = 'Enter a podcast or episode name (2–200 characters), not a URL.'
KINDS = ('all', 'show', 'episode')
SOURCE_HOSTS = {'podcasts.apple.com', 'itunes.apple.com'}
EVERAND = 'Everand'
MAX_DOM_BYTES = 8 * 1024 * 1024
BROWSER_SECONDS = 20
_DEFAULT_RENDERER = object()


def _text(value, limit):
    if not isinstance(value, str):
        return ''
    # Do not allow remote control/bidi characters into the display or persisted
    # queue. Metadata is text only, never interpreted as markup.
    clean = ''.join(' ' if unicodedata.category(c) in {'Cc', 'Cf'} else c for c in value)
    return ' '.join(clean.split())[:limit].strip()


def _query(value):
    if not isinstance(value, str):
        raise ValueError(QUERY_ERROR)
    if any(unicodedata.category(c) in {'Cc', 'Cf'} for c in value):
        raise ValueError(QUERY_ERROR)
    value = ' '.join(value.split())
    if not 2 <= len(value) <= 200 or not normal(value):
        raise ValueError(QUERY_ERROR)
    if (re.search(r'(?i)(?:://|^\s*(?:https?|ftp|file|data|javascript):|\bwww\.|\b(?:everand|scribd|slideshare|itunes|podcasts\.apple)\.com\b)', value)
            or re.fullmatch(r'(?i)[\w-]+(?:\.[\w-]+)+(?::\d+)?(?:[/#?].*)?', value)
            or any(c in '<>{}\\' for c in value)):
        raise ValueError(QUERY_ERROR)
    return value


def _directory_link(value):
    try:
        if not isinstance(value, str):
            return ''
        url = checked_url(value)
        parsed = urlsplit(url)
        if parsed.hostname not in SOURCE_HOSTS or not re.search(r'/podcast(?:/|$)', parsed.path):
            return ''
        return url
    except (ValueError, TypeError):
        return ''


def _search_link(query, kind):
    # If a metadata row lacks a page link, expose the actual public directory
    # request instead of inventing a page for the result.
    return 'https://itunes.apple.com/search?' + urlencode({
        'term': query, 'media': 'podcast',
        'entity': 'podcast' if kind == 'show' else 'podcastEpisode', 'limit': 50})


def _valid_source(value):
    if not isinstance(value, str):
        return False
    if _directory_link(value) == value:
        return True
    try:
        p = urlsplit(checked_url(value))
        return p.hostname == 'itunes.apple.com' and p.path == '/search' and bool(p.query)
    except (TypeError, ValueError):
        return False


def _music(row):
    # Apple show genres are strings, whereas episode genres may contain
    # {'name': ..., 'id': ...} objects. Do not use previewUrl/episodeUrl.
    genres = row.get('genres', [])
    vals = [row.get('primaryGenreName', '')]
    if isinstance(genres, list):
        vals.extend(g.get('name', '') if isinstance(g, dict) else g for g in genres)
    return any(normal(v).split()[:1] == ['music'] for v in vals if isinstance(v, str))


def _record(row, kind, query):
    if not isinstance(row, dict) or _music(row):
        return None
    if kind == 'episode':
        if row.get('wrapperType') != 'podcastEpisode':
            return None
        title = _text(row.get('trackName'), 500)
        show = _text(row.get('collectionName'), 250)
        day = parsed_date(row.get('releaseDate', '')) or ''
        # Episode lookup may omit artistName entirely. Resolve the publisher
        # via a separate matching show directory entry only when selected.
        publisher = _text(row.get('collectionArtistName') or row.get('artistName'), 250)
        if not day:
            return None
    else:
        # Apple show rows historically have wrapperType=track/kind=podcast.
        if row.get('wrapperType') == 'podcastEpisode' or row.get('kind') not in (None, '', 'podcast'):
            return None
        title = show = _text(row.get('collectionName'), 250)
        publisher = _text(row.get('artistName'), 250)
        day = ''
        if not normal(publisher):
            return None
    if not normal(title) or not normal(show) or MUSIC_TITLE.search(title) or MUSIC_TITLE.search(show):
        return None
    try:
        if not isinstance(row.get('feedUrl'), str):
            return None
        feed = public_podcast_url(row['feedUrl'])
    except (TypeError, ValueError):
        return None
    source_url = (_directory_link(row.get('trackViewUrl')) or
                  _directory_link(row.get('collectionViewUrl')) or _search_link(query, kind))
    return {'kind': kind, 'title': title, 'show': show, 'publisher': publisher,
            'date': day, 'sourceUrl': source_url, 'feed': feed, 'provider': PROVIDER,
            'everandVerified': False, 'catalogueStatus': 'unverified'}


def _score(query, record):
    # Keep genuinely matching partial names; rank episode title matches
    # before its parent show or publisher matches. The directory remains a
    # candidate source, so a relevance score is never identity evidence.
    q = normal(query)
    title, show, publisher = (normal(record[k]) for k in ('title', 'show', 'publisher'))
    if title == q:
        return 100
    if title.startswith(q):
        return 90
    if q in title:
        return 80
    if show == q:
        return 75
    if show.startswith(q):
        return 70
    if q in show:
        return 60
    words = (title + ' ' + show + ' ' + publisher).split()
    if all(any(w.startswith(part) for w in words) for part in q.split()):
        return 40
    return 0


def _identity(record):
    if record['kind'] == 'show':
        return ('show', record['feed'])
    return ('episode', record['feed'], normal(record['show']),
            normal(record['title']), record['date'])


def _ranked(rows, kind, query):
    unique, conflicted = {}, set()
    for row in rows:
        r = _record(row, kind, query)
        if r is None or not _score(query, r):
            continue
        k = _identity(r)
        old = unique.get(k)
        if old:
            if (normal(old['title']) != normal(r['title']) or
                    (old['publisher'] and r['publisher'] and
                     not publisher_agrees(old['publisher'], r['publisher']))):
                conflicted.add(k)
            elif not old['publisher'] and r['publisher']:
                unique[k] = r
        else:
            unique[k] = r
    return sorted((r for k, r in unique.items() if k not in conflicted),
                  key=lambda r: -_score(query, r))


def everand_search_url(query):
    return 'https://www.everand.com/search?' + urlencode({
        'query': _query(query), 'content_type': 'podcasts', 'page': 1})


def _browser_path():
    # Use fixed standard system installations, not arbitrary files from a page,
    # user profile or downloaded browser bundle. No browser is installed here.
    if os.name == 'nt':
        roots = [os.environ.get(key) for key in ('ProgramFiles(x86)', 'ProgramFiles', 'ProgramW6432')]
        paths = [Path(root) / relative for root in roots if root
                 for relative in ('Microsoft/Edge/Application/msedge.exe',
                                  'Google/Chrome/Application/chrome.exe')]
        if os.environ.get('LOCALAPPDATA'):
            paths.append(Path(os.environ['LOCALAPPDATA']) / 'Google/Chrome/Application/chrome.exe')
    elif sys.platform == 'darwin':
        paths = [Path('/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'),
                 Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')]
    else:
        paths = [Path(v) for v in ('/usr/bin/google-chrome', '/usr/bin/microsoft-edge',
                                   '/usr/bin/chromium', '/usr/bin/chromium-browser')]
    return next((str(p) for p in paths if p.is_file()), None)


def _stop_owned_browser(proc):
    # Own only the process/group we started. Never kill browser names or use a
    # pre-existing user profile. The normal --dump-dom process exits itself.
    try:
        if os.name == 'nt':
            if proc.poll() is None:
                subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=2, check=False, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        else:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    except (OSError, subprocess.SubprocessError):
        pass
    finally:
        if proc.poll() is None:
            try: proc.kill()
            except OSError: pass
        try: proc.wait(timeout=2)
        except (OSError, subprocess.SubprocessError): pass


def render_everand_search(url):
    """Return ordinary browser-rendered public search DOM, or None.

    This is only a publicly visible search UI navigation. Browser scripts are
    handled by the ordinary installed browser; this code never inspects/
    discovers a private API or extracts hidden page data. Isolated temporary
    profile, no login, sandbox remains enabled, bounded time and output.
    """
    from urllib.parse import parse_qs
    try:
        p = urlsplit(checked_url(url))
        q = parse_qs(p.query)
        if (p.hostname != 'www.everand.com' or p.path != '/search'
                or q.get('content_type') != ['podcasts'] or q.get('page') != ['1']
                or len(q.get('query', [])) != 1 or everand_search_url(q['query'][0]) != url):
            return None
    except (TypeError, ValueError):
        return None
    browser = _browser_path()
    if not browser:
        return None
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-catalogue-', ignore_cleanup_errors=True) as td:
            profile = str(Path(td) / 'profile')
            # Standard headless modes only, no --no-sandbox, stealth flags,
            # saved cookies, passwords or use of the user's normal profile.
            argv = [browser, '--headless', '--disable-gpu', '--no-first-run',
                    '--no-default-browser-check', '--disable-extensions', '--disable-sync',
                    '--disable-background-networking', '--window-size=1280,900',
                    '--user-data-dir=' + profile, '--dump-dom', '--virtual-time-budget=12000',
                    url]
            flags = ({'creationflags': getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) |
                       getattr(subprocess, 'CREATE_NO_WINDOW', 0)} if os.name == 'nt'
                     else {'start_new_session': True})
            with tempfile.TemporaryFile() as output:
                proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=output,
                                        stderr=subprocess.DEVNULL, **flags)
                deadline = time.monotonic() + BROWSER_SECONDS
                try:
                    while proc.poll() is None:
                        if time.monotonic() >= deadline or os.fstat(output.fileno()).st_size > MAX_DOM_BYTES:
                            return None
                        time.sleep(.1)
                    if proc.returncode != 0 or os.fstat(output.fileno()).st_size > MAX_DOM_BYTES:
                        return None
                    output.seek(0)
                    return output.read(MAX_DOM_BYTES + 1)
                finally:
                    _stop_owned_browser(proc)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


class _CatalogueCards(HTMLParser):
    """Read observed visible Everand search cards, not page script payloads.

    Observed public search DOM uses article[data-e2e=cell] with a public
    overlay link and p[data-e2e=title]. Require a unique title+route pair;
    never infer a show/episode identity from a descriptive URL slug.
    """
    VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    HIDDEN = {'script','style','template','noscript','iframe','svg','object','head'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.frames = []
        self.cards = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.VOID:
            return
        hidden = (self.frames[-1]['hidden'] if self.frames else False) or (
            tag in self.HIDDEN or 'hidden' in a or 'inert' in a or a.get('aria-hidden') == 'true' or
            bool(re.search(r'display\s*:\s*none|visibility\s*:\s*hidden', a.get('style') or '', re.I)) or
            bool(re.search(r'\b(?:visually_hidden|visually-hidden|sr-only)\b', a.get('class') or '')))
        frame = {'tag': tag, 'hidden': hidden,
                 'card': {'links': set(), 'titles': set()} if not hidden and tag == 'article'
                         and a.get('data-e2e') == 'cell' else None,
                 'title': [] if not hidden and a.get('data-e2e') == 'title' else None}
        if not hidden and tag == 'a':
            card = next((f['card'] for f in reversed(self.frames) if f['card'] is not None), None)
            if card is not None:
                try:
                    url = urljoin('https://www.everand.com/search', a.get('href') or '')
                    parsed = urlsplit(url)
                    # Do not use player links, private endpoints, search links
                    # masquerading as content or any off-platform link.
                    if route(url) and not parsed.path.startswith('/listen/'):
                        card['links'].add(public_catalogue_url(url))
                except (TypeError, ValueError):
                    pass
        self.frames.append(frame)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)
    def handle_data(self, text):
        if not self.frames or self.frames[-1]['hidden']:
            return
        for frame in self.frames:
            if frame['title'] is not None and len(frame['title']) < 100:
                frame['title'].append(text[:1000])
    def handle_endtag(self, tag):
        i = next((i for i in range(len(self.frames)-1,-1,-1) if self.frames[i]['tag'] == tag), None)
        if i is None:
            return
        while len(self.frames) > i:
            frame = self.frames.pop()
            if frame['title'] is not None:
                title = _text(' '.join(frame['title']), 500)
                card = next((f['card'] for f in reversed(self.frames) if f['card'] is not None), None)
                if title and card is not None:
                    card['titles'].add(title)
            card = frame['card']
            if card is not None and len(card['titles']) == 1 and len(card['links']) == 1 and len(self.cards) < 100:
                title, url = next(iter(card['titles'])), next(iter(card['links']))
                self.cards.append((title, url))


def parse_everand_cards(payload, query, kind):
    if not isinstance(payload, bytes) or len(payload) > MAX_DOM_BYTES:
        return []
    parser = _CatalogueCards()
    try:
        parser.feed(payload.decode('utf-8', 'replace'))
        parser.close()
    except (ValueError, RecursionError):
        return []
    found, conflicted = {}, set()
    for title, url in parser.cards:
        id_key = route(url)
        label = id_key[0]
        if kind not in ('all', label) or not normal(title) or MUSIC_TITLE.search(title):
            continue
        r = {'kind': label, 'title': title, 'show': title if label == 'show' else '',
             'publisher': '', 'date': '', 'sourceUrl': url, 'provider': EVERAND,
             'everandVerified': True, 'everandListed': True,
             'catalogueStatus': 'public-listing-observed'}
        if not _score(query, r):
            continue
        if id_key in found and normal(found[id_key]['title']) != normal(title):
            conflicted.add(id_key)
        else:
            found[id_key] = r
    return [r for key, r in found.items() if key not in conflicted]


def _merge_catalogue(catalogue, directory):
    # A unique same-title publisher-directory show is a useful directory
    # publisher hint but does not prove the RSS identity of an Everand listing.
    # We cannot merge episode cards which publish neither parent nor date.
    used = set()
    records = []
    for r in catalogue:
        if r['kind'] == 'show':
            matches = [(i, a) for i, a in enumerate(directory) if a['kind'] == 'show'
                       and normal(a['title']) == normal(r['title'])]
            if len(matches) == 1 and sum(normal(x['title']) == normal(r['title']) and x['kind'] == 'show'
                                         for x in catalogue) == 1:
                i, a = matches[0]
                used.add(i)
                r = {**r, 'publisher': a['publisher'], 'directoryProvider': PROVIDER,
                     'directorySourceUrl': a['sourceUrl'], 'directoryMatchStatus': 'title-only-hint'}
        records.append(r)
    return records + [r for i, r in enumerate(directory) if i not in used]


def search_podcasts(query, kind='all', transport=fetch, *, catalogue_renderer=_DEFAULT_RENDERER):
    """Search public Everand catalogue when renderable, plus public directory.

    Normal runtime uses an installed standard browser if available. Tests with
    an injected HTTP transport don't launch a real browser unless explicitly
    opted in via catalogue_renderer. The public directory remains available
    when Everand's client-rendered page cannot be rendered.
    """
    query = _query(query)
    if kind not in KINDS:
        raise ValueError('Choose all, show, or episode search.')
    kinds = ('show', 'episode') if kind == 'all' else (kind,)
    page = everand_search_url(query)
    if catalogue_renderer is _DEFAULT_RENDERER:
        catalogue_renderer = render_everand_search if transport is fetch else None
    groups = {}
    warnings = []
    catalogue = []
    status = 'not-requested'

    def directory(label):
        return _ranked(apple_rows(query, transport, entity='podcast' if label == 'show' else 'podcastEpisode'),
                       label, query)
    # Ordinary browser render and bounded public directory requests can overlap.
    with ThreadPoolExecutor(max_workers=len(kinds) + bool(catalogue_renderer)) as pool:
        browser_future = pool.submit(catalogue_renderer, page) if catalogue_renderer else None
        jobs = {label: pool.submit(directory, label) for label in kinds}
        for label, future in jobs.items():
            try:
                groups[label] = future.result()
            except (Unavailable, TemporaryFailure, ValueError, TypeError):
                warnings.append(f'{label.capitalize()} directory search was unavailable.')
        if browser_future is not None:
            try:
                catalogue = parse_everand_cards(browser_future.result(), query, kind)
            except (OSError, TemporaryFailure, Unavailable, ValueError, TypeError):
                catalogue = []
            status = 'public-listings-observed' if catalogue else 'unavailable'
            if not catalogue:
                warnings.append('Everand public search results could not be rendered. Public publisher directory candidates are shown.')

    if not groups and not catalogue:
        raise TemporaryFailure('No public podcast directory was available. Try again later.')
    if kind == 'all' and len(groups) == 2:
        shows, episodes = groups['show'], groups['episode']
        half = MAX_RESULTS // 2
        shows_n = min(len(shows), MAX_RESULTS - min(len(episodes), half))
        episodes_n = MAX_RESULTS - shows_n
        chosen = shows[:shows_n] + episodes[:episodes_n]
    else:
        chosen = next(iter(groups.values()), [])[:MAX_RESULTS]
    chosen = _merge_catalogue(catalogue, chosen)
    # Actual Everand public results come first as a tie-breaker; keep useful
    # exact-title publisher candidates visible even with a large catalogue page.
    chosen.sort(key=lambda r: (-_score(query, r), not r.get('everandListed', False)))
    if kind == 'all':
        shows = [r for r in chosen if r['kind'] == 'show']
        episodes = [r for r in chosen if r['kind'] == 'episode']
        if len(chosen) > MAX_RESULTS:
            shows_n = min(len(shows), MAX_RESULTS - min(len(episodes), MAX_RESULTS // 2))
            chosen = shows[:shows_n] + episodes[:MAX_RESULTS - shows_n]
            chosen.sort(key=lambda r: (-_score(query, r), not r.get('everandListed', False)))
    chosen = chosen[:MAX_RESULTS]
    return {'query': query, 'kind': kind, 'results': chosen,
            'partial': bool(warnings), 'warnings': warnings,
            'provider': PROVIDER if not catalogue else 'Everand / Apple Podcasts',
            'everandVerified': False, 'everandSearchUrl': page, 'everandSearchStatus': status}


def _resolve_catalogue(record, transport):
    title = _text(record.get('title'), 500)
    url = record.get('sourceUrl')
    kind = record.get('kind')
    if (not normal(title) or MUSIC_TITLE.search(title) or not isinstance(url, str)
            or route(url) is None or route(url)[0] != kind
            or public_catalogue_url(url) != url or not record.get('everandListed')
            or record.get('catalogueStatus') != 'public-listing-observed'):
        raise ValueError('Invalid podcast search result.')
    result = list_feed(url, transport=transport)
    # Catalogue search only observed the listing link/title. Never silently
    # replace the actual selected title with a similar/sluggish URL candidate.
    if kind == 'show':
        matched = normal(result['title']) == normal(title)
    else:
        matched = (len(result['episodes']) == 1 and
                   normal(result['episodes'][0]['title']) == normal(title))
    if not matched:
        raise Unavailable('The selected Everand search title does not match the resolved publisher RSS.')
    hint = _text(record.get('publisher'), 250)
    if hint and not publisher_agrees(hint, result['publisher']):
        raise Unavailable('The selected Everand search publisher hint does not match the resolved RSS.')
    verified = result.get('discoveryMethod', '').startswith('everand-public-metadata')
    # Retain existing evidence/gating for actual catalogue metadata. A listing
    # alone (or previously corroborated catalogue alias) is not RSS identity.
    if not verified:
        result = {**result, 'identityConfirmationRequired': True,
                  'mappingNote': (result.get('mappingNote', '') +
                                  ' Public search listing was observed; exact Everand RSS identity is not independently verified. '
                                  'Explicitly confirm the candidate identity before downloading.').strip()}
    return {**result, 'searchProvider': EVERAND, 'everandListed': True,
            'everandVerified': verified, 'source': url}

def resolve_search_result(record, transport=fetch):
    """Verify a server-cached candidate's actual publisher RSS before preview.

    Do not accept client-supplied directory metadata. The manager's opaque
    search ticket is the trust boundary. This function additionally validates
    the shape/URLs and independently verifies the selected feed identity.
    """
    if not isinstance(record, dict) or record.get('kind') not in ('show', 'episode'):
        raise ValueError('Invalid podcast search result.')
    if record.get('provider') == EVERAND:
        return _resolve_catalogue(record, transport)
    kind = record['kind']
    title = _text(record.get('title'), 500)
    show = _text(record.get('show'), 250)
    publisher = _text(record.get('publisher'), 250)
    day = parsed_date(record.get('date', '')) or ''
    source_url = record.get('sourceUrl')
    if (record.get('provider') != PROVIDER or record.get('everandVerified') is not False
            or not normal(title) or not normal(show) or not _valid_source(source_url)
            or MUSIC_TITLE.search(title) or MUSIC_TITLE.search(show)):
        raise ValueError('Invalid podcast search result.')
    try:
        feed = public_podcast_url(record.get('feed'))
    except (TypeError, ValueError) as exc:
        raise ValueError('Invalid podcast search result.') from exc
    if kind == 'show' and (not publisher or normal(title) != normal(show)):
        raise ValueError('Invalid podcast search result.')
    if kind == 'episode':
        if not day:
            raise ValueError('Invalid podcast search result.')
        # Correlate the selected episode with the exact show directory feed,
        # even when the episode search response omits its publisher.
        found = apple_candidates(show, transport, public_podcast_url)
        artist = found.get(feed)
        if not artist or (publisher and not publisher_agrees(publisher, artist)):
            raise Unavailable('Podcast directory publisher does not match the selected feed.')
        publisher = artist
    result = read_feed(feed, transport)
    if (normal(result['title']) != normal(show) or
            not publisher_agrees(publisher, result['publisher'])):
        raise Unavailable('The selected directory result does not match the publisher RSS title or publisher.')
    episodes = result['episodes']
    if kind == 'episode':
        episodes = [ep for ep in episodes if normal(ep['title']) == normal(title)
                    and parsed_date(ep['date']) == day]
        if len(episodes) != 1:
            raise Unavailable('The selected episode does not match exactly one public RSS title and release date.')
        if episodes[0].get('bulkEligible') is False or episodes[0].get('music') is True:
            raise Unavailable('The selected episode is not an eligible public spoken-word MP3 enclosure.')
    note = ('Public directory and publisher RSS title/publisher'
            + (' and exact episode title/date' if kind == 'episode' else '')
            + ' matched. Everand catalogue membership is not independently verified. '
              'Explicitly confirm the candidate identity before downloading.')
    return {**result, 'source': source_url, 'episodes': episodes,
            'discoveryMethod': 'public-directory-name-search', 'mappingNote': note,
            'identityConfirmationRequired': True, 'matchedEpisodeSamples': 0,
            'directoryPublisher': publisher, 'episodeDateVerified': False,
            'directoryEpisodeDateVerified': kind == 'episode',
            'showSource': '', 'episodeSource': '',
            'searchProvider': PROVIDER, 'everandVerified': False}
