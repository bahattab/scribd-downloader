import io, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from documents import normalize_input_url, checked_url, acquire, Unavailable
from podcasts import parse_rss,list_feed,resolve_feed,public_podcast_url
from manager import TransferManager,fixture_pdf

RSS=b'''<?xml version="1.0"?><rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel><title>TED Talks Daily</title><itunes:author>TED</itunes:author>
<item><title>Sunday Pick: How to care for the people who take care of us (w/ Ai-jen Poo)</title><pubDate>Sun, 12 May 2024 08:00:00 GMT</pubDate><guid>a</guid><enclosure type="audio/mpeg" url="https://publisher.example/a.mp3" length="1234"/></item>
<item><title>Another spoken episode</title><guid>b</guid><enclosure type="audio/mpeg" url="https://publisher.example/b.mp3" length="1234"/></item>
<item><title>duplicate</title><guid>b</guid><enclosure type="audio/mpeg" url="https://publisher.example/c.mp3"/></item>
<item><title>not a public enclosure</title><guid>c</guid><enclosure type="audio/mpeg" url="https://www.everand.com/listen/podcast/123"/></item>
<item><title>not an MP3</title><guid>d</guid><enclosure type="application/vnd.apple.mpegurl" url="https://publisher.example/stream.m3u8"/></item>
</channel></rss>'''
def fixture_transport(url,*args,**kwargs):
    return RSS,'application/rss+xml',None,url
class MediaTests(unittest.TestCase):
    def test_embed_normalization(self):
        self.assertEqual(normalize_input_url('https://www.scribd.com/embeds/123/content?start_page=1'),'https://www.scribd.com/document/123')
        with self.assertRaises(ValueError):checked_url('https://www.scribd.com/embeds/123/content')
        with self.assertRaises(ValueError):normalize_input_url('https://www.scribd.com/embeds/123/private')
    def test_slideshare_safety(self):
        ref='https://www.slideshare.net/slideshow/example/123'
        self.assertEqual(checked_url(ref),ref)
        self.assertEqual(checked_url('https://www.slideshare.net/author/example'),'https://www.slideshare.net/author/example')
        calls=[]
        def blocked(url,*args):
            calls.append(url);return b'<html><a href="https://cdn.slidesharecdn.com/preview.pdf" download>Download</a><button>Download</button></html>','text/html',None,url
        with self.assertRaises(Unavailable):acquire(ref,lambda:None,lambda *a:None,transport=blocked)
        self.assertEqual(calls,[ref])
        def published(url,*args):
            if url==ref:return b'<html><a href="https://publisher.example/official.pdf" download>Download</a></html>','text/html',None,url
            return fixture_pdf(),'application/pdf','official.pdf',url
        _,kind,_=acquire(ref,lambda:None,lambda *a:None,transport=published)
        self.assertEqual(kind,'pdf')
    def test_rss_boundaries_and_identity(self):
        title,author,episodes=parse_rss(RSS)
        self.assertEqual((title,author,len(episodes)),('TED Talks Daily','TED',2))
        for payload in (b'<!DOCTYPE rss SYSTEM "http://example.com">\n'+RSS,b'<html>login</html>'):
            with self.assertRaises(Unavailable):parse_rss(payload)
        with self.assertRaises(ValueError):public_podcast_url('https://www.everand.com/podcast/123')
        with self.assertRaises(Unavailable):resolve_feed('https://www.everand.com/podcast/999')
        result=list_feed('https://www.everand.com/listen/podcast/731670963',fixture_transport)
        self.assertEqual(len(result['episodes']),1)
        self.assertIn('not independently verified',result['mappingNote'])
        for bad in (RSS.replace(b'12 May 2024',b'13 May 2024'),RSS.replace(b'<itunes:author>TED',b'<itunes:author>Other')):
            with self.assertRaises(Unavailable):list_feed('https://www.everand.com/podcast/731670963',lambda url,*a,**k:(bad,'application/rss+xml',None,url))
    def test_queue_preview_tickets_and_permission(self):
        with tempfile.TemporaryDirectory() as t:
            base=Path(t);m=TransferManager(base/'state',default_folder=base)
            try:
                with patch('manager.list_feed',lambda u:list_feed(u,fixture_transport)):
                    result=m.preview_podcasts('https://www.everand.com/podcast-show/414106971/TED-Talks-Daily')
                self.assertEqual(result['total'],2)
                self.assertNotIn('url',result['episodes'][0])
                for ticket,indices,auth in [('fake',[0],True),(result['ticket'],[100],True),(result['ticket'],[0],False)]:
                    with self.assertRaises(ValueError):m.add_podcasts(ticket,indices,str(base),auth,True)
                self.assertEqual(m.snapshot()['jobs'],[])
                added=m.add_podcasts(result['ticket'],[0,1],str(base),True,True)
                self.assertEqual(len(added['ids']),2)
                self.assertEqual(m.add_podcasts(result['ticket'],[0],str(base),True,True)['duplicates'],1)
                self.assertTrue(all(j['formats']==['mp3'] and j['status']=='Paused' for j in m.snapshot()['jobs']))
            finally:m.close()

if __name__=='__main__':unittest.main()
