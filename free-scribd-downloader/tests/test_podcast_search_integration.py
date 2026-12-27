"""Search tickets, API trust boundary and queue confirmation (offline)."""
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
from manager import TransferManager

RECORD={'kind':'show','title':'Independent QA show','show':'Independent QA show',
        'publisher':'QA Publisher','date':'','provider':'Apple Podcasts',
        'sourceUrl':'https://podcasts.apple.com/us/podcast/example/id123',
        'feed':'https://publisher.example/feed.xml','everandVerified':False}
RESULT={'query':'Independent QA','kind':'show','partial':False,'warnings':[],'results':[RECORD]}
PREVIEW={'title':RECORD['title'],'publisher':RECORD['publisher'],
         'source':RECORD['sourceUrl'],'feed':RECORD['feed'],
         'mappingNote':'Public name result. Everand listing unverified.',
         'identityConfirmationRequired':True,'everandVerified':False,
         'nameSearchProvider':'Apple Podcasts','nameSearchSource':RECORD['sourceUrl'],
         'episodes':[{'title':'QA episode','guid':'episode-1','date':'Tue, 01 Dec 2026 08:00:00 GMT',
                      'url':'https://publisher.example/episode.mp3','length':1000,'bulkEligible':True}]}

class SearchIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.m=TransferManager(self.root/'state',default_folder=self.root)
        self.search=patch('manager.search_podcasts',return_value=RESULT).start()
        self.resolve=patch('manager.resolve_search_result',return_value=PREVIEW).start()
        self.media=patch('manager.acquire_episode',side_effect=AssertionError('No media in offline test')).start()
    def tearDown(self):
        self.m.close();self.media.assert_not_called();patch.stopall();self.tmp.cleanup()
    def test_preview_ticket_and_identity(self):
        r=self.m.search_podcasts('Independent QA','show')
        self.assertEqual(r['results'][0]['index'],0)
        self.assertNotIn('feed',r['results'][0])
        self.assertFalse(r['results'][0]['everandVerified'])
        r['results'][0]['sourceUrl']='https://evil.example/changed'
        for ticket,index in [('wrong',0),(r['ticket'],-1),(r['ticket'],1),(r['ticket'],True),(r['ticket'],'0')]:
            with self.assertRaises(ValueError):self.m.preview_search_podcast(ticket,index)
        self.resolve.assert_not_called()
        p=self.m.preview_search_podcast(r['ticket'],0)
        self.resolve.assert_called_once_with(RECORD)
        self.assertTrue(p['identityConfirmationRequired']);self.assertFalse(p['everandVerified'])
        with self.assertRaises(ValueError):self.m.add_podcasts(p['ticket'],None,str(self.root),True,True,all_episodes=True)
        self.assertFalse(self.m.snapshot()['jobs'])
        q=self.m.add_podcasts(p['ticket'],None,str(self.root),True,True,all_episodes=True,identity_confirmed=True)
        self.assertEqual(len(q['ids']),1)
        spec=self.m.snapshot()['jobs'][0]['podcast'];self.assertFalse(spec['everandVerified'])
        self.assertEqual(spec['nameSearchProvider'],'Apple Podcasts')
        self.assertTrue(spec['identityConfirmed'])
    def test_expiry_and_bounded_cache(self):
        first=self.m.search_podcasts('Independent QA','show')
        for _ in range(5):self.m.search_podcasts('Independent QA','show')
        self.assertEqual(len(self.m.podcast_searches),5)
        with self.assertRaisesRegex(ValueError,'expired'):self.m.preview_search_podcast(first['ticket'],0)
        latest=self.m.search_podcasts('Independent QA','show')
        self.m.podcast_searches[latest['ticket']]=(time.monotonic()-1,[RECORD])
        with self.assertRaisesRegex(ValueError,'expired'):self.m.preview_search_podcast(latest['ticket'],0)
    def test_http_csrf_and_server_side_result_selection(self):
        server=make_server(self.m,0);threading.Thread(target=server.serve_forever,daemon=True).start()
        base=f'http://127.0.0.1:{server.server_port}'
        def request(path,data,token=None):
            headers={'Content-Type':'application/json','Origin':base}
            if token:headers['X-FSD-Token']=token
            try:
                with urlopen(Request(base+path,data=json.dumps(data).encode(),headers=headers),timeout=5) as r:return r.status,json.load(r)
            except HTTPError as e:return e.code,json.load(e)
        try:
            with urlopen(base+'/api/session',timeout=5) as r:token=json.load(r)['token']
            self.assertEqual(request('/api/podcast-search',{'query':'QA','kind':'show'})[0],403)
            status,res=request('/api/podcast-search',{'query':'QA','kind':'show'},token)
            self.assertEqual(status,200)
            self.assertEqual(request('/api/podcast-search-preview',{'ticket':res['ticket'],'index':99},token)[0],400)
            status,p=request('/api/podcast-search-preview',{'ticket':res['ticket'],'index':0,'feed':'https://evil.example/override','sourceUrl':'https://evil.example/override'},token)
            self.assertEqual(status,200);self.resolve.assert_called_once_with(RECORD)
            self.assertEqual(request('/api/podcast-add',{'ticket':p['ticket'],'all':True,'authorized':True,'paused':True,'folder':str(self.root)},token)[0],400)
            self.assertEqual(request('/api/podcast-add',{'ticket':p['ticket'],'all':True,'identityConfirmed':True,'authorized':True,'paused':True,'folder':str(self.root)},token)[0],200)
        finally:server.shutdown();server.server_close()

if __name__=='__main__':unittest.main()
