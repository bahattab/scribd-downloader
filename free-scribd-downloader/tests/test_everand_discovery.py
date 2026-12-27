"""Trust-boundary and discovery fixtures; no network required."""
import json, unittest
from html import escape
from urllib.parse import urlsplit,parse_qs
from documents import Unavailable
from podcasts import list_feed, parse_rss

SHOW='https://www.everand.com/podcast-show/12345/Real-Show'
EP='https://www.everand.com/podcast/67890/A-Real-Episode'
FEED='https://publisher.example/show.rss'
FEED2='https://different.example/show.rss'
NAME='A Real Show'
AUTHOR='Trusted Publisher'
NAMES=['A Real Episode','A Second Episode']
DATES=['Dec 23, 2026','Dec 22, 2026']

def show_page(show=NAME,canonical=SHOW,samples=True,publisher=AUTHOR,rss=''):
    rows=''
    if samples:
        for ident,title,day in zip((67890,67891),NAMES,DATES):
            rows+=f'<li data-e2e="content-preview-list-item"><a href="/podcast/{ident}/slug"><h3 data-e2e="podcast-episode-title">{title}</h3></a><div>{day}</div></li>'
    return (f'<html><head><meta property="og:url" content="{canonical}"><link rel="canonical" href="{canonical}">'
            f'<meta property="og:title" content="{escape(show)} - Podcast | Everand">'
            f'<meta property="og:title" content="{escape(show)}"><meta property="og:description" content="Hosted by {escape(publisher)}">'
            f'{rss}</head><body><h1>{escape(show)}</h1><ul>{rows}</ul></body></html>').encode()

def episode_page(title=NAMES[0],day=DATES[0],canonical=EP,series=SHOW,series_title=NAME):
    day_html=f'<div data-e2e="content-preview-metadata-release-date"><span>Released:</span><div><span>{day}</span></div></div>' if day else ''
    return (f'<html><head><link rel="canonical" href="{canonical}"><meta property="og:title" content="{escape(title)} | {escape(series_title)} Podcast">'
            f'<meta property="og:url" content="{canonical}"></head><body><h1>{escape(title)}</h1>'
            f'<a data-e2e="podcasts-header-series-link" href="{series}">{escape(series_title)}</a>{day_html}</body></html>').encode()

def rss(title=NAME,author=AUTHOR,names=NAMES,pubdates=('Wed, 23 Dec 2026 05:00:00 GMT','Tue, 22 Dec 2026 05:00:00 GMT'),
        extra='',suffix=''):
    items=''.join(f'<item><title>{escape(n)}</title><guid>{i}</guid><pubDate>{d}</pubDate>'
                  f'<enclosure url="https://publisher.example/{i}.mp3" type="audio/mpeg" length="5"/></item>' for i,(n,d) in enumerate(zip(names,pubdates)))
    return (f'<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
            f'<title>{escape(title)}</title><itunes:author>{escape(author)}</itunes:author>{extra}{items}{suffix}</channel></rss>').encode()

def row(title=NAME,author=AUTHOR,feed=FEED):
    return {'collectionName':title,'artistName':author,'feedUrl':feed,'genres':['Podcasts','Education']}

class Transport:
    def __init__(self,show=None,ep=None,rows=None,feeds=None,episode_rows=None):
        self.show=show if show is not None else show_page()
        self.ep=ep if ep is not None else episode_page()
        self.rows=rows if rows is not None else [row()]
        self.feeds=feeds if feeds is not None else {FEED:rss()}
        self.episode_rows=episode_rows if episode_rows is not None else []
        self.calls=[]
    def __call__(self,url,*args,**kwargs):
        if 'url_validator' in kwargs:kwargs['url_validator'](url)
        self.calls.append(url);p=urlsplit(url)
        if p.hostname=='www.everand.com':
            # Validate source route; no player or hidden endpoint is requested.
            if p.path.startswith('/podcast-show/12345'):
                return self.show,'text/html',None,SHOW
            if p.path.startswith('/podcast/67890'):
                return self.ep,'text/html',None,EP
            raise AssertionError(url)
        if p.hostname=='itunes.apple.com':
            self.assert_directory(p)
            return json.dumps({'results':self.episode_rows if parse_qs(p.query).get('entity')==['podcastEpisode'] else self.rows}).encode(),'application/json',None,url
        if url in self.feeds:return self.feeds[url],'application/rss+xml',None,url
        raise AssertionError(url)
    def assert_directory(self,p):
        assert p.path=='/search' and 'term=' in p.query and 'entity=podcast' in p.query

class DiscoveryTests(unittest.TestCase):
    def test_show_dynamic_spoofed_slug_is_not_used(self):
        t=Transport()
        r=list_feed('https://www.everand.com/podcast-show/12345/Injected-Slug',t)
        self.assertEqual((r['title'],r['publisher'],len(r['episodes'])),(NAME,AUTHOR,2))
        self.assertEqual(r['matchedEpisodeSamples'],2)
        self.assertIn('apple-directory',r['discoveryMethod'])
        self.assertEqual(len(t.calls),3)
        self.assertNotIn('Injected',t.calls[1])

    def test_episode_player_reference_uses_only_public_catalogue(self):
        t=Transport()
        r=list_feed('https://www.everand.com/listen/podcast/67890?tracking=ignore',t)
        self.assertEqual([x['title'] for x in r['episodes']],[NAMES[0]])
        self.assertTrue(r['episodeDateVerified'])
        self.assertEqual(len(t.calls),4)
        self.assertTrue(all('/listen/' not in x for x in t.calls))
        self.assertNotIn('tracking',t.calls[0])

    def test_wrong_canonical_and_title_conflict(self):
        for h in (show_page(canonical='https://www.everand.com/podcast-show/9876/Wrong'),
                  show_page().replace(b'<h1>A Real Show</h1>',b'<h1>Different</h1>')):
            t=Transport(show=h)
            with self.assertRaises(Unavailable):list_feed(SHOW,t)
            self.assertEqual(len(t.calls),1)

    def test_reject_mismatched_publisher_and_title(self):
        for body in (rss(author='Unrelated Publisher'),rss(title='Not The Show')):
            with self.assertRaises(Unavailable):list_feed(SHOW,Transport(feeds={FEED:body}))

    def test_reject_ambiguous_verified_feeds(self):
        t=Transport(rows=[row(),row(feed=FEED2)],feeds={FEED:rss(),FEED2:rss()})
        with self.assertRaises(Unavailable):list_feed(SHOW,t)

    def test_reject_directory_mismatch_without_fetch(self):
        t=Transport(rows=[row(title='Similar Show'),row(feed='https://www.everand.com/listen/podcast/123')])
        with self.assertRaises(Unavailable):list_feed(SHOW,t)
        self.assertEqual(len(t.calls),2)

    def test_episode_wrong_date_or_missing_date_or_missing_match(self):
        t=Transport(ep=episode_page(day='Jan 01, 2026'))
        with self.assertRaises(Unavailable):list_feed(EP,t)
        t=Transport(show=show_page(samples=False),ep=episode_page(day=''))
        with self.assertRaisesRegex(Unavailable,'release date'):list_feed(EP,t)
        t=Transport(feeds={FEED:rss(names=['Not this episode',NAMES[1]])})
        with self.assertRaises(Unavailable):list_feed(EP,t)

    def test_public_feed_link_fallback(self):
        t=Transport(show=show_page(rss=f'<link rel="alternate" type="application/rss+xml" href="{FEED}">'),rows=[])
        r=list_feed(SHOW,t)
        self.assertEqual(r['discoveryMethod'],'everand-public-metadata+declared-rss')
        self.assertEqual(r['matchedEpisodeSamples'],2)

    def test_music_flag_and_music_channel(self):
        item='<item><title>Concert Set</title><guid>music</guid><enclosure url="https://publisher.example/music.mp3" type="audio/mpeg"/></item>'
        _,_,eps=parse_rss(rss(suffix=item))
        self.assertTrue(eps[0]['bulkEligible']);self.assertFalse(eps[-1]['bulkEligible'])
        with self.assertRaises(Unavailable):parse_rss(rss(extra='<itunes:category text="Music"/>'))
        music_item='<item><title>Ambiguous Talk</title><guid>m2</guid><itunes:category text="Music"/><enclosure url="https://publisher.example/music2.mp3" type="audio/mpeg"/></item>'
        _,_,eps=parse_rss(rss(suffix=music_item));self.assertFalse(eps[-1]['bulkEligible'])
        self.assertEqual(len(eps),3)

    def test_large_rss_limit_not_silently_truncated(self):
        with self.assertRaisesRegex(Unavailable,'10,000'):
            parse_rss(rss(suffix='<item/>'*10001))

    def test_unconfirmed_show_candidate_after_missing_metadata(self):
        blocked=b'<html><head><title>Everand</title></head></html>'
        t=Transport(show=blocked)
        r=list_feed('https://www.everand.com/podcast-show/12345/A-Real-Show',t)
        self.assertTrue(r['identityConfirmationRequired'])
        self.assertEqual(r['discoveryMethod'],'directory-title-unconfirmed')
        self.assertIn('numeric Everand ID is NOT verified',r['mappingNote'])
        self.assertEqual((r['title'],r['publisher'],len(r['episodes'])),(NAME,AUTHOR,2))
        self.assertFalse(r['episodeDateVerified'])

    def test_unconfirmed_episode_candidate_requires_directory_release_date(self):
        blocked=b'<html><head><title>Everand</title></head></html>'
        title='A Real Podcast Episode'
        episode_row={'wrapperType':'podcastEpisode','trackName':title,'collectionName':NAME,
                     'releaseDate':'2026-12-23T08:00:00Z','feedUrl':FEED}
        ep_url='https://www.everand.com/podcast/67890/A-Real-Podcast-Episode'
        t=Transport(ep=blocked,episode_rows=[episode_row,episode_row],feeds={FEED:rss(names=[title,NAMES[1]])})
        r=list_feed(ep_url,t)
        self.assertEqual([e['title'] for e in r['episodes']],[title])
        self.assertTrue(r['identityConfirmationRequired'] and r['directoryEpisodeDateVerified'])
        self.assertFalse(r['episodeDateVerified'])
        self.assertEqual(r['discoveryMethod'],'directory-title-unconfirmed')
        for changed in ({**episode_row,'releaseDate':''},{**episode_row,'releaseDate':'2026-12-21T08:00:00Z'}):
            with self.assertRaises(Unavailable):
                list_feed(ep_url,Transport(ep=blocked,episode_rows=[changed],feeds={FEED:rss(names=[title,NAMES[1]])}))

    def test_unconfirmed_episode_candidate_rejects_ambiguity(self):
        blocked=b'<html><head><title>Everand</title></head></html>'
        title='A Real Podcast Episode'
        episode_row={'wrapperType':'podcastEpisode','trackName':title,'collectionName':NAME,
                     'releaseDate':'2026-12-23T08:00:00Z','feedUrl':FEED}
        t=Transport(ep=blocked,episode_rows=[episode_row,{**episode_row,'releaseDate':'2025-12-23T08:00:00Z'}])
        with self.assertRaises(Unavailable):list_feed('https://www.everand.com/podcast/67890/A-Real-Podcast-Episode',t)

    def test_conflicting_canonical_never_falls_back(self):
        h=show_page(canonical='https://www.everand.com/podcast-show/9876/Wrong').replace(b'<h1>A Real Show</h1>',b'')
        t=Transport(show=h)
        with self.assertRaises(Unavailable):list_feed('https://www.everand.com/podcast-show/12345/A-Real-Show',t)
        self.assertEqual(len(t.calls),1)

    def test_unconfirmed_show_rejects_wrong_publisher_or_ambiguous_directory(self):
        blocked=b'<html><head><title>Everand</title></head></html>'
        u='https://www.everand.com/podcast-show/12345/A-Real-Show'
        with self.assertRaises(Unavailable):list_feed(u,Transport(show=blocked,feeds={FEED:rss(author='Different')}))
        with self.assertRaises(Unavailable):list_feed(u,Transport(show=blocked,rows=[row(),row(feed=FEED2)]))

if __name__=='__main__':unittest.main()
