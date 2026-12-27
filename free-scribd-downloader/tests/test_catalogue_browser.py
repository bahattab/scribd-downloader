"""Public catalogue renderer bounds and ordinary visible-DOM trust tests."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import urlencode

import catalogue_browser as cb


def url(page=1, query='Science Vs', all_language=True):
    q = {'query': query, 'content_type': 'podcasts', 'page': page}
    if all_language:
        q.update(ct_lang='0', filters='{"language":["0"]}')
    return 'https://www.everand.com/search?' + urlencode(q)


def observation(**changes):
    return {'url': url(), 'ready': 'complete', 'visibleCards': 1,
            'cards': [{'title': 'Example title', 'url': 'https://www.everand.com/podcast-show/12345/Example-Title'}],
            'paginationText': '1 - 40 of 17,909 results for "science vs"',
            'nextEnabled': True, 'empty': False, 'challenge': False, **changes}


class RendererTrustTests(unittest.TestCase):
    def test_public_url_allowlist_includes_pagination_and_all_languages(self):
        for page in (1, 2, 250, 999, 1000):
            for lang in (True, False):
                self.assertEqual(cb._url_parts(url(page, 'العلوم', lang)), ('العلوم', page, lang))
        for bad in (None, 'https://evil.example/search?' + url().split('?')[1],
                    url().replace('https:', 'http:'), url().replace('/search?', '/listen/podcast/123?'),
                    url().replace('www.everand.com', 'user@www.everand.com'),
                    url().replace('www.everand.com', 'www.everand.com:443'),
                    url() + '&x=1', url() + '#anchor', url() + '&page=2',
                    url().replace('ct_lang=0', 'ct_lang=1'),
                    url().replace('%220%22', '%221%22'),
                    url(0), url(1001), url('01'), url(query='https://everand.com'),
                    url(query='bad\u202ename'), url(query='<script>'), url(query='evil.example')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cb._url_parts(bad)
        with patch.object(cb, '_browser_paths') as paths:
            self.assertEqual(cb.render_public_catalogue(url()+'&unsafe=extra')['status'], 'invalid-url')
            paths.assert_not_called()

    def test_final_public_route_can_omit_first_page_only(self):
        observed = ('https://www.everand.com/search?query=001+In+the+Beginning&content_type=podcasts'
                    '&ct_lang=0&filters=%7B%22language%22%3A%5B%220%22%5D%7D')
        first = cb._url_parts(url(1,'001 In the Beginning'))
        later = cb._url_parts(url(2,'001 In the Beginning'))
        self.assertEqual(cb._final_url_parts(observed),('001 In the Beginning',1,True,False))
        self.assertTrue(cb._same_search(observed,first))
        self.assertFalse(cb._same_search(observed,later))
        with self.assertRaises(ValueError):
            cb._url_parts(observed) # do NOT loosen explicit navigation URL
        raw = observation(url=observed, visibleCards=40,
                          paginationText='1 - 40 of 167 results for "001 In the Beginning"',
                          cards=[{'title':'001- In the Beginning',
                                  'url':'https://www.everand.com/podcast/418268471/001-In-the-Beginning'}])
        self.assertEqual(cb._state(raw,first)[0:2],('success',raw['cards']))
        self.assertEqual(cb._state(raw,later)[0],'pending')

    def test_final_filter_json_normalization_is_semantic_but_exact(self):
        semantic = url().replace('%7B%22language%22%3A%5B%220%22%5D%7D',
                                 '%7B+%22language%22%3A+%5B+%220%22+%5D+%7D')
        wanted = cb._url_parts(url())
        self.assertTrue(cb._same_search(semantic,wanted))
        for bad in (url()+'&additional=private', url().replace('ct_lang=0','ct_lang=1'),
                    url().replace('%220%22','%22en%22'),
                    url().replace('%7B%22language%22%3A%5B%220%22%5D%7D',
                                  '%7B%22language%22%3A%5B%220%22%5D%2C%22language%22%3A%5B%220%22%5D%7D'),
                    url().replace('%7B%22language%22%3A%5B%220%22%5D%7D',
                                  '%7B%22language%22%3A%5B%220%22%5D%2C%22private%22%3Atrue%7D'),
                    url(all_language=False), url().replace('www.everand.com','other.example'),
                    url().replace('content_type=podcasts','content_type=books')):
            self.assertFalse(cb._same_search(bad,wanted),bad)

    def test_diagnostics_distinguish_route_mismatch_from_missing_dom_without_raw_data(self):
        wanted = cb._url_parts(url())
        raw = observation(url=url(2),articleCount=40,visibleCards=40,visibleTitles=40,
                          directLinks=40,visibleDirectLinks=38,
                          markers={'searchControl':True,'podcastsControl':True,
                                   'languageControl':False,'consentControl':False,'loadingControl':False})
        diag = cb._probe_diagnostics(raw,wanted)
        self.assertTrue(diag['routeRecognized'])
        self.assertFalse(diag['routeMatches'])
        self.assertFalse(diag['pageMatches'])
        self.assertEqual(diag['visibleCards'],40)
        self.assertEqual(diag['validatedCards'],1)
        self.assertEqual(diag['visibleDirectLinks'],38)
        self.assertTrue(diag['controls']['searchControl'])
        self.assertNotIn('Example title',json.dumps(diag))
        self.assertNotIn('Example-Title',json.dumps(diag))
        unsafe = cb._probe_diagnostics(observation(url='https://private.example?secret=badtoken'),wanted)
        self.assertFalse(unsafe['routeRecognized'])
        self.assertNotIn('badtoken',json.dumps(unsafe))
        page = MagicMock()
        page.end = time.monotonic() + .02
        page.http_status = 200
        page.read.return_value = raw
        result = cb._wait_for_results(page,wanted,time.monotonic())
        self.assertEqual(result[0],'timeout')
        self.assertEqual(page.last_probe['projectedCards'],1)
        self.assertFalse(page.last_probe['pageMatches'])

    def test_runtime_read_diagnostics_keep_only_counts_fixed_error_labels(self):
        page = cb._PageCDP(MagicMock(),time.monotonic()+1)
        with patch.object(page,'command',side_effect=[
            {'result':{'value':observation()}},TimeoutError('private timeout reason'),
            {'exceptionDetails':{'description':'private exception data'}}]):
            self.assertEqual(page.read()['ready'],'complete')
            with self.assertRaises(TimeoutError): page.read()
            with self.assertRaises(cb._CDPError): page.read()
        self.assertEqual(page.diagnostics()['runtimeReads'],{'successful':1,'timeouts':1,'errors':1})
        self.assertEqual(page.diagnostics()['lastReadError'],'runtime-evaluation-error')
        self.assertNotIn('private',json.dumps(page.diagnostics()))

    def test_browser_flags_isolate_session_and_do_not_disable_sandbox(self):
        for visible in (False, True):
            args = cb._browser_args('chrome', '/tmp/fresh-profile', visible)
            self.assertIn('--user-data-dir=/tmp/fresh-profile', args)
            self.assertIn('--remote-debugging-address=127.0.0.1', args)
            self.assertIn('--remote-debugging-port=0', args)
            self.assertEqual('--headless=new' in args, not visible)
            self.assertEqual(args[-1], 'about:blank')
            self.assertNotIn('--no-sandbox', args)
            self.assertFalse(any('remote-allow-origins' in x or 'user-agent' in x for x in args))

    def test_profile_debug_port_validation(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'DevToolsActivePort'
            p.write_text('53123\n/devtools/browser/a2345678-1234-1234-1234-bcdefed12345\n')
            self.assertEqual(cb._port_from_profile(Path(td)), 53123)
            for content in ('abc\n/devtools/browser/a2345678\n', '80\n/devtools/browser/a2345678\n',
                            '65536\n/devtools/browser/a2345678\n', '5000\nhttps://evil.example\n',
                            '5000\n/devtools/page/a2345678\n', '5000\n/devtools/browser/a2345678\nx\n'):
                p.write_text(content)
                self.assertIsNone(cb._port_from_profile(Path(td)))

    def test_debug_endpoint_does_not_follow_remote_ws_or_nonblank_targets(self):
        def response(target):
            remote = MagicMock()
            remote.status = 200
            remote.read.return_value = json.dumps([target]).encode()
            return remote
        target = {'type':'page','url':'about:blank','id':'A23456789',
                  'webSocketDebuggerUrl':'ws://127.0.0.1:5000/devtools/page/A23456789'}
        with patch.object(cb.http.client, 'HTTPConnection') as mock:
            conn = mock.return_value
            conn.getresponse.return_value = response(target)
            self.assertEqual(cb._local_page_socket(5000, .1), target['webSocketDebuggerUrl'])
            mock.assert_called_with('127.0.0.1', 5000, timeout=.1)
            for invalid in ({**target,'url':'https://example.com'},
                            {**target,'type':'browser'},
                            {**target,'webSocketDebuggerUrl':target['webSocketDebuggerUrl'].replace('127.0.0.1','evil.example')},
                            {**target,'webSocketDebuggerUrl':target['webSocketDebuggerUrl'].replace(':5000',':5001')}):
                conn.getresponse.return_value = response(invalid)
                self.assertIsNone(cb._local_page_socket(5000, .1))

    def test_catalogue_projection_disallows_offsite_player_and_ambiguous_ids(self):
        entries = [
            {'title':'A', 'url':'https://www.everand.com/podcast/1/A'},
            {'title':'A & <B>', 'url':'https://www.everand.com/podcast/2/B'},
            {'title':'conflict', 'url':'https://www.everand.com/podcast/1/A2'},
            {'title':'evil', 'url':'https://evil.example/podcast/3/C'},
            {'title':'player', 'url':'https://www.everand.com/listen/podcast/4'},
            {'title':'tracking', 'url':'https://www.everand.com/podcast/5/A?token=x'},
            {'title':'fragment', 'url':'https://www.everand.com/podcast/6/A#x'},
            {'title':'', 'url':'https://www.everand.com/podcast/7/A'},
            {'title':'redirect', 'url':'https://www.everand.com/search?page=2'}]
        cards = cb._project_cards(entries)
        self.assertEqual(len(cards), 1)
        markup = cb._safe_html(cards)
        self.assertIn(b'A &amp; &lt;B&gt;', markup)
        self.assertNotIn(b'evil', markup)
        self.assertEqual(markup.count(b'<article'), 1)

    def test_loading_shell_no_results_and_redirect_distinguished(self):
        wanted = cb._url_parts(url())
        self.assertEqual(cb._state(observation(),wanted)[0], 'success')
        self.assertEqual(cb._state(observation(url=url(query='science vs')),wanted)[0], 'success')
        self.assertEqual(cb._state(observation(url=url(2)),wanted)[0], 'pending')
        self.assertEqual(cb._state(observation(url=url(all_language=False)),wanted)[0], 'pending')
        self.assertEqual(cb._state(observation(cards=[], visibleCards=0, paginationText='',ready='loading'),wanted)[0], 'pending')
        self.assertEqual(cb._state(observation(cards=[], visibleCards=1, paginationText='', empty=True),wanted)[0], 'pending')
        self.assertEqual(cb._state(observation(cards=[], visibleCards=0, paginationText='0 results', empty=True),wanted),
                         ('empty',[], '0 results', 0, False))
        self.assertEqual(cb._state(observation(cards=[], visibleCards=0, paginationText='',challenge=True),wanted)[0], 'challenge')
        self.assertEqual(cb._state(observation(url='https://www.everand.com/login',challenge=True),wanted)[0], 'challenge')

    def test_pagination_status_from_range_and_visible_next_control(self):
        wanted = cb._url_parts(url())
        self.assertEqual(cb._state(observation(),wanted)[2:],
                         ('1 - 40 of 17,909 results for "science vs"',17909,True))
        self.assertEqual(cb._state(observation(paginationText='',nextEnabled=False),wanted)[2:], ('',None,False))
        self.assertEqual(cb._state(observation(nextEnabled=False),wanted)[4], None) # conflicting evidence
        self.assertEqual(cb._pagination('17,909 results',1), ('17,909 results',17909,None))
        self.assertEqual(cb._pagination('not a count',1), ('',None,None))
        self.assertEqual(cb._pagination(', results',1), ('',None,None))
        self.assertEqual(cb._pagination('81 - 80 of 50 results',3), ('',None,None))
        self.assertEqual(cb._pagination('41 - 60 of 60 results',2), ('41 - 60 of 60 results',60,False))

    def test_browser_diagnostics_and_retry_only_before_navigation(self):
        with patch.object(cb, '_browser_paths', return_value=[]):
            self.assertEqual(cb.render_public_catalogue(url())['status'], 'no-browser')
        failure = cb._result('browser-error', time.monotonic(), 'start error')
        challenge = cb._result('challenge', time.monotonic(), 'access blocked', http_status=403)
        with patch.object(cb, '_browser_paths', return_value=['chrome','edge','chromium']), \
                patch.object(cb, '_attempt', side_effect=[(failure,False),(challenge,True)]) as attempt:
            result = cb.render_public_catalogue(url())
            self.assertEqual(result['status'],'challenge')
            self.assertEqual(result['httpStatus'],403)
            self.assertEqual(attempt.call_count,2) # no third attempt after an access challenge
        with patch.object(cb,'_browser_paths', return_value=['chrome']), \
                patch.object(cb,'_attempt',side_effect=OSError('mock exception')):
            self.assertEqual(cb.render_public_catalogue(url())['status'], 'browser-error')
            # Verify semaphore is still released on cleanup failure.
        with patch.object(cb,'_browser_paths',return_value=[]):
            self.assertEqual(cb.render_public_catalogue(url())['status'],'no-browser')

    def test_owned_browser_process_cleanup_on_start_failure(self):
        proc = MagicMock()
        proc.poll.return_value = 1
        with patch.object(cb.subprocess, 'Popen', return_value=proc), \
                patch.object(cb, '_stop_browser') as stop:
            result, navigated = cb._attempt('chrome',url(),cb._url_parts(url()),
                                            time.monotonic(),time.monotonic()+.1,False)
        self.assertEqual(result['status'],'browser-error')
        self.assertFalse(navigated)
        stop.assert_called_once_with(proc)

    def test_cdp_only_keeps_exact_public_document_status(self):
        ws = MagicMock()
        page = cb._PageCDP(ws,time.monotonic()+1)
        page.document_url = cb._url_parts(url())
        def evt(u,kind,status):
            return {'method':'Network.responseReceived','params':{'type':kind,
                    'response':{'url':u,'status':status,'headers':{'Set-Cookie':'not retained'}}}}
        ws.recv.side_effect = [json.dumps(evt(url(2),'Document',403)),
                               json.dumps(evt('https://example.com/other','Document',403)),
                               json.dumps(evt(url(),'XHR',403)),
                               json.dumps(evt(url(),'Document',200)),
                               json.dumps({'id':1,'result':{'frameId':'one'}})]
        self.assertEqual(page.command('Page.navigate',{'url':url()}),{'frameId':'one'})
        self.assertEqual(page.http_status,200)
        self.assertEqual(page.document_url,cb._url_parts(url()))
        self.assertNotIn('not retained',repr(page.__dict__))
        page._event(evt(url(),'XHR',500))
        self.assertEqual(page.http_status,200)

    def test_observed_client_challenge_page_is_not_empty_or_retried(self):
        # Actual hosted Windows public document returned HTTP 200 with this
        # title and no cards. The fixed script recognizes it conservatively
        # only when its public result-card projection is empty.
        script = cb._VISIBLE_SEARCH
        self.assertIn('|client challenge|',script)
        self.assertIn('challenge:!cards.length && (challengeTitle||challengeLine||challengeControl)',script)
        raw = observation(cards=[], visibleCards=0, articleCount=0, paginationText='', challenge=True)
        self.assertEqual(cb._state(raw,cb._url_parts(url()))[0], 'challenge')
        self.assertFalse(cb._probe_diagnostics(raw,cb._url_parts(url()))['emptyMarker'])

    def test_visible_script_has_no_hidden_state_or_network_requests(self):
        script = cb._VISIBLE_SEARCH
        for required in ('article[data-e2e="cell"]','innerText','getBoundingClientRect','nav[aria-label="Pagination"]',
                         'a[href]','span.visually_hidden','getAttribute(\'aria-label\')'):
            self.assertIn(required,script)
        for denied in ('fetch(', 'XMLHttpRequest', 'localStorage', 'sessionStorage',
                       'document.cookie','__NEXT_DATA__','outerHTML','window.__'):
            self.assertNotIn(denied,script)


if __name__ == '__main__':
    unittest.main()
