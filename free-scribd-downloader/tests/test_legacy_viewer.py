import io, os, unittest, tempfile
from pathlib import Path
from urllib.parse import quote
from unittest.mock import Mock
from pypdf import PdfReader
from catalogue_browser import _browser_paths
from documents import Unavailable
from legacy_viewer import acquire_viewer_export, _render_normal_print, verify_anonymous_original
from manager import fixture_pdf, TransferManager

URL='https://www.scribd.com/document/493650750/Research-Process'
DOWNLOAD='https://www.scribd.com/download/493650750'
CHECK=lambda:None
PROGRESS=lambda *_:None

class LegacyViewerTest(unittest.TestCase):
    def test_no_download_link_never_renders(self):
        for html in [b'<button>Upload to download</button>',b'<a hidden href="/download/493650750">Download</a>',b'<a href="/download/123">Download</a>']:
            render=Mock()
            def transport(url,*args,**kwargs):
                self.assertEqual(url,URL)
                return html,'text/html','',URL
            with self.assertRaises(Unavailable):acquire_viewer_export(URL,CHECK,PROGRESS,transport=transport,renderer=render)
            render.assert_not_called()
    def test_same_id_and_verification(self):
        pdf=fixture_pdf();seen=[]
        def transport(url,*args,**kwargs):
            seen.append(url);kwargs['url_validator'](url)
            if url==URL:return b'<title>Original test document</title><a href="/download/493650750">Download PDF</a>','text/html','',url
            return pdf,'application/pdf','file.pdf',url
        data,kind,_,proof=acquire_viewer_export(URL,CHECK,PROGRESS,transport=transport,renderer=lambda *_:pdf)
        self.assertEqual(data,pdf);self.assertEqual(kind,'pdf');self.assertEqual(proof['pages'],1)
        self.assertEqual(seen,[URL,DOWNLOAD]);self.assertTrue(proof['matchedTextOrder'])
        with self.assertRaises(Unavailable):acquire_viewer_export(URL,CHECK,PROGRESS,transport=transport,renderer=lambda *_:pdf.replace(b'Original sample content',b'Different sample text  '))
    def test_actual_normal_browser_print(self):
        browsers=[os.environ['FSD_TEST_CHROMIUM']] if os.environ.get('FSD_TEST_CHROMIUM') else _browser_paths()
        if not browsers:self.skipTest('No browser installed for actual normal print.')
        html='''<html><head><style>@page{size:A4;margin:10mm}body{margin:0}.outer_page{break-after:page;padding:10mm}.outer_page:last-child{break-after:auto}</style></head><body><section class="outer_page">Original page one research content</section><section class="outer_page">Original page two study content</section></body></html>'''
        url='data:text/html,'+quote(html)
        pdf=_render_normal_print(url,2,CHECK,lambda actual:self.assertEqual(actual,url),browsers=browsers)
        pages=PdfReader(io.BytesIO(pdf)).pages
        self.assertEqual(len(pages),2)
        self.assertIn('Original page one',pages[0].extract_text())
        self.assertIn('Original page two',pages[1].extract_text())
    def test_queue_mode_exclusive(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);m=TransferManager(root/'state',default_folder=root)
            try:
                ids=m.add([URL],['pdf'],'',str(root),True,True,legacy_viewer=True)['ids']
                self.assertEqual(m.jobs[0]['sourceType'],'legacy_viewer')
                with self.assertRaises(ValueError):m.add([URL],['pdf'],'',str(root),True,True,official=True,legacy_viewer=True)
                self.assertEqual(len(ids),1)
            finally:m.close()
