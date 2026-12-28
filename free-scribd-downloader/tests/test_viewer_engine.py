"""Page engine tests. Project-owned local pages; no site is contacted."""
import io, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from PIL import Image
from pypdf import PdfReader
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from catalogue_browser import _browser_paths
from documents import NoPublicDownloadLink, Unavailable
from manager import TransferManager, fixture_pdf
from media_live import wait_jobs
from viewer_engine import export_scribd, export_slideshare, page_source, print_viewer_pages, slide_urls

SCRIBD='https://www.scribd.com/document/493650750/Research-Process'
SLIDES='https://www.slideshare.net/slideshow/research-process/72966554'
CHECK=lambda:None
QUIET=lambda *_:None

# The parts of the site's viewer that the engine uses: lazy pages that exist
# only after load(), as in the real docManager.
VIEWER='''<html><head><title>%(title)s</title><style>.outer_page{width:600px;height:800px;margin:20px auto}</style></head><body>
<a class="scribd_logo" href="https://www.scribd.com/document/42/Full-Name#from_embed"></a>
<div class="toolbar_top">TOOLBAR</div>%(extra)s
<div class="document_scroller" style="position:absolute;overflow:auto;height:300px">%(pages)s</div>
<script>window.docManager={pages:{}};document.querySelectorAll('.outer_page').forEach((e,i)=>{const n=i+1;
docManager.pages[n]={innerPageElem:null,loadHasStarted:false,
 load(){this.loadHasStarted=true;if(n===%(broken)d)throw Error('gone');setTimeout(()=>{const d=document.createElement('div');d.textContent='Original page '+n+' text';e.append(d);this.innerPageElem=d},30)},
 display(){},turnOnImages(){this._imagesTurnedOn=true},remove(){this.innerPageElem.remove()}}})</script></body></html>'''


def viewer(pages=12,broken=0,title='Test',extra=''):
    return 'data:text/html,'+quote(VIEWER%{'title':title,'extra':extra,'broken':broken,'pages':'<div class="outer_page"></div>'*pages})


def slide_page(**changes):
    show={'id':'72966554','title':'Research process','totalSlides':3,'isPrivate':False,'isViewable':True,'allowDownloads':True,
          'transcript':['One','Two','Three'],
          'slides':{'host':'https://image.slidesharecdn.com','title':'Research-process','imageLocation':'deck-170308',
                    'imageSizes':[{'quality':85,'width':320},{'quality':75,'width':2048},{'quality':85,'width':638}]}}
    show.update(changes)
    return ('<script id="__NEXT_DATA__" type="application/json">'+json.dumps({'props':{'pageProps':{'slideshow':show}}})+'</script>').encode()


class SlideTransport:
    def __init__(self,page,missing=None):self.page,self.missing,self.calls=page,missing,[]
    def __call__(self,url,check,progress,rate=0,**options):
        if url==SLIDES:return self.page,'text/html',None,url
        options['url_validator'](url);self.calls.append(url)
        if self.missing and self.missing in url:raise Unavailable('HTTP 404')
        number=int(url.rsplit('-',2)[1]);out=io.BytesIO()
        Image.new('RGB',(320+number,180),(number*40,0,0)).save(out,'WEBP')
        return out.getvalue(),'image/webp',None,url


class ScribdEngineTest(unittest.TestCase):
    def setUp(self):
        self.browsers=[os.environ['FSD_TEST_CHROMIUM']] if os.environ.get('FSD_TEST_CHROMIUM') else _browser_paths()
        if not self.browsers:self.skipTest('No browser installed.')
    def export(self,url):
        def validate(value):
            if value!=url:raise ValueError('changed')
            return value
        return print_viewer_pages(url,validate,CHECK,QUIET,browsers=self.browsers)
    def test_every_lazy_page_in_order(self):
        data,count,source=self.export(viewer())
        pages=PdfReader(io.BytesIO(data)).pages
        self.assertEqual((count,len(pages)),(12,12))
        for number,page in enumerate(pages,1):
            self.assertEqual(page.extract_text().strip(),f'Original page {number} text')
            self.assertEqual([round(float(v)) for v in page.mediabox[2:]],[450,600])
        self.assertTrue(source.startswith('https://www.scribd.com/document/42/'))
    def test_missing_page_saves_nothing(self):
        with self.assertRaisesRegex(Unavailable,'Page 11 of 12'):self.export(viewer(broken=11))
    def test_refused_document_and_challenge_stop(self):
        with self.assertRaisesRegex(Unavailable,'does not display'):self.export(viewer(extra='<div class="auto__embeds_unavailable">x</div>'))
        with self.assertRaisesRegex(Unavailable,'human check'):self.export(viewer(title='Just a moment...'))


class SourceTest(unittest.TestCase):
    def test_supported_pages_only(self):
        for path in ('document/42/A','doc/42','presentation/42/A'):self.assertEqual(page_source('https://www.scribd.com/'+path)[0],'scribd')
        self.assertEqual(page_source(SLIDES)[0],'slideshare')
        for url in ('https://example.org/document/42','https://www.everand.com/book/1/x'):
            with self.assertRaises(ValueError):page_source(url)
    def test_id_only_link_uses_the_viewer_name(self):
        result=(fixture_pdf(),1,'https://www.scribd.com/document/42/Full-Name#from_embed')
        with patch('viewer_engine.print_viewer_pages',return_value=result) as run:
            self.assertEqual(export_scribd('https://www.scribd.com/document/42',CHECK,QUIET)[1],'Full Name')
            self.assertEqual(run.call_args.args[0],'https://www.scribd.com/embeds/42/content')
            validate=run.call_args.args[1]
            for other in ('https://www.scribd.com/embeds/43/content','https://evil.org/embeds/42/content','https://www.scribd.com/login'):
                with self.assertRaises(ValueError):validate(other)


class SlideShareEngineTest(unittest.TestCase):
    def test_all_slides_in_order_at_largest_size(self):
        transport=SlideTransport(slide_page())
        data,title,text,evidence=export_slideshare(SLIDES,CHECK,QUIET,transport=transport)
        self.assertEqual(sorted(transport.calls),[f'https://image.slidesharecdn.com/deck-170308/75/Research-process-{n}-2048.jpg' for n in (1,2,3)])
        reds=[page.images[0].image.getpixel((5,5))[0] for page in PdfReader(io.BytesIO(data)).pages]
        self.assertEqual(reds,sorted(reds));self.assertEqual(len(reds),3)
        self.assertEqual((title,text,evidence['pages']),('Research process','One\n\nTwo\n\nThree',3))
    def test_title_without_latin_letters(self):
        show=json.loads(slide_page().decode().split('>',1)[1].rsplit('<',1)[0])['props']['pageProps']['slideshow']
        show['slides']['title']=''
        self.assertTrue(slide_urls(show)[0].endswith('/75/slide-1-2048.jpg'))
    def test_missing_slide_or_restriction_saves_nothing(self):
        with self.assertRaisesRegex(Unavailable,'Slide 2 of 3'):export_slideshare(SLIDES,CHECK,QUIET,transport=SlideTransport(slide_page(),'-2-2048'))
        for change in ({'isPrivate':True},{'isViewable':False},{'allowDownloads':False},{'id':'1'},{'totalSlides':0},
                       {'slides':{'host':'https://evil.org','title':'x','imageLocation':'x','imageSizes':[{'quality':1,'width':1}]}}):
            transport=SlideTransport(slide_page(**change))
            with self.assertRaises(Unavailable,msg=change):export_slideshare(SLIDES,CHECK,QUIET,transport=transport)
            self.assertEqual(transport.calls,[])


class QueueTest(unittest.TestCase):
    def run_job(self,html,**export):
        def acquirer(url,*_):raise NoPublicDownloadLink('No file link.',url,url,html,'text/html')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);out=root/'out';out.mkdir()
            manager=TransferManager(root/'state',acquirer=acquirer,default_folder=out)
            try:
                with patch('manager.export_pages',**export) as engine:
                    job=wait_jobs(manager,manager.add([SCRIBD],['pdf','txt'],'',str(out),True)['ids'],30)[0]
                    return job,engine,sorted(p.suffix for p in out.iterdir())
            finally:manager.close()
    def test_page_engine_follows_when_no_file_is_offered(self):
        result=(fixture_pdf(),'Research Process','Transcript',{'engine':'scribd-viewer','pages':1})
        job,engine,files=self.run_job(b'<title>Research Process</title>',return_value=result)
        engine.assert_called_once()
        self.assertEqual((job['status'],files),('Completed',['.pdf','.txt']),job['message'])
        self.assertEqual((job['acquisitionMethod'],job['viewerEvidence']['pages']),('page-export',1))
        self.assertIn('All 1 pages exported',job['message'])
    def test_challenge_never_starts_the_engine(self):
        job,engine,files=self.run_job(b'<title>Client Challenge</title>',return_value=None)
        engine.assert_not_called();self.assertEqual((job['status'],files),('Unavailable',[]))
    def test_engine_failure_saves_nothing(self):
        job,_,files=self.run_job(b'<title>x</title>',side_effect=Unavailable('Page 2 of 3 did not load'))
        self.assertEqual((job['status'],files),('Unavailable',[]));self.assertIn('Page 2 of 3',job['message'])


if __name__=='__main__':unittest.main()
