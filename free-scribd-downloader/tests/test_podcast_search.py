"""Name-search trust boundaries and resolver tests, using no remote media."""
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from html import escape

from documents import Unavailable, TemporaryFailure
from podcast_search import (MAX_RESULTS, search_podcasts, resolve_search_result,
                            everand_search_url, parse_everand_cards, render_everand_search)

SHOW = 'The Example County'
AUTHOR = 'Trusted Newsroom'
FEED = 'https://publisher.example/feed.rss'
EPISODE = 'The County Interview'
DAY = '2026-12-23'
PAGE = 'https://podcasts.apple.com/us/podcast/example-county/id1234567'
EP_PAGE = 'https://podcasts.apple.com/us/podcast/the-county-interview/id1234567?i=87654321'


def show_row(**updates):
    return {'wrapperType': 'track', 'kind': 'podcast', 'collectionName': SHOW,
            'artistName': AUTHOR, 'feedUrl': FEED, 'genres': ['News', 'Podcasts'],
            'trackViewUrl': PAGE, **updates}


def episode_row(**updates):
    return {'wrapperType': 'podcastEpisode', 'kind': 'podcast-episode',
            'trackName': EPISODE, 'collectionName': SHOW, 'releaseDate': DAY + 'T12:00:00Z',
            'feedUrl': FEED, 'genres': [{'name': 'News', 'id': '1489'}],
            'trackViewUrl': EP_PAGE, 'collectionViewUrl': PAGE,
            # Directory player/enclosure fields must never be requested.
            'previewUrl': 'https://restricted.example/preview.mp3',
            'episodeUrl': 'https://restricted.example/private.mp3', **updates}


def rss(title=SHOW, author=AUTHOR, items=None, channel_extra=''):
    if items is None:
        items = [(EPISODE, 'Wed, 23 Dec 2026 12:00:00 GMT'),
                 ('Another Interview', 'Tue, 22 Dec 2026 12:00:00 GMT')]
    details = []
    for i, (name, date, *extra) in enumerate(items):
        details.append(f'<item><title>{escape(name)}</title><guid>guid-{i}</guid>'
                       f'<pubDate>{escape(date)}</pubDate>'
                       f'<enclosure url="https://publisher.example/{i}.mp3" type="audio/mpeg" length="6"/>'
                       + ''.join(extra) + '</item>')
    return (f'<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
            f'<title>{escape(title)}</title><itunes:author>{escape(author)}</itunes:author>{channel_extra}'
            + ''.join(details) + '</channel></rss>').encode()


class Transport:
    def __init__(self, shows=None, episodes=None, feeds=None, fail=()):
        self.shows = [show_row()] if shows is None else shows
        self.episodes = [episode_row()] if episodes is None else episodes
        self.feeds = {FEED: rss()} if feeds is None else feeds
        self.fail = set(fail)
        self.calls = []
    def __call__(self, url, *args, **kwargs):
        assert kwargs['url_validator'](url) == url
        self.calls.append(url)
        p = urlsplit(url)
        if p.hostname == 'itunes.apple.com':
            assert p.path == '/search'
            q = parse_qs(p.query)
            entity = q['entity'][0]
            assert q['media'] == ['podcast']
            if entity in self.fail:
                raise TemporaryFailure('Directory temporarily unavailable')
            rows = self.episodes if entity == 'podcastEpisode' else self.shows
            if isinstance(rows, bytes):
                return rows, 'application/json', None, url
            return json.dumps({'results': rows}).encode(), 'application/json', None, url
        if url in self.feeds:
            return self.feeds[url], 'application/rss+xml', None, url
        raise AssertionError('Unexpected network request (feed or media): ' + url)


class PodcastNameSearchTests(unittest.TestCase):
    def test_all_search_display_metadata_is_not_everand_verification(self):
        t = Transport()
        r = search_podcasts('  Example County  ', 'all', t)
        self.assertEqual(r['query'], 'Example County')
        self.assertEqual(r['kind'], 'all')
        self.assertFalse(r['partial'])
        self.assertEqual([x['kind'] for x in r['results']], ['show', 'episode'])
        self.assertEqual(len(t.calls), 2)
        self.assertTrue(all(urlsplit(c).hostname == 'itunes.apple.com' for c in t.calls))
        show, ep = r['results']
        self.assertEqual((show['title'], show['publisher'], show['sourceUrl']), (SHOW, AUTHOR, PAGE))
        self.assertEqual((ep['title'], ep['show'], ep['date'], ep['publisher'], ep['sourceUrl']),
                         (EPISODE, SHOW, DAY, '', EP_PAGE))
        self.assertTrue(all(x['everandVerified'] is False and x['catalogueStatus'] == 'unverified'
                            and x['provider'] == 'Apple Podcasts' for x in r['results']))
        self.assertNotIn('previewUrl', ep)
        self.assertNotIn('episodeUrl', ep)

    def test_valid_partial_name_and_filter(self):
        t = Transport()
        a = search_podcasts('Exampl Count', 'show', t)
        self.assertEqual(len(a['results']), 1)
        self.assertEqual(a['results'][0]['kind'], 'show')
        b = search_podcasts('County Inter', 'episode', t)
        self.assertEqual(len(b['results']), 1)
        self.assertEqual(b['results'][0]['kind'], 'episode')
        self.assertEqual(len(t.calls), 2)
        self.assertEqual(search_podcasts('No Such Candidate Name', 'all', t)['results'], [])

    def test_invalid_search_has_no_network(self):
        t = Transport()
        for query in (None, {}, 123, '', 'x', ' ' * 5, 'https://www.everand.com/podcast/1',
                      'example.com', 'file:///a', 'javascript:alert(1)', '<script>alert(1)</script>',
                      'test\x00podcast', 'test\u202efoo', 'x' * 201, '---'):
            with self.subTest(query=query):
                with self.assertRaises(ValueError):
                    search_podcasts(query, transport=t)
        with self.assertRaises(ValueError):
            search_podcasts('valid name', 'bad', t)
        self.assertFalse(t.calls)

    def test_dedup_and_conflicting_identity(self):
        duplicate = show_row()
        rows = [show_row(), duplicate, show_row(artistName='Wrong Other Publisher')]
        self.assertEqual(search_podcasts('Example County', 'show', Transport(shows=rows))['results'], [])
        eps = [episode_row(), episode_row(), episode_row(trackName='Different County Interview')]
        result = search_podcasts('County', 'episode', Transport(episodes=eps))['results']
        self.assertEqual(len(result), 2)
        self.assertEqual(len({x['title'] for x in result}), 2)

    def test_result_bound_and_mixed_kind_quota(self):
        shows = [show_row(collectionName=f'County Report {i}', feedUrl=f'https://publisher.example/feed{i}.rss')
                 for i in range(48)]
        episodes = [episode_row(trackName=f'County Interview {i}', feedUrl=f'https://publisher.example/feed{i}.rss')
                    for i in range(48)]
        result = search_podcasts('County', 'all', Transport(shows=shows, episodes=episodes))['results']
        self.assertEqual(len(result), MAX_RESULTS)
        self.assertEqual(sum(x['kind'] == 'show' for x in result), MAX_RESULTS // 2)
        self.assertEqual(sum(x['kind'] == 'episode' for x in result), MAX_RESULTS // 2)

    def test_partial_directory_failure_distinguished_from_empty(self):
        r = search_podcasts('Example County', 'all', Transport(fail={'podcastEpisode'}))
        self.assertTrue(r['partial'])
        self.assertEqual(len(r['results']), 1)
        self.assertIn('Episode directory search was unavailable.', r['warnings'])
        with self.assertRaises(TemporaryFailure):
            search_podcasts('Example County', 'all', Transport(fail={'podcast', 'podcastEpisode'}))
        with self.assertRaises(TemporaryFailure):
            search_podcasts('Example County', 'episode', Transport(episodes=b'invalid json'))

    def test_drop_unsafe_and_music_candidates(self):
        t = Transport(shows=[
            show_row(feedUrl='http://publisher.example/feed.rss'),
            show_row(feedUrl='https://127.0.0.1/rss'),
            show_row(feedUrl='https://www.everand.com/listen/podcast/123'),
            show_row(genres=['Music']),
            show_row(artistName=''),
            show_row(collectionName='The Example County Music Concert'),
            show_row(trackViewUrl='https://notapple.example/phishing')],
            episodes=[episode_row(genres=[{'name': 'Music', 'id': '123'}]),
                      episode_row(releaseDate=''), episode_row(wrapperType='song'),
                      episode_row(feedUrl='https://www.scribd.com/doc/1/example')])
        r = search_podcasts('Example County', 'all', t)['results']
        self.assertEqual(len(r), 1)
        self.assertTrue(r[0]['sourceUrl'].startswith('https://itunes.apple.com/search?'))

    def test_show_preview_checks_rss_and_requires_identity_confirmation(self):
        t = Transport()
        candidate = search_podcasts('Example County', 'show', t)['results'][0]
        r = resolve_search_result(candidate, t)
        self.assertEqual((r['title'], r['publisher'], r['feed'], len(r['episodes'])),
                         (SHOW, AUTHOR, FEED, 2))
        self.assertEqual(r['source'], PAGE)
        self.assertEqual(r['discoveryMethod'], 'public-directory-name-search')
        self.assertTrue(r['identityConfirmationRequired'])
        self.assertFalse(r['everandVerified'])
        self.assertIn('Everand catalogue membership is not independently verified', r['mappingNote'])
        self.assertEqual(t.calls[-1], FEED)
        for wrong in (rss(title='Wrong Show'), rss(author='Wrong Publisher')):
            with self.assertRaises(Unavailable):
                resolve_search_result(candidate, Transport(feeds={FEED: wrong}))

    def test_episode_preview_corroborates_directory_show_and_unique_title_date(self):
        t = Transport()
        r = resolve_search_result(search_podcasts('County Interview', 'episode', t)['results'][0], t)
        self.assertEqual(r['publisher'], AUTHOR)
        self.assertEqual([e['title'] for e in r['episodes']], [EPISODE])
        self.assertTrue(r['identityConfirmationRequired'])
        self.assertTrue(r['directoryEpisodeDateVerified'])
        self.assertFalse(r['episodeDateVerified'])
        self.assertEqual(r['source'], EP_PAGE)
        self.assertEqual(len(t.calls), 3)
        self.assertEqual(parse_qs(urlsplit(t.calls[1]).query)['term'], [SHOW])
        self.assertEqual(t.calls[2], FEED)

    def test_episode_preview_fails_wrong_date_or_duplicate_match(self):
        candidate = search_podcasts('County Interview', 'episode', Transport())['results'][0]
        cases = [[(EPISODE, 'Tue, 22 Dec 2026 12:00:00 GMT')],
                 [(EPISODE, 'Wed, 23 Dec 2026 12:00:00 GMT')] * 2,
                 [('A Different Episode', 'Wed, 23 Dec 2026 12:00:00 GMT')]]
        for items in cases:
            with self.assertRaisesRegex(Unavailable, 'exactly one'):
                resolve_search_result(candidate, Transport(feeds={FEED: rss(items=items)}))
        with self.assertRaisesRegex(Unavailable, 'directory publisher'):
            resolve_search_result(candidate, Transport(shows=[show_row(feedUrl='https://another.example/feed.rss')]))
        with self.assertRaisesRegex(Unavailable, 'directory publisher'):
            resolve_search_result({**candidate, 'publisher': 'Different Publisher'}, Transport())
        with self.assertRaisesRegex(Unavailable, 'not an eligible'):
            resolve_search_result(candidate, Transport(feeds={FEED: rss(items=[
                (EPISODE, 'Wed, 23 Dec 2026 12:00:00 GMT', '<itunes:category text="Music"/>')])}))

    def test_resolver_rejects_untrusted_shape_or_source_before_network(self):
        t = Transport()
        candidate = search_podcasts('County Interview', 'episode', t)['results'][0]
        t.calls.clear()
        for changes in ({'sourceUrl': 'https://bad.example/page'},
                        {'feed': 'https://www.everand.com/listen/podcast/1'},
                        {'date': ''}, {'provider': 'Everand'},
                        {'everandVerified': True}, {'kind': 'music'}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    resolve_search_result({**candidate, **changes}, t)
        self.assertFalse(t.calls)

    def test_public_card_parser_ignores_scripts_hidden_and_ambiguous_routes(self):
        show_url = 'https://www.everand.com/podcast-show/12345/The-Example-County'
        episode_url = 'https://www.everand.com/podcast/67890/The-County-Interview'
        def card(url, title, extra='', attr=''):
            return (f'<article data-e2e="cell" {attr}><a class="FluidCell-module_linkOverlay__v8dDs" href="{url}">'
                    f'<span class="visually_hidden">{title}</span></a>'
                    f'<p class="Metadata-module_title__zZtUI" data-e2e="title">{title}</p>{extra}</article>')
        raw = ('<html><body>' + card(show_url, SHOW) + card(episode_url, EPISODE)
               + card('https://www.everand.com/podcast/9/Fake', 'County Fake', attr='hidden')
               + card('https://wrong.example/podcast/9/Fake', 'County Fake')
               + card('https://www.everand.com/listen/podcast/10/Fake', 'County Fake')
               + card('https://www.everand.com/podcast/11/Conflicting', 'County Conflict',
                      extra='<a href="https://www.everand.com/podcast/12/Other">Other</a>')
               + '<script>' + card('https://www.everand.com/podcast/13/Embedded', 'County Embedded')
               + '</script></body></html>').encode()
        r = parse_everand_cards(raw, 'County', 'all')
        self.assertEqual([(x['kind'], x['sourceUrl'], x['title']) for x in r],
                         [('show', show_url, SHOW), ('episode', episode_url, EPISODE)])
        self.assertTrue(all(x['everandListed'] and x['catalogueStatus'] == 'public-listing-observed' for x in r))
        self.assertEqual(r[1]['show'], '')
        self.assertEqual(r[1]['date'], '')

    def test_rendered_catalogue_merge_show_hint_and_honest_episode_provenance(self):
        show_url = 'https://www.everand.com/podcast-show/12345/The-Example-County'
        episode_url = 'https://www.everand.com/podcast/67890/The-County-Interview'
        raw = (f'<article data-e2e="cell"><a href="{show_url}"></a><p data-e2e="title">{SHOW}</p></article>'
               f'<article data-e2e="cell"><a href="{episode_url}"></a><p data-e2e="title">{EPISODE}</p></article>').encode()
        observed = []
        def render(url):
            observed.append(url)
            return raw
        response = search_podcasts('County', 'all', Transport(), catalogue_renderer=render)
        self.assertEqual(observed, [everand_search_url('County')])
        self.assertEqual(response['everandSearchStatus'], 'public-listings-observed')
        self.assertEqual(response['everandSearchUrl'], observed[0])
        r = response['results']
        show = next(x for x in r if x['kind'] == 'show')
        self.assertEqual(sum(x['kind'] == 'show' for x in r), 1)
        self.assertEqual((show['sourceUrl'], show['publisher'], show['directoryMatchStatus']),
                         (show_url, AUTHOR, 'title-only-hint'))
        self.assertEqual(sum(x['kind'] == 'episode' for x in r), 2)
        actual = next(x for x in r if x['kind'] == 'episode' and x['everandVerified'])
        self.assertEqual(actual['sourceUrl'], episode_url)
        self.assertEqual((actual['show'], actual['date']), ('', ''))
        self.assertNotIn('directoryMatchStatus', actual)
        fallback = search_podcasts('County', 'show', Transport(), catalogue_renderer=lambda url: b'<html></html>')
        self.assertEqual(fallback['everandSearchStatus'], 'unavailable')
        self.assertTrue(fallback['partial'])
        self.assertFalse(fallback['results'][0]['everandVerified'])

    def test_direct_paging_keeps_every_public_card_and_no_directory(self):
        t = Transport()
        cards = ''.join(f'<article data-e2e="cell"><a href="https://www.everand.com/podcast/{i}/Episode"></a><p data-e2e="title">Unrelated literal title {i}</p></article>' for i in range(1,41)).encode()
        visited=[]
        def renderer(url):
            visited.append(url)
            return {'html':cards,'status':'success','reportedTotal':17909,'hasNextPage':True,
                    'paginationText':'41 - 80 of 17,909 results'}
        result=search_podcasts('Science Vs','episode',t,source='everand',page=2,catalogue_renderer=renderer)
        self.assertEqual(len(result['results']),40)
        self.assertEqual(result['catalogueTotal'],17909)
        self.assertTrue(result['hasNext'] and result['hasPrevious'])
        self.assertEqual(result['page'],2)
        self.assertFalse(t.calls)
        self.assertEqual(visited,[everand_search_url('Science Vs',2)])
        empty_filter=search_podcasts('Science Vs','show',t,source='everand',page=2,catalogue_renderer=renderer)
        self.assertFalse(empty_filter['results'])
        self.assertTrue(empty_filter['hasNext'])
        self.assertEqual(empty_filter['everandSearchStatus'],'public-listings-observed')

    def test_empty_and_unavailable_are_distinct(self):
        t=Transport()
        empty=search_podcasts('County','show',t,source='everand',catalogue_renderer=lambda _: {'status':'empty','html':None,'reportedTotal':0})
        self.assertEqual(empty['everandSearchStatus'],'empty')
        self.assertFalse(empty['partial'] or empty['hasNext'])
        failed=search_podcasts('County','show',t,source='everand',catalogue_renderer=lambda _: {'status':'challenge','detail':'Access not available'})
        self.assertEqual(failed['everandSearchStatus'],'unavailable')
        self.assertEqual(failed['catalogueStatus'],'challenge')
        self.assertTrue(failed['partial'])
        self.assertFalse(t.calls)
        fallback=search_podcasts('County','show',t,catalogue_renderer=lambda _: {'status':'challenge'})
        self.assertEqual(fallback['results'][0]['provider'],'Apple Podcasts')
        self.assertFalse(fallback['results'][0]['everandVerified'])

    def test_directory_paging_and_bounds(self):
        rows=[show_row(collectionName=f'County Report {i}',feedUrl=f'https://publisher.example/feed{i}.rss') for i in range(80)]
        t=Transport(shows=rows)
        def no_browser(url):raise AssertionError('Directory mode must not launch browser')
        a=search_podcasts('County','show',t,source='directory',catalogue_renderer=no_browser)
        b=search_podcasts('County','show',t,source='directory',page=2,catalogue_renderer=no_browser)
        c=search_podcasts('County','show',t,source='directory',page=3,catalogue_renderer=no_browser)
        self.assertEqual([len(x['results']) for x in (a,b,c)],[30,30,20])
        self.assertEqual(len({x['title'] for page in (a,b,c) for x in page['results']}),80)
        self.assertTrue(a['hasNext'] and b['hasNext'])
        self.assertFalse(c['hasNext'])
        for kwargs in ({'page':0},{'page':1001},{'page':True},{'page':'2'},{'source':'invalid'},{'visible':'yes'}):
            with self.assertRaises(ValueError):search_podcasts('County',transport=t,**kwargs)

    def test_direct_listing_resolver_preserves_fail_closed_identity_gate(self):
        url = 'https://www.everand.com/podcast-show/12345/The-Example-County'
        payload = f'<article data-e2e="cell"><a href="{url}"></a><p data-e2e="title">{SHOW}</p></article>'.encode()
        record = parse_everand_cards(payload, 'Example County', 'show')[0]
        from podcasts import read_feed
        base = read_feed(FEED, Transport())
        with patch('podcast_search.list_feed', return_value={**base, 'source': url,
                   'discoveryMethod': 'directory-title-unconfirmed', 'mappingNote': 'Fallback.'}) as resolve:
            result = resolve_search_result(record, Transport())
            self.assertTrue(result['identityConfirmationRequired'])
            self.assertTrue(result['everandListed'])
            self.assertFalse(result['everandVerified'])
            self.assertEqual(resolve.call_args.args, (url,))
        with patch('podcast_search.list_feed', return_value={**base, 'source': url, 'title': 'Wrong Show'}):
            with self.assertRaisesRegex(Unavailable, 'selected Everand search title'):
                resolve_search_result(record, Transport())
        with patch('podcast_search.list_feed', return_value={**base, 'source': url,
                   'discoveryMethod': 'everand-public-metadata+apple-directory+rss'}):
            result = resolve_search_result(record, Transport())
            self.assertTrue(result['everandVerified'])
        self.assertEqual(render_everand_search('https://www.everand.com/listen/podcast/123')['status'], 'invalid-url')


if __name__ == '__main__':
    unittest.main()
