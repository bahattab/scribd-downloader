import sys, unittest, tempfile, threading, time, json, io
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from documents import *
from manager import TransferManager,fixture_pdf
from app import make_server

class DocumentsTests(unittest.TestCase):
    def test_url_safe(self):
        self.assertEqual(checked_url('https://www.scribd.com/document/123/book#foo'),'https://www.scribd.com/document/123/book')
        for url in ['http://scribd.com/document/1','https://127.0.0.1/test.pdf','https://a:b@www.scribd.com/document/2','https://www.scribd.com/embeds/123/content','https://www.scribd.com:88/document/2']:
            with self.subTest(url=url),self.assertRaises(ValueError):checked_url(url)
    def test_pdf_text_docx(self):
        from docx import Document
        pdf=fixture_pdf();self.assertEqual(identify(pdf),'pdf');txt=convert(pdf,'pdf','txt',lambda:None);self.assertIn('Original sample content',txt.decode('utf-8-sig'));docx=convert(pdf,'pdf','docx',lambda:None);self.assertEqual(identify(docx),'docx');self.assertIn('Original sample content',' '.join(p.text for p in Document(io.BytesIO(docx)).paragraphs));self.assertIs(convert(pdf,'pdf','pdf',lambda:None),pdf)
    def test_public_links(self):
        def transport(url,*args):
            if 'document' in url:return b'<title>Example</title><a href="/preview.pdf">Preview</a><a download href="https://docs.example.org/example.pdf">Download</a>','text/html',None,url
            return fixture_pdf(),'application/pdf','example.pdf',url
        data,kind,title=acquire('https://www.scribd.com/document/123/test',lambda:None,lambda *x:None,transport=transport);self.assertEqual(kind,'pdf');self.assertEqual(title,'example')
        with self.assertRaises(Unavailable):acquire('https://www.scribd.com/document/123/test',lambda:None,lambda *x:None,transport=lambda url,*a:(b'<a href="/preview.pdf">Preview</a>','text/html',None,url))
    def test_presentation_and_slideshare_explicit_external_mime(self):
        self.assertEqual(checked_url('https://www.scribd.com/presentation/123/Example'),'https://www.scribd.com/presentation/123/Example')
        source='https://www.slideshare.net/slideshow/example/123'
        ext='https://publisher.org/download/abc'
        def transport(url,*args):
            if url==source:return b'<a type="application/pdf" href="https://publisher.org/download/abc">Download</a>','text/html',None,url
            self.assertEqual(url,ext)
            return fixture_pdf(),'application/pdf','original.pdf',url
        self.assertEqual(acquire(source,lambda:None,lambda *a:None,transport=transport)[1],'pdf')
        def blocked_transport(url,*args):
            if url==source:return b'<a download href="https://publisher.org/document.pdf">Download</a>','text/html',None,url
            return fixture_pdf(),'application/pdf','original.pdf','https://cdn.slideshare.net/preview.pdf'
        with self.assertRaises(Unavailable):acquire(source,lambda:None,lambda *a:None,transport=blocked_transport)

    def test_localized_scribd_urls(self):
        self.assertEqual(checked_url('https://ar.scribd.com/document/123/test'),'https://ar.scribd.com/document/123/test')
        for path in ('/embeds/1/content.pdf','/preview/123/file.pdf','/login','/api/document/1.pdf'):
            with self.subTest(path=path),self.assertRaises(ValueError):checked_url('https://ar.scribd.com'+path)
    def test_extensionless_public_download(self):
        source='https://www.scribd.com/document/123/test'
        urls=[]
        def transport(url,*args):
            urls.append(url)
            if url==source:return (b'<a type="application/pdf" href="https://files.example.org/open/abc" aria-label="Download"></a>', 'text/html',None,url)
            return fixture_pdf(),'application/pdf','sample.pdf',url
        result=acquire(source,lambda:None,lambda *a:None,transport=transport)
        self.assertEqual(result[1:],('pdf','sample'))
        self.assertEqual(urls,[source,'https://files.example.org/open/abc'])
    def test_visible_control_does_not_guess_route(self):
        source='https://www.scribd.com/document/123/test'
        for html in [b'<button>Download</button>',b'<script>const file="https://example.org/file.pdf"</script>',b'<div hidden><a download href="https://example.org/file.pdf">Download</a></div>',b'<a aria-disabled="true" href="/download/123">Download</a>',b'<a href="/embeds/1/content.pdf" download>Download</a>',b'<a href="/login" download>Download</a>',b'<template><a download href="https://files.example.org/open">Download</a></template>']:
            requested=[]
            def transport(url,*args):
                requested.append(url)
                if url!=source:raise AssertionError("unexpected request")
                return html,'text/html',None,url
            with self.subTest(html=html),self.assertRaises(Unavailable):
                acquire(source,lambda:None,lambda *a:None,transport=transport)
            self.assertEqual(requested,[source])
    def test_html_download_target_is_not_file(self):
        source='https://www.scribd.com/document/123/test'
        def transport(url,*args):
            if url==source:return b'<a href="/download/123">Download</a>','text/html',None,url
            return b'<!DOCTYPE html><html>Sign in</html>','application/xhtml+xml','file.txt',url
        with self.assertRaises(Unavailable):
            acquire(source,lambda:None,lambda *a:None,transport=transport)
    def test_public_link_transient_failure_retried(self):
        source='https://www.scribd.com/document/123/test'
        def transport(url,*args):
            if url==source:return b'<a download="example.pdf" href="https://files.example.org/open">Download</a>','text/html',None,url
            raise TemporaryFailure('HTTP 503')
        with self.assertRaises(TemporaryFailure):
            acquire(source,lambda:None,lambda *a:None,transport=transport)
    def test_safe_names(self):
        self.assertEqual(safe_name('اختبار عربي.pdf'),'اختبار عربي');self.assertEqual(safe_name('CON.pdf'),'_CON');self.assertNotIn('/',safe_name('../evil.pdf'))
        with tempfile.TemporaryDirectory() as d:
            a=save_unique(d,'اختبار','pdf',fixture_pdf(),lambda:None);b=save_unique(d,'اختبار','pdf',fixture_pdf(),lambda:None);self.assertNotEqual(a,b);self.assertTrue(Path(a).exists());self.assertTrue(Path(b).exists())
    def test_presentation_text(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            z.writestr('ppt/presentation.xml','<p/>');z.writestr('ppt/slides/slide2.xml','<a:t xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">Slide two</a:t>');z.writestr('ppt/slides/slide1.xml','<a:t xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">Slide one</a:t>')
        data=buf.getvalue();self.assertEqual(identify(data),'pptx');self.assertEqual(extract_text(data,'pptx',lambda:None),'Slide one\n\nSlide two')

class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name);self.out=self.path/'out';self.out.mkdir();self.m=TransferManager(self.path/'state',self.acquire);self.m.update_settings({'folder':str(self.out),'workers':1})
    def tearDown(self):self.m.close();self.temp.cleanup()
    @staticmethod
    def acquire(url,check,progress,rate):
        if 'blocked' in url:raise Unavailable('Login required')
        for i in range(10):check();progress(i*100,1000,100);time.sleep(.05)
        return fixture_pdf(),'pdf','Sample'
    def wait(self,id,status,timeout=8):
        start=time.monotonic()
        while time.monotonic()-start<timeout:
            j=next(j for j in self.m.snapshot()['jobs'] if j['id']==id)
            if j['status']==status:return j
            time.sleep(.03)
        self.fail(f'Expected {status}, got {j["status"]}')
    def add(self,urls,fmt=['pdf'],paused=False):return self.m.add(urls,fmt,'Research',str(self.out),True,paused)['ids']
    def test_queue_pause_resume_priority(self):
        a,b=self.add(['https://example.org/a.pdf','https://example.org/b.pdf'],paused=True)
        self.m.action('priority',[b],1);self.m.action('resume',[a,b]);self.wait(b,'Downloading');self.m.action('pause',[b]);self.wait(b,'Paused');self.wait(a,'Completed');self.m.action('resume',[b]);self.wait(b,'Completed');self.assertEqual(len(list(self.out.glob('*.pdf'))),2)
    def test_local_three_formats_and_persistence(self):
        id=self.m.add([],['pdf','docx','txt'],'Research',str(self.out),True,local=('اختبار.pdf',fixture_pdf()))['ids'][0];j=self.wait(id,'Completed');self.assertEqual(len(j['outputs']),3);self.m.close();self.m=TransferManager(self.path/'state',self.acquire);self.assertEqual(self.m.snapshot()['jobs'][0]['status'],'Completed');self.assertEqual(len(list(self.out.iterdir())),3)
    def test_unavailable_and_duplicate(self):
        a=self.add(['https://example.org/blocked.pdf'])[0];self.wait(a,'Unavailable');b=self.add(['https://example.org/sample.pdf'],paused=True)[0];self.assertEqual(self.add(['https://example.org/sample.pdf']),[]);self.m.action('cancel',[b]);self.wait(b,'Cancelled');self.m.action('remove',[b]);self.assertFalse(any(j['id']==b for j in self.m.snapshot()['jobs']))
    def test_permission(self):
        with self.assertRaises(ValueError):self.m.add(['https://example.org/test.pdf'],['pdf'],'',str(self.out),False)
    def test_http_session_and_security(self):
        s=make_server(self.m);thread=threading.Thread(target=s.serve_forever,daemon=True);thread.start();base=f'http://127.0.0.1:{s.server_port}'
        try:
            session=json.load(urlopen(base+'/api/session'));headers={'Origin':base,'X-FSD-Token':session['token'],'Content-Type':'application/json'}
            with self.assertRaises(HTTPError) as err:urlopen(Request(base+'/api/demo',data=b'{}',headers={'Content-Type':'application/json'}));self.assertEqual(err.exception.code,403)
            r=json.load(urlopen(Request(base+'/api/demo',data=b'{}',headers=headers)));self.wait(r['ids'][0],'Completed')
            self.assertIn('Free Scribd Downloader',urlopen(base).read().decode())
        finally:s.shutdown();s.server_close();thread.join()
if __name__=='__main__':unittest.main()


class ExplicitSlideSharePublicFileTest(unittest.TestCase):
    def test_same_site_explicit_file_and_no_redirect(self):
        from documents import acquire,Unavailable
        from manager import fixture_pdf
        source='https://www.slideshare.net/slideshow/Public-Research/999'
        public='https://www.slideshare.net/files/public-research.pdf'
        calls=[]
        def transport(url,*args,**kwargs):
            calls.append(url)
            if url==source:
                return b'<a download href="/files/public-research.pdf">Download PDF</a>','text/html','',url
            return fixture_pdf(),'application/pdf','public-research.pdf',url
        _,kind,_=acquire(source,lambda:None,lambda *_:None,transport=transport)
        self.assertEqual(kind,'pdf');self.assertEqual(calls,[source,public])
        def redirect(url,*args,**kwargs):
            if url==source:return transport(url,*args,**kwargs)
            return fixture_pdf(),'application/pdf','public-research.pdf','https://www.slideshare.net/files/different.pdf'
        with self.assertRaises(Unavailable):acquire(source,lambda:None,lambda *_:None,transport=redirect)
