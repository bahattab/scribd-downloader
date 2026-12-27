"""Verify ordered image PDF acquisition, strict public URL boundaries and queue integrity."""
from __future__ import annotations
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pypdf import PdfReader
from documents import Unavailable
from manager import TransferManager
from remote_images import acquire_image_pdf,normalize_image_urls
from media_live import wait_jobs
from clipboard_links import supported_clipboard_links

URLS=['https://publisher.org/public/page1.png','https://publisher.org/public/page2.jpg']

def make_image(fmt,color,size):
    with Image.new('RGB',size,color) as img:
        f=io.BytesIO();img.save(f,format=fmt);return f.getvalue()

def verify_order(payload):
    reader=PdfReader(io.BytesIO(payload))
    assert len(reader.pages)==2
    first,second=[p.images[0].image for p in reader.pages]
    assert first.size==(64,48) and second.size==(48,64)
    r,g,b=first.getpixel((2,2));assert r>220 and g<30 and b<30
    r,g,b=second.getpixel((2,2));assert b>220 and g<30 and r<30
    return len(reader.pages)

def fake_transport(url,check,progress,rate,**kwargs):
    check()
    idx=URLS.index(url)
    payload=make_image('PNG' if idx==0 else 'JPEG','red' if idx==0 else 'blue',(64,48) if idx==0 else (48,64))
    assert kwargs['url_validator'](url)==url
    progress(len(payload),len(payload),0)
    return payload,'image/png' if idx==0 else 'image/jpeg','',url

class RemoteImagesTests(unittest.TestCase):
    def test_order_and_progress(self):
        progress=[]
        result=acquire_image_pdf(URLS,lambda:None,lambda *p:progress.append(p),transport=fake_transport)
        self.assertEqual(verify_order(result),2)
        self.assertEqual([p[0] for p in progress],[0,1,1,2])

    def test_invalid_sources_and_counts(self):
        for url in ['https://www.scribd.com/preview/001.png','https://imgv2-1-f.scribdassets.com/x.jpg','https://cdn.slideshare.net/x.jpg','https://www.everand.com/page.png','https://publisher.org/preview/x.png','https://publisher.org/x.png?token=abc','http://publisher.org/1.png','https://127.0.0.1/1.png','https://thing.local/x.png','https://publisher.org/a.pdf']:
            with self.subTest(url=url),self.assertRaises(ValueError):normalize_image_urls([url])
        for urls,count in [(URLS,3),(URLS,True),([URLS[0]]*2,None),([],None)]:
            with self.assertRaises(ValueError):normalize_image_urls(urls,count)

    def test_wrong_mime_or_missing_page(self):
        for payload,mime,final in [(b'bad','image/jpeg',URLS[1]),(b'<html>challenge</html>','text/html',URLS[1]),(b'bad','image/jpeg','https://scribdassets.com/x.jpg')]:
            def broken(url,*args,**kwargs):
                return fake_transport(url,*args,**kwargs) if url==URLS[0] else (payload,mime,'',final)
            with self.assertRaisesRegex(Unavailable,'Image page 2 of 2'):
                acquire_image_pdf(URLS,lambda:None,lambda *p:None,transport=broken)

    def test_queue_all_or_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);dest=root/'out';dest.mkdir()
            m=TransferManager(root/'state',default_folder=dest)
            try:
                with self.assertRaises(ValueError):m.add_image_urls(URLS,'Test',str(dest),False)
                def good(urls,check,progress,rate):return acquire_image_pdf(urls,check,progress,rate,transport=fake_transport)
                with patch('manager.acquire_image_pdf',side_effect=good):
                    ids=m.add_image_urls(URLS,'Complete',str(dest),True,expected=2)['ids']
                    result=wait_jobs(m,ids,10)[0];self.assertEqual(result['status'],'Completed',result['message'])
                    self.assertEqual(verify_order(Path(result['outputs'][0]['path']).read_bytes()),2)
                    self.assertEqual(m.add_image_urls(URLS,'Duplicate',str(dest),True)['duplicates'],1)
                with patch('manager.acquire_image_pdf',side_effect=Unavailable('Image page 2 of 2 unavailable')):
                    ids=m.add_image_urls(list(reversed(URLS)),'Incomplete',str(dest),True,expected=2)['ids']
                    result=wait_jobs(m,ids,10)[0]
                    self.assertEqual(result['status'],'Unavailable');self.assertEqual(result['outputs'],[])
                    self.assertFalse((dest/'Incomplete.pdf').exists())
            finally:m.close()

    def test_clipboard_routing(self):
        entries=supported_clipboard_links(URLS+['https://www.scribd.com/presentation/123/Title','https://imgv2-1-f.scribdassets.com/a.png'])
        self.assertEqual([e['kind'] for e in entries],['image','image','document'])
