"""Anonymous podcast name search using ordinary public directory metadata.

Search results are unconfirmed public-directory candidates, not evidence of
membership in Everand's catalogue. Only a selected server-side result is
resolved against its publisher RSS. Never request directory preview/media URLs.
"""
from __future__ import annotations

import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit, urljoin

from documents import checked_url, fetch, Unavailable, TemporaryFailure
from everand_discovery import (apple_rows, apple_candidates, normal, parsed_date, publisher_agrees,
                               route, public_catalogue_url)
from podcasts import MUSIC_TITLE, public_podcast_url, read_feed, list_feed


MAX_RESULTS = 30  # page size for the bounded public directory only
MAX_CATALOGUE_PAGE = 1000
SOURCES = ('auto', 'everand', 'directory')
PROVIDER = 'Apple Podcasts'
QUERY_ERROR = 'Enter a podcast or episode name (2–200 characters), not a URL.'
KINDS = ('all', 'show', 'episode')
SOURCE_HOSTS = {'podcasts.apple.com', 'itunes.apple.com'}
EVERAND = 'Everand'
MAX_DOM_BYTES = 8 * 1024 * 1024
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


def everand_search_url(query, page=1):
    if type(page) is not int or not 1 <= page <= MAX_CATALOGUE_PAGE:
        raise ValueError('Choose a search page from 1 to 1000.')
    return 'https://www.everand.com/search?' + urlencode({
        'query': _query(query), 'ct_lang': 0, 'filters': '{"language":["0"]}',
        'content_type': 'podcasts', 'page': page})


def render_everand_search(url, visible=False):
    from catalogue_browser import render_public_catalogue
    return render_public_catalogue(url, visible=visible)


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
        # Public search engine already ranked this page; do not discard episode
        # results merely because their parent show is not visible in the card.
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


def search_podcasts(query, kind='all', transport=fetch, *, catalogue_renderer=_DEFAULT_RENDERER,
                    page=1, source='auto', visible=False):
    """One public Everand page or one page of independent directory candidates.

    Catalogue pages are deliberately neither crawled nor reconstructed. A
    site-reported total is not a count of freely downloadable audio files.
    """
    query = _query(query)
    if kind not in KINDS:
        raise ValueError('Choose all, show, or episode search.')
    if source not in SOURCES:
        raise ValueError('Choose auto, Everand, or public directory search.')
    if type(visible) is not bool:
        raise ValueError('Visible browser option must be true or false.')
    url = everand_search_url(query, page)
    kinds = ('show', 'episode') if kind == 'all' else (kind,)
    if catalogue_renderer is _DEFAULT_RENDERER:
        if transport is fetch or source == 'everand':
            catalogue_renderer = lambda u: render_everand_search(u, visible=visible)
        else:
            catalogue_renderer = None
    attempt = source != 'directory' and catalogue_renderer is not None
    # First-page supplemental directory candidates are always useful in Auto.
    # On later pages keep direct-search paging separate from directory paging.
    query_directory = source == 'directory' or (source == 'auto' and (page == 1 or not attempt))
    groups, warnings, catalogue = {}, [], []
    status, detail, diag = 'not-requested', '', {}
    all_cards = []

    def directory(label):
        return _ranked(apple_rows(query, transport, entity='podcast' if label == 'show' else 'podcastEpisode',
                                  limit=200), label, query)

    def directories(pool):
        jobs = {label: pool.submit(directory, label) for label in kinds}
        for label, future in jobs.items():
            try:
                groups[label] = future.result()
            except (Unavailable, TemporaryFailure, ValueError, TypeError):
                warnings.append(f'{label.capitalize()} directory search was unavailable.')

    with ThreadPoolExecutor(max_workers=len(kinds) + int(attempt)) as pool:
        future = pool.submit(catalogue_renderer, url) if attempt else None
        if query_directory:
            directories(pool)
        if future is not None:
            try:
                raw = future.result()
                # Accept bytes as the test/legacy renderer contract.
                diag = raw if isinstance(raw, dict) else {'html': raw, 'status': 'success'}
                raw_status = diag.get('status')
                if raw_status == 'success':
                    all_cards = parse_everand_cards(diag.get('html'), query, 'all')
                    catalogue = [r for r in all_cards if kind in ('all', r['kind'])]
                    status = 'public-listings-observed' if all_cards else 'unavailable'
                    detail = 'success' if all_cards else 'unrecognized-results'
                elif raw_status == 'empty':
                    status, detail = 'empty', 'empty'
                else:
                    status, detail = 'unavailable', str(raw_status or 'unknown')[:60]
            except (OSError, TemporaryFailure, Unavailable, ValueError, TypeError, RuntimeError):
                status, detail = 'unavailable', 'browser-error'
            if status == 'unavailable':
                warnings.append('Everand public catalogue was not available (' + detail + ').')
                if source == 'auto' and not query_directory:
                    directories(pool)
                if source == 'auto':
                    warnings.append('Public directory candidates may be shown; Everand membership is unverified.')
            elif status == 'public-listings-observed' and not catalogue:
                warnings.append('No results of the requested kind on this public page. Other pages may contain matches.')
    if source == 'everand' and not attempt:
        status, detail = 'unavailable', 'no-browser'
        warnings.append('Everand public search browser is unavailable.')
    if not groups and not attempt and source != 'everand':
        raise TemporaryFailure('No public podcast directory was available. Try again later.')
    if not groups and source == 'directory':
        raise TemporaryFailure('No public podcast directory was available. Try again later.')

    # Retain all observed catalogue items in their public-page order. Never
    # truncate a 40-result site page at the old 30-result directory cap.
    directory_records = []
    if groups:
        if kind == 'all' and len(groups) == 2:
            # Fair alternating sources, borrowing space if one kind runs out.
            shows, episodes = groups['show'], groups['episode']
            for i in range(max(len(shows), len(episodes))):
                if i < len(shows): directory_records.append(shows[i])
                if i < len(episodes): directory_records.append(episodes[i])
        else:
            directory_records = next(iter(groups.values()), [])
    start = (page-1)*MAX_RESULTS
    directory_page = directory_records[start:start+MAX_RESULTS]
    chosen = _merge_catalogue(catalogue, directory_page)
    if not catalogue:
        chosen.sort(key=lambda r: -_score(query, r))
    # Use visible total/next-link only, never fabricate total or free status.
    reported = diag.get('reportedTotal')
    total = reported if type(reported) is int and 0 <= reported <= 10**9 else None
    observed_next = diag.get('hasNextPage')
    if status == 'public-listings-observed':
        has_next = observed_next is True
        if observed_next is None:
            has_next = len(all_cards) >= 40  # ordinary page full; next is a possibility
        # A verified explicit next link has precedence over heuristic counts.
    elif status == 'empty':
        has_next = False
    else:
        has_next = len(directory_records) > start+MAX_RESULTS
    if source == 'directory':
        has_next = len(directory_records) > start+MAX_RESULTS
    has_next = bool(has_next and page < MAX_CATALOGUE_PAGE)
    result = {'query': query, 'kind': kind, 'source': source, 'page': page,
              'hasPrevious': page > 1, 'hasNext': has_next,
              'results': chosen, 'partial': bool(warnings), 'warnings': warnings,
              'provider': 'Everand / Apple Podcasts' if catalogue and directory_page else EVERAND if catalogue else PROVIDER,
              'everandVerified': False, 'everandSearchUrl': url, 'everandSearchStatus': status,
              'catalogueStatus': detail or status, 'catalogueDetail': _text(diag.get('detail'), 250),
              'cataloguePublicCards': len(all_cards), 'directoryResultCount': len(directory_records),
              'cataloguePaginationText': _text(diag.get('paginationText'), 250)}
    if total is not None:
        result['catalogueTotal'] = total
    return result

def _resolve_catalogue(record, transport):
    handoff=record.get('provider')=='Everand browser handoff'
    expected_status='user-browser-observed' if handoff else 'public-listing-observed'
    title = _text(record.get('title'), 500)
    url = record.get('sourceUrl')
    kind = record.get('kind')
    if (not normal(title) or MUSIC_TITLE.search(title) or not isinstance(url, str)
            or route(url) is None or route(url)[0] != kind
            or public_catalogue_url(url) != url or urlsplit(url).path.startswith('/listen/')
            or (not handoff and not record.get('everandListed'))
            or (handoff and record.get('everandVerified') is not False)
            or record.get('catalogueStatus') != expected_status):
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
    if not verified or handoff:
        result = {**result, 'identityConfirmationRequired': True,
                  'mappingNote': (result.get('mappingNote', '') +
                                  (' User-transferred public browser card; independent RSS check and explicit identity confirmation are required. ' if handoff else ' Public search listing was observed; exact Everand RSS identity is not independently verified. ') +
                                  'Explicitly confirm the candidate identity before downloading.').strip()}
    return {**result, 'searchProvider': record.get('provider'), 'everandListed': not handoff,
            'everandVerified': verified and not handoff, 'catalogueStatus': expected_status, 'source': url}

def resolve_search_result(record, transport=fetch):
    """Verify a server-cached candidate's actual publisher RSS before preview.

    Do not accept client-supplied directory metadata. The manager's opaque
    search ticket is the trust boundary. This function additionally validates
    the shape/URLs and independently verifies the selected feed identity.
    """
    if not isinstance(record, dict) or record.get('kind') not in ('show', 'episode'):
        raise ValueError('Invalid podcast search result.')
    if record.get('provider') in (EVERAND,'Everand browser handoff'):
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
