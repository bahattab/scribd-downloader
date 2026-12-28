import io, json, os, sys, unittest, tempfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pypdf import PdfReader
from catalogue_browser import _browser_paths
from documents import Unavailable
from legacy_viewer import acquire_viewer_export, _render_normal_print, verify_anonymous_original, observe_public_viewer
from manager import fixture_pdf, TransferManager
from legacy_page_merge import reassemble_printed_pages

URL='https://www.scribd.com/document/493650750/Research-Process'
DOWNLOAD='https://www.scribd.com/download/493650750'
CHECK=lambda:None
PROGRESS=lambda *_:None

OWNED_HTML='<html><head><style>@page{size:A4;margin:10mm}body{margin:0}.outer_page{break-after:page;padding:10mm}.outer_page:last-child{break-after:auto}</style></head><body><section class="outer_page">Original page one research content</section><section class="outer_page">Original page two study content</section></body></html>'


def visible_viewer_fixture_report(report=None):
    """Actual visible Chrome printing of original, authorized local test HTML."""
    info={} if report is None else report
    info.update(ok=False,fixtureSource='project-owned original HTML',platformCaptureVerified=False,
                pages=0,orderedTextVerified=False,browserMode='visible-chrome',
                visibleWindowObserved=None)
    if os.name!='nt':raise RuntimeError('The native visible Chrome fixture requires Windows.')
    url='data:text/html,'+quote(OWNED_HTML)
    def validate(actual):
        if actual!=url:raise ValueError('The local original fixture URL changed.')
        return actual
    pdf=reassemble_printed_pages(_render_normal_print(url,2,CHECK,validate,evidence=info),CHECK)
    pages=PdfReader(io.BytesIO(pdf)).pages
    info['pages']=len(pages)
    info['orderedTextVerified']=(len(pages)==2 and
        'Original page one' in pages[0].extract_text() and
        'Original page two' in pages[1].extract_text())
    info['ok']=(info['orderedTextVerified'] and info['visibleWindowObserved'] is True and
                info['browserMode']=='visible-chrome')
    return info


class LegacyViewerTest(unittest.TestCase):
    def test_print_first_then_compare(self):
        from legacy_viewer import compare_after_conversion
        pdf=fixture_pdf()
        with patch('legacy_viewer.verify_anonymous_original') as original:
            data,kind,_,proof=acquire_viewer_export(URL,CHECK,PROGRESS,renderer=Mock(return_value=pdf))
            original.assert_not_called()
            self.assertFalse(proof['matchedTextOrder'])
            original.return_value=(URL,pdf,'Test',DOWNLOAD)
            self.assertIn('matches',compare_after_conversion(URL,data,CHECK,0))
            original.side_effect=Unavailable('no original')
            self.assertIn('unavailable',compare_after_conversion(URL,data,CHECK,0))
    def test_restricted_viewer_stops(self):
        with self.assertRaises(Unavailable):
            acquire_viewer_export(URL,CHECK,PROGRESS,renderer=Mock(side_effect=Unavailable('Restricted')))
    def test_actual_normal_browser_print(self):
        browsers=[os.environ['FSD_TEST_CHROMIUM']] if os.environ.get('FSD_TEST_CHROMIUM') else _browser_paths()
        if not browsers:self.skipTest('No browser installed for actual normal print.')
        url='data:text/html,'+quote(OWNED_HTML)
        pdf=reassemble_printed_pages(_render_normal_print(url,2,CHECK,lambda actual:self.assertEqual(actual,url),browsers=browsers,visible=False),CHECK)
        pages=PdfReader(io.BytesIO(pdf)).pages
        self.assertEqual(len(pages),2)
        self.assertIn('Original page one',pages[0].extract_text())
        self.assertIn('Original page two',pages[1].extract_text())
    @unittest.skipUnless(os.name=='nt','Requires native Windows desktop.')
    def test_actual_visible_chrome_print(self):
        report=visible_viewer_fixture_report()
        self.assertTrue(report['ok'],report)
        self.assertTrue(report['visibleWindowObserved'])
        self.assertEqual(report['pages'],2)
        self.assertFalse(report['platformCaptureVerified'])

    def test_visible_mode_never_navigates_without_native_window(self):
        report={}
        proc=Mock(pid=12345)
        proc.poll.side_effect=[None,0]
        with patch('legacy_viewer.os',SimpleNamespace(name='nt')), \
             patch('legacy_viewer._chrome_paths',return_value=['chrome.exe']), \
             patch('legacy_viewer._start_owned_browser',return_value=proc) as start, \
             patch('legacy_viewer._release_owned_browser') as release, \
             patch('legacy_viewer._native_visible_browser_window',return_value=False), \
             patch('legacy_viewer._port_from_profile',return_value=9222), \
             patch('legacy_viewer._local_page_socket',return_value='ws://127.0.0.1:9222/devtools/page/test'), \
             patch('legacy_viewer.connect') as connect:
            with self.assertRaisesRegex(Unavailable,'No native visible Chrome'):
                _render_normal_print(URL,1,CHECK,lambda u:u,evidence=report)
            connect.assert_not_called()
            start.assert_called_once()
            release.assert_called_once_with(proc)
            self.assertFalse(any('--headless' in flag for flag in start.call_args.args[0]))
        self.assertFalse(report['visibleWindowObserved'])
        self.assertFalse(report['ordinaryNavigationAttempted'])

    def test_observation_accepts_only_ordinary_public_document_routes(self):
        for url in ['https://www.scribd.com/embeds/493650750/content',
                    'https://www.slideshare.net/slideshow/presentation/123?preview=1',
                    'https://www.everand.com/book/123/test','https://example.org/document/123']:
            with patch('legacy_viewer._ordinary_viewer_page') as launch:
                with self.assertRaises(ValueError):observe_public_viewer(url)
                launch.assert_not_called()

    def test_queue_multimode_selection(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);m=TransferManager(root/'state',default_folder=root)
            try:
                ids=m.add([URL],['pdf'],'',str(root),True,True,legacy_viewer=True)['ids']
                self.assertEqual(m.jobs[0]['sourceType'],'legacy_viewer')
                combined=m.add([URL],['pdf'],'',str(root),True,True,official=True,legacy_viewer=True)['ids']
                self.assertEqual(len(combined),1)
                self.assertEqual(m.jobs[-1]['acquisitionModes'],['legacy_viewer','official'])
                self.assertEqual(len(ids),1)
            finally:m.close()


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--visible-fixture-report':
        report={}
        path=Path(sys.argv[2]);path.parent.mkdir(parents=True,exist_ok=True)
        try:
            visible_viewer_fixture_report(report)
        except Exception as exc:
            report.update(ok=False,error=type(exc).__name__,reason=str(exc)[:250])
        path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(report,indent=2))
        raise SystemExit(0 if report.get('ok') is True else 1)
    unittest.main()

