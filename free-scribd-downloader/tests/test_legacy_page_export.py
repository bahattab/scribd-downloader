"""Regression for the v0.5 local page-merge port and automatic queue fallback.

All payloads are original test fixtures. No restricted viewer, browser session,
or real publisher data is acquired.
"""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pypdf import PdfReader, PdfWriter
from docx import Document
from documents import acquire, NoPublicDownloadLink, Unavailable, Interrupted
from image_discovery import image_manifest_from_response
from legacy_page_merge import merge_spooled_pages
from manager import TransferManager
from ocr_pipeline import ocr_available
from remote_images import acquire_image_ocr
from media_live import wait_jobs

PLATFORMS=['https://www.scribd.com/document/42/Original-QA',
           'https://www.slideshare.net/slideshow/Original-QA/43']
PAGES=['https://publisher.org/ocr-page-001.png','https://publisher.org/ocr-page-002.png']
FIXTURES=Path(__file__).resolve().parent/'fixtures'

def html(extra='',omit=False):
    return ('<!doctype html><html><head><title>Original test document</title></head><body>'+extra+
        '<main data-page-count="2"><a download href="'+PAGES[1]+'">Download page 2</a>'+
        ('' if omit else '<a download href="'+PAGES[0]+'">Download page 1</a>')+
        '<img src="https://img.scribdassets.com/preview.png" alt="Preview"></main></body></html>').encode()

def blank_pdf(count=1):
    out=io.BytesIO()
    with PdfWriter() as writer:
        for k in range(count):writer.add_blank_page(width=100+k,height=200+k)
        writer.write(out)
    return out.getvalue()

class LegacyPageExportTests(unittest.TestCase):
    def test_old_merge_single_page_validation_and_cancellation(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            files=[p/'a.pdf',p/'b.pdf']
            for f in files:f.write_bytes(blank_pdf())
            self.assertEqual(len(PdfReader(io.BytesIO(merge_spooled_pages(files,2,lambda:None))).pages),2)
            with self.assertRaises(Unavailable):merge_spooled_pages(files[:1],2,lambda:None)
            files[1].write_bytes(blank_pdf(2))
            with self.assertRaises(Unavailable):merge_spooled_pages(files,2,lambda:None)
            def cancel():raise Interrupted()
            with self.assertRaises(Interrupted):merge_spooled_pages(files,2,cancel)
    def test_no_speculative_fetch_and_missing_pages(self):
        for source in PLATFORMS:
            for data in (html(omit=True),html('<button>Upload to download</button>'),
                         html('<h1>Client Challenge</h1>'),html('<button>Upload <span>to download</span></button>')):
                calls=[]
                def transport(url,*args,**kwargs):
                    calls.append(url)
                    return data,'text/html','',url
                with self.assertRaises(NoPublicDownloadLink) as err:
                    acquire(source,lambda:None,lambda *_:None,transport=transport)
                self.assertEqual(calls,[source])
                with self.assertRaises(Unavailable):
                    image_manifest_from_response(source,err.exception.final,err.exception.html,err.exception.mime,lambda:None)
    def test_standalone_publisher_index_same_response(self):
        source='https://publisher.org/index.html'
        calls=[]
        def transport(url,*args,**kwargs):
            calls.append(url)
            return html(),'text/html','',url
        with self.assertRaises(NoPublicDownloadLink) as err:
            acquire(source,lambda:None,lambda *_:None,transport=transport)
        spec=image_manifest_from_response(source,err.exception.final,err.exception.html,err.exception.mime,lambda:None)
        self.assertEqual(spec['urls'],PAGES)
        self.assertEqual(calls,[source])
    def test_public_whole_file_still_first(self):
        source=PLATFORMS[0];file='https://publisher.org/whole.pdf';calls=[]
        body=html('<a download href="'+file+'">Download original PDF</a>')
        def transport(url,*args,**kwargs):
            calls.append(url)
            return (body,'text/html','',url) if url==source else (blank_pdf(3),'application/pdf','whole.pdf',url)
        data,kind,title=acquire(source,lambda:None,lambda *_:None,transport=transport)
        self.assertEqual((kind,len(PdfReader(io.BytesIO(data)).pages)),('pdf',3))
        self.assertEqual(calls,[source,file])
    @unittest.skipUnless(ocr_available('eng+ara'),'Local English and Arabic OCR required')
    def test_actual_ocr_and_bulk_queue_for_both_platforms(self):
        calls=[]
        def transport(url,check,progress,rate,**kw):
            calls.append(url)
            if url in PLATFORMS:
                return html(),'text/html','',url
            kw['url_validator'](url)
            return (FIXTURES/url.rsplit('/',1)[1]).read_bytes(),'image/png','',url
        def acquirer(url,check,progress,rate):return acquire(url,check,progress,rate,transport=transport)
        def page_acquirer(urls,check,progress,rate,lang):
            return acquire_image_ocr(urls,check,progress,rate,lang,transport=transport)
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);dest=p/'out';dest.mkdir()
            m=TransferManager(p/'state',acquirer=acquirer,default_folder=dest)
            try:
                with patch('manager.acquire_image_ocr',side_effect=page_acquirer):
                    ids=m.add(PLATFORMS,['pdf','docx','txt'],'Legacy QA',str(dest),True)['ids']
                    jobs=wait_jobs(m,ids,90)
                self.assertEqual(len(jobs),2)
                for job in jobs:
                    self.assertEqual(job['status'],'Completed',job['message'])
                    self.assertEqual(job['acquisitionMethod'],'legacy-public-pages')
                    self.assertEqual(job['imageUrls'],PAGES)
                    self.assertTrue(job['imageCountVerified'])
                    self.assertEqual(job['ocrEvidence']['recognizedPages'],2)
                    outputs={x['format']:Path(x['path']) for x in job['outputs']}
                    r=PdfReader(outputs['pdf'])
                    self.assertEqual(len(r.pages),2)
                    self.assertIn('PUBLIC PAGE ONE 8427',r.pages[0].extract_text())
                    self.assertIn('PUBLIC PAGE TWO 9513',r.pages[1].extract_text())
                    self.assertIn('جامعة الملك عبد العزيز',outputs['txt'].read_text(encoding='utf-8-sig'))
                    self.assertIn('PUBLIC PAGE ONE 8427','\n'.join(p.text for p in Document(outputs['docx']).paragraphs))
                for source in PLATFORMS:self.assertEqual(calls.count(source),1)
                for page in PAGES:self.assertEqual(calls.count(page),2)
            finally:m.close()
    def test_http_denial_never_runs_fallback(self):
        def reject(*args):raise Unavailable('Source unavailable or access restricted (HTTP 403).')
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);dest=p/'out';dest.mkdir()
            m=TransferManager(p/'state',acquirer=reject,default_folder=dest)
            try:
                with patch('manager.acquire_image_ocr') as fallback:
                    ids=m.add([PLATFORMS[0]],['pdf'],'QA',str(dest),True)['ids']
                    j=wait_jobs(m,ids,10)[0]
                    fallback.assert_not_called()
                self.assertEqual(j['status'],'Unavailable')
                self.assertFalse(list(dest.iterdir()))
            finally:m.close()

if __name__=='__main__':unittest.main()


class ReassembledBrowserPDFTest(unittest.TestCase):
    def test_order_and_geometry(self):
        from legacy_page_merge import reassemble_printed_pages
        pdf=blank_pdf(3);merged=reassemble_printed_pages(pdf,lambda:None)
        original=PdfReader(io.BytesIO(pdf))
        result=PdfReader(io.BytesIO(merged))
        self.assertEqual([list(p.mediabox) for p in original.pages],[list(p.mediabox) for p in result.pages])
        self.assertEqual(reassemble_printed_pages(blank_pdf(),lambda:None),blank_pdf())
