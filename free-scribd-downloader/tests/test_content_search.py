import json
import unittest
from urllib.parse import urlsplit
from content_search import search_public_content, parse_official, parse_index, official_url, search_site_api
from documents import Unavailable

CARDS={
'scribd':b'<a href="/document/493650750/Research-Process">Research Process</a><a href="/doc/493650750/duplicate">Research Process</a><a hidden href="/doc/99/hidden">Research Process secret</a><script><a href="/doc/98/a">Research Process</a></script>',
'slideshare':b'<a href="/slideshow/research-process/12345"><img alt="Research Process presentation"></a><a href="https://evil.org/slideshow/research/123">Research Process</a>',
'everand':b'<a href="/book/42/Research-Process">Research Process book</a><a href="/audiobook/43/Research-Process">Research Process audio</a><a href="/podcast-show/44/Research-Process">Research Process podcast</a><a href="/listen/podcast/45">Research Process episode</a>',
}
class ContentSearchTest(unittest.TestCase):
    def test_three_sites_and_actions(self):
        def transport(url,*args,**kwargs):
            kwargs['url_validator'](url)
            platform=next(p for p in CARDS if p in urlsplit(url).hostname)
            return CARDS[platform],'text/html','',url
        result=search_public_content('Research Process',transport=transport)
        self.assertEqual(result['total'],6)
        self.assertFalse(result['partial'])
        self.assertEqual([len(p['results']) for p in result['platforms']],[1,1,4])
        self.assertEqual({r['action'] for p in result['platforms'] for r in p['results']},{'document','open','podcast'})
        self.assertTrue(all(r['availability']=='unverified' for p in result['platforms'] for r in p['results']))
    def test_public_index_and_partial(self):
        calls=[]
        def transport(url,*args,**kwargs):
            calls.append(url);kwargs['url_validator'](url)
            if urlsplit(url).hostname!='www.bing.com':raise Unavailable('Challenge')
            return (b'<rss><channel><item><title>Research Process</title><link>https://www.scribd.com/doc/20/research</link></item><item><title>Research Process</title><link>https://evil.org/doc/10</link></item></channel></rss>','application/rss+xml','',url)
        result=search_public_content('Research Process','scribd',transport=transport)
        self.assertEqual(result['total'],1)
        self.assertTrue(result['partial'])
        self.assertEqual(result['platforms'][0]['results'][0]['provider'],'web-index')
        self.assertEqual(len(calls),2)
        calls.clear()
        result=search_public_content('Research Process','scribd',False,transport=transport)
        self.assertEqual(result['total'],0)
        self.assertEqual(len(calls),1)
    def test_challenge_and_redirect_reject(self):
        with self.assertRaises(Unavailable):parse_official(b'<title>Client Challenge</title>',official_url('scribd','test'),'scribd')
        with self.assertRaises(Unavailable):parse_index(b'<!DOCTYPE rss><rss/>','scribd')
        def transport(url,*args,**kwargs):
            kwargs['url_validator']('https://www.scribd.com/document/3/test')
            raise AssertionError('wrong redirect accepted')
        self.assertEqual(search_public_content('test','scribd',False,transport=transport)['total'],0)
    def test_validate_query_and_platform(self):
        for args in [('x','all'),('test','invalid'),('a\nb','scribd')]:
            with self.assertRaises(ValueError):search_public_content(*args)

class SiteApiTest(unittest.TestCase):
    def test_site_results_keep_order_pages_and_author(self):
        scribd={'results':{'documents':{'content':{'documents':[
            {'reader_url':'https://www.scribd.com/document/2/Stages','title':'8 Stages','pageCount':11,'author':{'name':'A  B'}},
            {'reader_url':'https://evil.org/document/3/x','title':'x'},
            {'reader_url':'https://www.scribd.com/document/1/Other','title':'Other','pageCount':4,'author':None}]}}}}
        slides={'data':{'search':{'slideshows':{'edges':[{'node':{'canonicalUrl':'https://www.slideshare.net/slideshow/deck/9','title':'Deck','totalSlides':18,'user':{'name':'C'}}},{'node':None}]}}}}
        def transport(url,*args,**kwargs):
            kwargs['url_validator'](url)
            if urlsplit(url).hostname=='www.scribd.com':
                self.assertIsNone(kwargs['post']);return json.dumps(scribd).encode(),'application/json',None,url
            self.assertEqual(json.loads(kwargs['post'])['variables']['query'],'Research Process')
            return json.dumps(slides).encode(),'application/json',None,url
        rows=search_site_api('scribd','Research Process',lambda:None,transport)
        self.assertEqual([(r['id'],r.get('pages'),r.get('author')) for r in rows],[('scribd:2',11,'A B'),('scribd:1',4,None)])
        rows=search_site_api('slideshare','Research Process',lambda:None,transport)
        self.assertEqual([(r['id'],r['pages'],r['author']) for r in rows],[('slideshare:9',18,'C')])
        with self.assertRaises(Unavailable):search_site_api('scribd','test',lambda:None,lambda url,*a,**k:(b'<html>','text/html',None,url))
    def test_api_first_then_search_page(self):
        row={'id':'scribd:1','title':'Unrelated words','provider':'official','url':'u'}
        found=search_public_content('Research','scribd',False,api=lambda *a:[row],renderer=lambda *a:self.fail('browser used'))['platforms'][0]
        self.assertEqual((found['officialStatus'],found['browserStatus'],found['results']),('results','not-used',[row]))
        def broken(*a):raise Unavailable('Unexpected search response.')
        found=search_public_content('Research','scribd',False,api=broken,renderer=lambda *a:[row])['platforms'][0]
        self.assertEqual((found['browserStatus'],len(found['results']),len(found['warnings'])),('completed',1,1))

class RenderedSearchTest(unittest.TestCase):
    def test_actual_rendered_public_cards(self):
        import os
        from urllib.parse import quote
        from catalogue_browser import _browser_paths
        from catalogue_cards import render_cards
        browser=[os.environ['FSD_TEST_CHROMIUM']] if os.environ.get('FSD_TEST_CHROMIUM') else _browser_paths()
        if not browser:self.skipTest('No browser installed.')
        source='data:text/html,'+quote('<html><body><script>setTimeout(()=>{let a=document.createElement("a");a.href="https://www.scribd.com/document/123/Research";a.textContent="Research Process";document.body.append(a)},500)</script></body></html>')
        links=render_cards(source,lambda u:self.assertEqual(u,source),lambda rows:rows,browsers=browser)
        self.assertEqual(links,[{'url':'https://www.scribd.com/document/123/Research','title':'Research Process'}])

class OfficialBrowserPreferenceTest(unittest.TestCase):
    def test_browser_first_and_no_retry_after_challenge(self):
        def forbidden(*a,**k):raise AssertionError('HTTP should not follow browser challenge')
        def blocked(*a):raise Unavailable('Official search displayed a challenge; stopped.')
        result=search_public_content('Research Process','scribd',False,transport=forbidden,renderer=blocked)
        self.assertEqual(result['total'],0)
        self.assertEqual(result['platforms'][0]['officialStatus'],'unavailable')
        def mock_browser(url,validate,project):
            validate(url)
            return project([{'url':'https://www.scribd.com/document/493650750/Research-Process','title':'8 Stages of the Research Process'}])
        result=search_public_content('Research Process','scribd',False,transport=forbidden,renderer=mock_browser)
        self.assertEqual(result['total'],1)

class IndependentIndexTest(unittest.TestCase):
    def test_ddg_html_alternative_source_and_redirect(self):
        from urllib.parse import quote
        from content_search import parse_ddg_index,_ddg_url
        good='https://www.slideshare.net/slideshow/research-process/123'
        malicious='https://evil.example/slideshow/research-process/777'
        payload=('<title>Research Process at DuckDuckGo</title>'
                 '<a class="result__a" href="//duckduckgo.com/l/?uddg='+quote(good,safe='')+'">Research Process</a>'
                 '<a class="result__a" href="'+malicious+'">Research Process</a>'
                 '<a href="'+good+'">Unrelated navigation</a>').encode()
        calls=[]
        def transport(url,*args,**kwargs):
            calls.append(url);kwargs['url_validator'](url)
            if urlsplit(url).hostname=='www.slideshare.net':raise Unavailable('Client Challenge')
            if urlsplit(url).hostname=='www.bing.com':return b'<rss><channel/></rss>','application/rss+xml','',url
            return payload,'text/html','',url
        result=search_public_content('Research Process','slideshare',transport=transport)
        row=result['platforms'][0]
        self.assertEqual(len(calls),3)
        self.assertEqual(row['indexSource'],'DuckDuckGo')
        self.assertEqual(row['officialStatus'],'unavailable')
        self.assertEqual([r['url'] for r in row['results']],[good])
        self.assertEqual(row['results'][0]['availability'],'unverified')
        with self.assertRaises(Unavailable):
            parse_ddg_index(b'<form action="/anomaly.js"></form>',_ddg_url('slideshare','Research Process'),'slideshare')

class VisibleChromeSearchTest(unittest.TestCase):
    def test_visible_chrome_no_hidden_or_http_fallback(self):
        from unittest.mock import Mock
        renderer=Mock(return_value=None)
        transport=Mock(side_effect=AssertionError('No official HTTP fallback in visible mode'))
        result=search_public_content('Research Process','scribd',False,renderer=renderer,transport=transport,visible_chrome=True)
        row=result['platforms'][0]
        self.assertEqual(row['browserMode'],'visible-chrome')
        self.assertEqual(row['browserStatus'],'startup-unavailable')
        renderer.assert_called_once()
        transport.assert_not_called()
        self.assertEqual(result['total'],0)

    def test_visible_mode_does_not_retry_after_challenge(self):
        from unittest.mock import Mock
        renderer=Mock(side_effect=Unavailable('Official security challenge'))
        transport=Mock(side_effect=AssertionError('Do not retry challenge'))
        row=search_public_content('Research Process','scribd',False,renderer=renderer,transport=transport,visible_chrome=True)['platforms'][0]
        self.assertEqual(row['browserStatus'],'navigation-unavailable')
        self.assertEqual(row['browserMode'],'visible-chrome')
        renderer.assert_called_once()
        transport.assert_not_called()
        self.assertFalse(row['results'])

    def test_visible_mode_is_real_option_not_str(self):
        with self.assertRaises(ValueError):
            search_public_content('Research Process','scribd',False,visible_chrome='yes')

    @unittest.skipUnless(__import__('os').name=='nt','Native Windows Chrome window evidence only.')
    def test_actual_visible_chrome_public_metadata_fixture(self):
        from urllib.parse import quote
        from catalogue_browser import _chrome_paths
        from catalogue_cards import render_cards
        if not _chrome_paths():self.skipTest('Stable Google Chrome not installed.')
        source='data:text/html,'+quote('<html><body><a href="https://www.scribd.com/document/123/Research">Research Process</a></body></html>')
        evidence={}
        records=render_cards(source,lambda u:self.assertEqual(u,source),lambda rows:rows,visible=True,evidence=evidence)
        self.assertTrue(evidence.get('visibleWindowObserved'),evidence)
        self.assertTrue(evidence.get('chrome'),evidence)
        self.assertFalse(evidence['headless'])
        self.assertTrue(evidence.get('navigationStarted'),evidence)
        self.assertEqual(records,[{'url':'https://www.scribd.com/document/123/Research','title':'Research Process'}])


class SearchNormalization(unittest.TestCase):
    def test_slug_and_arabic(self):
        from content_search import _record,_rank
        row=_record('https://www.everand.com/podcast-show/414106971/TED-Talks-Daily','Listen','everand','official')
        self.assertEqual(_rank([row],'TED Talks Daily'),[row])
        self.assertEqual(_rank([dict(row,title='إِدارة')],'ادارة')[0]['title'],'إِدارة')
