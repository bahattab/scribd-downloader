"""Replay actual public browser metadata through real loopback HTTP pairing.

The fixture is a real rendered Everand page observed anonymously. This suite
does not run an installed extension or fetch media; only the RSS resolver's
input is mocked for a deterministic queue-confirmation test. Browser origin,
CSRF, expiry, parsing, result storage and queue logic use production code.
"""
import copy
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from app import make_server
from browser_handoff import BrowserHandoffs, PROVIDER, STATUS, parse_browser_cards
from manager import TransferManager

EVIDENCE = json.loads((Path(__file__).parent / 'evidence' /
                       'everand-browser-handoff-observation.json').read_text(encoding='utf-8'))
EXTENSION_ORIGIN = 'chrome-extension://' + 'a' * 32
SHOW_URL = EVIDENCE['cards'][0]['url']


def payload(token, **updates):
    data = {k: copy.deepcopy(EVIDENCE[k]) for k in
            ('pageUrl', 'cards', 'paginationText', 'hasNextPage')}
    return {'token': token, **data, **updates}


class BrowserHandoffParserTests(unittest.TestCase):
    def test_real_page_filtering_and_count(self):
        p = payload('a' * 43)
        result = parse_browser_cards(p, 'Science Vs', 'show', 1)
        self.assertEqual(result['catalogueTotal'], 18387)
        self.assertEqual(result['cataloguePublicCards'], 40)
        self.assertEqual(len(result['results']), 1)
        self.assertEqual(result['results'][0]['sourceUrl'], SHOW_URL)
        episodes = parse_browser_cards(p, 'Science Vs', 'episode', 1)
        self.assertEqual(len(episodes['results']), 39)
        self.assertTrue(all(x['kind'] == 'episode' for x in episodes['results']))

    def test_expiry_eviction_cancel_and_replay(self):
        pairings = BrowserHandoffs(lambda x: x)
        first = pairings.start('Science Vs', 'all', 1, 54321, '.')
        self.assertEqual(pairings.status(first['token']), {'status': 'pending'})
        for _ in range(5):
            latest = pairings.start('Science Vs', 'all', 1, 54321, '.')
        self.assertEqual(pairings.status(first['token']), {'status': 'expired'})
        self.assertEqual(len(pairings.pending), 5)
        self.assertEqual(pairings.cancel(latest['token']), {'ok': True})
        self.assertEqual(pairings.status(latest['token']), {'status': 'expired'})
        with self.assertRaises(ValueError):
            pairings.submit(payload(latest['token']))
        with patch('browser_handoff.PAIR_TTL', 0):
            expired = pairings.start('Science Vs', 'all', 1, 54321, '.')
        self.assertEqual(pairings.status(expired['token']), {'status': 'expired'})
        with self.assertRaises(ValueError):
            pairings.submit(payload(expired['token']))

    def test_only_validated_visible_card_projection(self):
        data = payload('a' * 43)
        first = EVIDENCE['cards'][0]
        bad_cards = [
            [{**first, 'url': 'https://publisher.example/episode.mp3'}],
            [{**first, 'url': 'https://www.everand.com/listen/podcast/123'}],
            [{**first, 'url': SHOW_URL + '?token=forged'}],
            [{**first, 'url': SHOW_URL + '#secret'}],
            [{**first, 'feed': 'https://publisher.example/feed.xml'}],
            [first, {**first, 'title': 'Conflicting Other Show'}],
            [{**first, 'title': 'x' * 501}],
            [first] * 101,
            [],
        ]
        for cards in bad_cards:
            with self.subTest(cards=str(cards)[:100]), self.assertRaises(ValueError):
                parse_browser_cards({**data, 'cards': cards}, 'Science Vs', 'all', 1)
        for changes in ({'paginationText': '0 results'}, {'hasNextPage': False},
                        {'hasNextPage': 'true'}, {'privateData': 'prohibited'}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                parse_browser_cards({**data, **changes}, 'Science Vs', 'all', 1)
        empty = parse_browser_cards({**data, 'cards': [],
                                     'paginationText': '0 results', 'hasNextPage': False},
                                    'Science Vs', 'all', 1)
        self.assertEqual(empty['catalogueTotal'], 0)
        self.assertEqual(empty['results'], [])
        self.assertFalse(empty['hasNext'])


class RealHTTPBrowserHandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.manager = TransferManager(self.root / 'state', default_folder=self.root)
        self.server = make_server(self.manager)
        self.host = '127.0.0.1:' + str(self.server.server_port)
        self.origin = 'http://' + self.host
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.media = patch('manager.acquire_episode',
                           side_effect=AssertionError('No media in HTTP replay test')).start()
        status, _, result = self.request('GET', '/api/session')
        self.assertEqual(status, 200)
        self.token = result['token']

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.worker.join(timeout=3)
        self.manager.close()
        self.media.assert_not_called()
        patch.stopall()
        self.tmp.cleanup()

    def request(self, method, path, data=None, headers=None):
        headers = dict(headers or {})
        body = None
        if data is not None:
            body = json.dumps(data, ensure_ascii=False).encode()
            headers.setdefault('Content-Type', 'application/json')
        con = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            con.request(method, path, body=body, headers=headers)
            response = con.getresponse()
            raw = response.read()
            return response.status, {k.lower(): v for k, v in response.getheaders()}, (json.loads(raw) if raw else None)
        finally:
            con.close()

    def local(self, path, data, **more_headers):
        return self.request('POST', path, data, {
            'Origin': self.origin, 'X-FSD-Token': self.token, **more_headers,
        })

    def start(self):
        status, _, pairing = self.local('/api/browser-handoff-start',
                                          {'query': EVIDENCE['query'], 'kind': 'all', 'page': 1})
        self.assertEqual(status, 200)
        self.assertRegex(pairing['token'], r'^[A-Za-z0-9_-]{43}$')
        self.assertEqual(pairing['code'], f"FSD1:{self.server.server_port}:{pairing['token']}")
        return pairing

    def submit(self, pairing, data=None, **more_headers):
        return self.request('POST', '/api/browser-handoff',
                            payload(pairing['token']) if data is None else data,
                            {'Origin': EXTENSION_ORIGIN, **more_headers})

    def finish(self, pairing):
        status, headers, response = self.submit(pairing)
        self.assertEqual(status, 200, response)
        self.assertEqual(headers['access-control-allow-origin'], EXTENSION_ORIGIN)
        self.assertEqual(headers['vary'], 'Origin')
        self.assertEqual(response, {'ok': True, 'count': 40})
        status, _, state = self.local('/api/browser-handoff-status', {'token': pairing['token']})
        self.assertEqual(status, 200)
        self.assertEqual(state['status'], 'ready')
        return state['result']

    def test_actual_observed_40_cards_http_replay_and_replay_rejected(self):
        pairing = self.start()
        self.assertEqual(self.local('/api/browser-handoff-status', {'token': pairing['token']})[2],
                         {'status': 'pending'})
        result = self.finish(pairing)
        self.assertEqual(result['query'], 'Science Vs')
        self.assertEqual(result['provider'], PROVIDER)
        self.assertEqual(result['catalogueStatus'], STATUS)
        self.assertEqual(result['source'], 'browser')
        self.assertEqual(result['cataloguePublicCards'], 40)
        self.assertEqual(result['catalogueTotal'], EVIDENCE['total'])
        self.assertEqual(result['cataloguePaginationText'], EVIDENCE['paginationText'])
        self.assertTrue(result['hasNext'])
        self.assertFalse(result['hasPrevious'])
        self.assertFalse(result['everandVerified'])
        self.assertEqual([x['sourceUrl'] for x in result['results']],
                         [x['url'] for x in EVIDENCE['cards']])
        self.assertEqual([x['title'] for x in result['results']],
                         [x['title'] for x in EVIDENCE['cards']])
        self.assertEqual([x['index'] for x in result['results']], list(range(40)))
        self.assertTrue(all(x['provider'] == PROVIDER and x['catalogueStatus'] == STATUS
                            and x['everandVerified'] is False and x['everandListed'] is False
                            and 'feed' not in x and 'mediaUrl' not in x
                            for x in result['results']))
        self.assertEqual(self.submit(pairing)[0], 400)
        self.assertFalse(self.manager.snapshot()['jobs'])

    def test_wrong_origin_host_and_preflight_are_rejected(self):
        pairing = self.start()
        for origin in (None, self.origin, 'null', 'https://www.everand.com',
                       'chrome-extension://' + 'q'*32,
                       EXTENSION_ORIGIN + '/', EXTENSION_ORIGIN + ':80',
                       EXTENSION_ORIGIN + '.evil.example'):
            with self.subTest(origin=origin):
                headers = {} if origin is None else {'Origin': origin}
                status, response_headers, _ = self.request('POST', '/api/browser-handoff',
                                                           payload(pairing['token']), headers)
                self.assertEqual(status, 403)
                self.assertNotIn('access-control-allow-origin', response_headers)
        self.assertEqual(self.submit(pairing, Host='localhost:'+str(self.server.server_port))[0], 403)
        valid = {'Origin': EXTENSION_ORIGIN, 'Access-Control-Request-Method': 'POST',
                 'Access-Control-Request-Headers': 'Content-Type',
                 'Access-Control-Request-Private-Network': 'true'}
        status, headers, response = self.request('OPTIONS', '/api/browser-handoff', headers=valid)
        self.assertEqual(status, 204)
        self.assertIsNone(response)
        self.assertEqual(headers['access-control-allow-origin'], EXTENSION_ORIGIN)
        self.assertEqual(headers['access-control-allow-methods'], 'POST')
        self.assertEqual(headers['access-control-allow-headers'], 'Content-Type')
        self.assertEqual(headers['access-control-allow-private-network'], 'true')
        self.assertNotIn('access-control-allow-credentials', headers)
        for path, updates in [
            ('/api/browser-handoff', {'Access-Control-Request-Method': 'GET'}),
            ('/api/browser-handoff', {'Access-Control-Request-Headers': 'Content-Type, X-FSD-Token'}),
            ('/api/browser-handoff', {'Origin': 'https://evil.example'}),
            ('/api/session', {}),
        ]:
            with self.subTest(path=path, updates=updates):
                status, response_headers, _ = self.request('OPTIONS', path, headers={**valid, **updates})
                self.assertEqual(status, 403)
                self.assertNotIn('access-control-allow-origin', response_headers)
        self.finish(pairing)  # rejected attempts have not consumed the code

    def test_wrong_page_filter_query_and_token_cannot_import(self):
        pairing = self.start()
        url = EVIDENCE['pageUrl']
        wrong_urls = [
            url.replace('page=1','page=2'),
            url.replace('Science+Vs','Different+Show'),
            url.replace('content_type=podcasts','content_type=books'),
            url.split('&ct_lang=')[0],
            url.replace('www.everand.com','untrusted.example'),
        ]
        for wrong in wrong_urls:
            with self.subTest(wrong=wrong):
                status, _, result = self.submit(pairing, payload(pairing['token'], pageUrl=wrong))
                self.assertEqual(status, 400, result)
        invalid = payload('a'*43)
        self.assertEqual(self.submit(pairing, invalid)[0], 400)
        self.assertEqual(self.local('/api/browser-handoff-status', {'token': pairing['token']})[2],
                         {'status': 'pending'})
        self.finish(pairing)

    def test_expired_and_cancelled_codes_rejected_over_http(self):
        pairing = self.start()
        self.assertEqual(self.local('/api/browser-handoff-cancel', {'token': pairing['token']})[0], 200)
        self.assertEqual(self.submit(pairing)[0], 400)
        self.assertEqual(self.local('/api/browser-handoff-status', {'token': pairing['token']})[2],
                         {'status': 'expired'})
        with patch('browser_handoff.PAIR_TTL', 0):
            expired = self.start()
        self.assertEqual(self.submit(expired)[0], 400)
        self.assertEqual(self.local('/api/browser-handoff-status', {'token': expired['token']})[2],
                         {'status': 'expired'})

    def test_normal_api_cross_site_rejected_even_with_valid_token(self):
        pairing = self.start()
        for path in ('/api/session', '/api/state', '/api/health'):
            self.assertEqual(self.request('GET', path, headers={'Sec-Fetch-Site': 'cross-site'})[0], 403)
        for path, data in (
            ('/api/browser-handoff-start', {'query': 'Science Vs'}),
            ('/api/browser-handoff-status', {'token': pairing['token']}),
            ('/api/browser-handoff-cancel', {'token': pairing['token']}),
            ('/api/podcast-add', {'authorized': True, 'all': True}),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.local(path, data, **{'Sec-Fetch-Site': 'cross-site'})[0], 403)
                self.assertEqual(self.local(path, data, Origin=EXTENSION_ORIGIN)[0], 403)
        self.assertEqual(self.request('POST', '/api/browser-handoff-start',
                                      {'query': 'Science Vs'}, {'Origin': self.origin})[0], 403)
        self.assertEqual(self.local('/api/browser-handoff-status', {'token': pairing['token']})[2],
                         {'status': 'pending'})
        self.assertEqual(self.request('GET', '/api/session',
                                      headers={'Host': 'untrusted.example'})[0], 403)

    def test_real_resolver_identity_gate_with_mock_publisher_rss(self):
        result = self.finish(self.start())
        preview = {'title': 'Science Vs', 'publisher': 'Mock publisher', 'feed': 'https://publisher.example/feed.xml',
                   'source': SHOW_URL, 'mappingNote': 'Synthetic test RSS only, no media requested.',
                   'excludedMusic': 0, 'discoveryMethod': 'everand-public-metadata-exact',
                   'episodes': [
                       {'title': 'Mock spoken episode A', 'guid': 'qa-a', 'date': 'Tue, 01 Dec 2026 08:00:00 GMT',
                        'url': 'https://publisher.example/a.mp3', 'length': 123, 'bulkEligible': True},
                       {'title': 'Mock spoken episode B', 'guid': 'qa-b', 'date': 'Wed, 02 Dec 2026 08:00:00 GMT',
                        'url': 'https://publisher.example/b.mp3', 'length': 456, 'bulkEligible': True},
                   ]}
        selection = {'ticket': result['ticket'], 'index': 0,
                     'sourceUrl': 'https://evil.example/override'}
        # The production resolver is exercised. Only the external public feed
        # lookup is mocked, and even apparent metadata verification must not
        # waive the explicit confirmation gate on user-browser records.
        with patch('podcast_search.list_feed', return_value={**preview, 'title': 'Wrong show'}):
            self.assertEqual(self.local('/api/podcast-search-preview', selection)[0], 400)
        with patch('podcast_search.list_feed', return_value=preview) as lookup:
            status, _, data = self.local('/api/podcast-search-preview', selection)
            self.assertEqual(status, 200, data)
            lookup.assert_called_once()
            self.assertEqual(lookup.call_args.args, (SHOW_URL,))
        self.assertTrue(data['identityConfirmationRequired'])
        self.assertFalse(data['everandVerified'])
        self.assertFalse(data['everandListed'])
        self.assertEqual(data['catalogueStatus'], STATUS)
        self.assertEqual(data['searchProvider'], PROVIDER)
        self.assertEqual(data['total'], 2)
        self.assertNotIn('url', data['episodes'][0])
        self.assertEqual(data['feed'], preview['feed'])
        add = {'ticket': data['ticket'], 'all': True, 'folder': str(self.root), 'authorized': True, 'paused': True}
        self.assertEqual(self.local('/api/podcast-add', add)[0], 400)
        self.assertFalse(self.manager.snapshot()['jobs'])
        self.assertEqual(self.local('/api/podcast-add', {**add, 'authorized': False, 'identityConfirmed': True})[0], 400)
        status, _, added = self.local('/api/podcast-add', {**add, 'identityConfirmed': True})
        self.assertEqual(status, 200, added)
        self.assertEqual(len(added['ids']), 2)
        jobs = self.manager.snapshot()['jobs']
        self.assertEqual(len(jobs), 2)
        self.assertTrue(all(j['status'] == 'Paused' and j['podcast']['identityConfirmed'] is True
                            and j['podcast']['everandVerified'] is False
                            and j['podcast']['catalogueStatus'] == STATUS
                            and j['podcast']['feed'] == preview['feed'] for j in jobs))


if __name__ == '__main__':
    unittest.main()
