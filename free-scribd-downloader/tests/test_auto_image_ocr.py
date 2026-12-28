"""Real local OCR + production queue using original, fixture HTML and image bytes."""
from __future__ import annotations
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pypdf import PdfReader
from docx import Document
from manager import TransferManager
from documents import Unavailable
from image_discovery import discover_image_pages
from remote_images import acquire_image_ocr
from ocr_pipeline import ocr_available
from media_live import wait_jobs

FIXTURES=Path(__file__).resolve().parent/'fixtures'
SOURCE='https://publisher.org/ocr-index.html'
PAGES=['https://publisher.org/ocr-page-001.png','https://publisher.org/ocr-page-002.png']

def fixture_transport(url,check,progress,rate,**kwargs):
    check()
    if 'url_validator' in kwargs:kwargs['url_validator'](url)
    filename=url.split('/')[-1]
    file=FIXTURES/filename
    if not file.is_file():raise Unavailable('Fixture page missing.')
    return file.read_bytes(), 'text/html' if filename.endswith('.html') else 'image/png',filename,url

class AutoOcrTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name);self.dest=root/'out';self.dest.mkdir()
        self.manager=TransferManager(root/'data',default_folder=self.dest)
    def tearDown(self):
        self.manager.close();self.tmp.cleanup()
    def test_auto_queue_permission_dedup_and_validation(self):
        m=self.manager
        with self.assertRaises(ValueError):m.add([SOURCE],['pdf'],'OCR',str(self.dest),False,image_ocr='eng')
        with self.assertRaises(ValueError):m.add([SOURCE],['pdf'],'OCR',str(self.dest),True,image_ocr='invalid')
        with self.assertRaises(ValueError):m.add([SOURCE],['pdf'],'OCR',str(self.dest),True,official=True,image_ocr='eng')
        a=m.add([SOURCE],['pdf'],'OCR',str(self.dest),True,True,image_ocr='eng')
        self.assertEqual(len(a['ids']),1)
        self.assertEqual(m.add([SOURCE],['pdf'],'OCR',str(self.dest),True,True,image_ocr='eng')['duplicates'],1)
        self.assertEqual(len(m.add([SOURCE],['pdf'],'OCR',str(self.dest),True,True,image_ocr='ara')['ids']),1)
        self.assertEqual(len(m.add([SOURCE],['pdf'],'OCR',str(self.dest),True,True)['ids']),1)
        m.add_image_urls(PAGES,'Manual',str(self.dest),True,True,2)
        self.assertEqual(len(m.add_image_urls(PAGES,'Manual OCR',str(self.dest),True,True,2,'eng',['pdf','txt'])['ids']),1)
    def test_incomplete_discovery_no_files(self):
        with patch('manager.discover_image_pages',side_effect=Unavailable('Image index incomplete')):
            ids=self.manager.add([SOURCE],['pdf','docx','txt'],'OCR',str(self.dest),True,image_ocr='eng')['ids']
            job=wait_jobs(self.manager,ids,10)[0]
            self.assertEqual(job['status'],'Unavailable')
            self.assertEqual(job['outputs'],[]);self.assertEqual(list(self.dest.iterdir()),[])
    @unittest.skipUnless(ocr_available('eng'),'Local English OCR runtime unavailable')
    def test_auto_production_queue_recognizes_real_pixels(self):
        def discover(source,check):return discover_image_pages(source,check,transport=fixture_transport)
        def acquire(urls,check,progress,rate,language):return acquire_image_ocr(urls,check,progress,rate,language,transport=fixture_transport)
        lang='eng+ara' if ocr_available('eng+ara') else 'eng'
        with patch('manager.discover_image_pages',side_effect=discover),patch('manager.acquire_image_ocr',side_effect=acquire):
            ids=self.manager.add([SOURCE],['pdf','docx','txt'],'OCR QA',str(self.dest),True,image_ocr=lang)['ids']
            job=wait_jobs(self.manager,ids,40)[0]
        self.assertEqual(job['status'],'Completed',job['message'])
        self.assertEqual(job['imageUrls'],PAGES)
        self.assertEqual(job['expectedPages'],2);self.assertTrue(job['imageCountVerified'])
        self.assertEqual(job['ocrEvidence']['recognizedPages'],2)
        files={x['format']:Path(x['path']) for x in job['outputs']}
        pdf=PdfReader(files['pdf']);self.assertEqual(len(pdf.pages),2)
        self.assertIn('PUBLIC PAGE ONE 8427',pdf.pages[0].extract_text())
        self.assertIn('PUBLIC PAGE TWO 9513',pdf.pages[1].extract_text())
        txt=files['txt'].read_text(encoding='utf-8-sig')
        doc='\n'.join(p.text for p in Document(files['docx']).paragraphs)
        for phrase in ('PUBLIC PAGE ONE 8427','PUBLIC PAGE TWO 9513'):
            self.assertIn(phrase,txt);self.assertIn(phrase,doc)
        if lang=='eng+ara':
            self.assertIn('جامعة الملك عبد العزيز',txt);self.assertIn('جامعة الملك عبد العزيز',doc)
    @unittest.skipUnless(ocr_available('eng'),'Local English OCR runtime unavailable')
    def test_image_failure_does_not_save_ocr_pdf(self):
        def discover(source,check):return {**discover_image_pages(source,check,transport=fixture_transport),'urls':[PAGES[0],'https://publisher.org/ocr-missing-page.png']}
        def acquire(urls,check,progress,rate,language):return acquire_image_ocr(urls,check,progress,rate,language,transport=fixture_transport)
        with patch('manager.discover_image_pages',side_effect=discover),patch('manager.acquire_image_ocr',side_effect=acquire):
            ids=self.manager.add([SOURCE],['pdf','txt'],'OCR',str(self.dest),True,image_ocr='eng')['ids']
            job=wait_jobs(self.manager,ids,30)[0]
        self.assertEqual(job['status'],'Unavailable');self.assertEqual(job['outputs'],[])
        self.assertEqual(list(self.dest.iterdir()),[])
