"""Deterministic full-feed queue coverage; never retrieves podcast media."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import make_server
from documents import Unavailable
from manager import TransferManager, MAX_PODCAST_EPISODES


def feed_fixture(count, *, music=False):
    episodes = [
        {'title': f'Spoken-word episode {i}', 'guid': f'id-{i}',
         'url': f'https://publisher.example/episode-{i}.mp3',
         'length': 0 if i == 0 else 1000,
         'date': 'Tue, 01 Dec 2026 08:00:00 GMT', 'bulkEligible': True}
        for i in range(count)
    ]
    if music:
        episodes.append({'title': 'Explicit Music recording', 'guid': 'music',
                         'url': 'https://publisher.example/music.mp3',
                         'length': 1000, 'date': '', 'bulkEligible': False})
    return {'title': 'Public spoken-word fixture', 'publisher': 'Fixture Publisher',
            'source': 'https://www.everand.com/podcast-show/1',
            'feed': 'https://publisher.example/rss.xml',
            'mappingNote': 'Test fixture', 'discoveryMethod': 'Public metadata fixture',
            'episodes': episodes}


class PodcastBulkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.manager = TransferManager(self.root / 'state', default_folder=self.root)
        self.media = patch('manager.acquire_episode', side_effect=AssertionError('Media acquisition is forbidden in this test'))
        self.acquire = self.media.start()

    def tearDown(self):
        try:
            self.manager.close()
            self.acquire.assert_not_called()
        finally:
            self.media.stop()
            self.temp.cleanup()

    def preview(self, fixture):
        with patch('manager.list_feed', return_value=fixture):
            return self.manager.preview_podcasts(fixture['source'])

    def all(self, ticket, *, authorized=True, indices=None):
        return self.manager.add_podcasts(ticket, indices, str(self.root), authorized,
                                         paused=True, all_episodes=True)

    def test_2891_episodes_music_exclusion_counts_dedup_and_persistence(self):
        preview = self.preview(feed_fixture(2891, music=True))
        self.assertEqual(preview['total'], 2891)
        self.assertEqual(preview['bulkTotal'], 2891)
        self.assertEqual(preview['knownBytes'], 2_890_000)
        self.assertEqual(preview['unknownSizes'], 1)
        self.assertEqual(preview['excludedMusic'], 1)
        self.assertEqual(preview['discoveryMethod'], 'Public metadata fixture')
        self.assertTrue(all(ep['bulkEligible'] and 'url' not in ep for ep in preview['episodes']))
        # Selected mode continues to work, and the later all request skips its duplicates.
        first = self.manager.add_podcasts(preview['ticket'], [0, 1], str(self.root), True, True)
        result = self.all(preview['ticket'])
        self.assertEqual((len(result['ids']), result['duplicates']), (2889, 2))
        repeat = self.all(preview['ticket'])
        self.assertEqual((len(repeat['ids']), repeat['duplicates']), (0, 2891))
        jobs = self.manager.snapshot()['jobs']
        self.assertEqual(len(jobs), 2891)
        self.assertEqual({j['id'] for j in jobs}, set(first['ids'] + result['ids']))
        self.assertTrue(all(j['status'] == 'Paused' and j['formats'] == ['mp3'] for j in jobs))
        self.assertTrue(all(j['podcast']['feed'] == preview['feed'] for j in jobs))
        self.assertNotIn('music', {j['podcast']['guid'] for j in jobs})
        self.manager.close()
        self.manager = TransferManager(self.root / 'state', default_folder=self.root)
        persisted = self.manager.snapshot()['jobs']
        self.assertEqual({j['id'] for j in persisted}, {j['id'] for j in jobs})
        self.assertTrue(all(j['status'] == 'Paused' for j in persisted))
        self.assertFalse(list(self.root.glob('*.mp3')))

    def test_10000_episode_queue_capacity_removal_and_no_media_download(self):
        preview = self.preview(feed_fixture(MAX_PODCAST_EPISODES))
        result = self.all(preview['ticket'])
        self.assertEqual((len(result['ids']), result['duplicates']), (10000, 0))
        self.assertEqual(len(self.manager.snapshot()['jobs']), 10000)
        self.assertEqual(len(json.loads(self.manager.file.read_text(encoding='utf-8'))['jobs']), 10000)
        self.assertEqual(self.manager.action('remove', result['ids']), 10000)
        self.assertEqual(self.manager.snapshot()['jobs'], [])

    def test_transactional_validation_and_capacity_accounts_only_new_jobs(self):
        preview = self.preview(feed_fixture(4))
        ticket = preview['ticket']
        for invalid in (
            lambda: self.all(ticket, authorized=False),
            lambda: self.all(ticket, indices=[0]),
            lambda: self.all('bad-ticket'),
            lambda: self.manager.add_podcasts(ticket, None, str(self.root), True, True, all_episodes='true'),
            lambda: self.manager.add_podcasts(ticket, [0, 4], str(self.root), True, True),
            lambda: self.manager.add_podcasts(ticket, list(range(101)), str(self.root), True, True),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                invalid()
        self.assertEqual(self.manager.snapshot()['jobs'], [])
        first = self.manager.add_podcasts(ticket, [0], str(self.root), True, True)['ids']
        logs = self.manager.snapshot()['logs']
        with patch('manager.MAX_QUEUE_HISTORY', 3), self.assertRaises(ValueError):
            self.all(ticket)
        self.assertEqual([j['id'] for j in self.manager.snapshot()['jobs']], first)
        self.assertEqual(self.manager.snapshot()['logs'], logs)
        with patch('manager.MAX_QUEUE_HISTORY', 4):
            result = self.all(ticket)
        self.assertEqual((len(result['ids']), result['duplicates']), (3, 1))

    def test_queued_batch_rolls_back_if_persistence_fails(self):
        preview = self.preview(feed_fixture(3))
        state = self.manager.file.read_bytes()
        with patch.object(self.manager, 'save', side_effect=OSError('test disk error')), self.assertRaises(OSError):
            self.all(preview['ticket'])
        self.assertEqual(self.manager.snapshot()['jobs'], [])
        self.assertEqual(self.manager.snapshot()['logs'], [])
        self.assertEqual(self.manager.file.read_bytes(), state)
        self.assertEqual(len(self.all(preview['ticket'])['ids']), 3)

    def test_duplicate_guids_or_urls_and_invalid_preview_limit(self):
        fixture = feed_fixture(2)
        fixture['episodes'].append({**fixture['episodes'][0], 'url': 'https://publisher.example/alias.mp3'})
        fixture['episodes'].append({**fixture['episodes'][1], 'guid': 'another-guid'})
        preview = self.preview(fixture)
        result = self.all(preview['ticket'])
        self.assertEqual((len(result['ids']), result['duplicates']), (2, 2))
        oversized = feed_fixture(MAX_PODCAST_EPISODES+1)
        with self.assertRaises(ValueError):
            self.preview(oversized)
        music_only = feed_fixture(0, music=True)
        with self.assertRaises(Unavailable):
            self.preview(music_only)

    def test_loopback_api_accepts_all_flag_without_indices(self):
        fixture = feed_fixture(201)
        server = make_server(self.manager)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        origin = f'http://127.0.0.1:{server.server_port}'
        try:
            with urlopen(origin+'/api/session', timeout=5) as response:
                token = json.load(response)['token']
            def post(path, payload):
                req = Request(origin+path, data=json.dumps(payload).encode('utf-8'),
                              headers={'Content-Type': 'application/json',
                                       'X-FSD-Token': token, 'Origin': origin})
                with urlopen(req, timeout=10) as response:
                    return json.load(response)
            with patch('manager.list_feed', return_value=fixture):
                preview = post('/api/podcast-preview', {'url': fixture['source']})
            payload = {'ticket': preview['ticket'], 'all': True,
                       'authorized': True, 'paused': True, 'folder': str(self.root)}
            with self.assertRaises(HTTPError) as denied:
                post('/api/podcast-add', {**payload, 'authorized': False})
            self.assertEqual(denied.exception.code, 400)
            with self.assertRaises(HTTPError) as ambiguous:
                post('/api/podcast-add', {**payload, 'indices': [0]})
            self.assertEqual(ambiguous.exception.code, 400)
            result = post('/api/podcast-add', payload)
            self.assertEqual(len(result['ids']), 201)
            self.assertTrue(all(j['status']=='Paused' for j in self.manager.snapshot()['jobs']))
            self.assertEqual(post('/api/action', {'action': 'remove', 'ids': result['ids']})['count'], 201)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
