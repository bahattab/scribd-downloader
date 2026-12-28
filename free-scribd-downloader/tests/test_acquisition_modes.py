"""Offline multi-mode selection, edit and fail-closed acquisition regressions."""
import tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from documents import PublicMethodNotOffered,Unavailable
from manager import TransferManager,fixture_pdf
from legacy_viewer import verify_anonymous_original
from image_discovery import image_manifest_from_response

URL='https://www.scribd.com/document/493650750/Research-Process'
ORDER=['legacy_viewer','image_auto','official']

class ChoiceTest(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)
        self.out=self.root/'out';self.out.mkdir()
        self.m=TransferManager(self.root/'state',default_folder=self.out)
    def tearDown(self):
        self.m.close();self.t.cleanup()
    def job(self,id):
        return next(j for j in self.m.snapshot()['jobs'] if j['id']==id)
    def add(self,**kwargs):
        return self.m.add([URL],['pdf'],'QA',str(self.out),True,True,**kwargs)['ids'][0]
    def await_terminal(self,id):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            j=self.job(id)
            if j['status'] in {'Completed','Partial','Failed','Unavailable','Cancelled'}:return j
            time.sleep(.05)
        self.fail(self.job(id))
    def test_select_edit_and_persist(self):
        id=self.add(official=True,legacy_viewer=True,image_ocr='eng')
        j=self.job(id)
        self.assertEqual(j['sourceType'],'multi')
        self.assertEqual(j['acquisitionModes'],ORDER)
        self.assertEqual(j['requestedOcrLanguage'],'eng')
        self.assertEqual(self.m.add([URL],['pdf'],'QA',str(self.out),True,True,official=True,legacy_viewer=True,image_ocr='eng')['duplicates'],1)
        with self.assertRaises(ValueError):self.m.edit_job({'id':id,'acquisitionModes':['official'],'imageOcr':None})
        j=self.m.edit_job({'id':id,'acquisitionModes':['official','image_auto'],'imageOcr':'ara','authorized':True})['job']
        self.assertEqual(j['acquisitionModes'],['image_auto','official']);self.assertEqual(j['ocrLanguage'],'ara');self.assertEqual(j['status'],'Paused')
        j=self.m.edit_job({'id':id,'acquisitionModes':['image_auto'],'imageOcr':'eng+ara','authorized':True})['job']
        self.assertEqual(j['sourceType'],'image_auto');self.assertNotIn('official',j);self.assertEqual(j['requestedOcrLanguage'],'eng+ara')
        self.m.close();self.m=TransferManager(self.root/'state',default_folder=self.out)
        self.assertEqual(self.job(id)['acquisitionModes'],['image_auto'])
        j=self.m.edit_job({'id':id,'acquisitionModes':[],'imageOcr':None,'authorized':True})['job']
        self.assertEqual(j['sourceType'],'url');self.assertNotIn('ocrLanguage',j)
    def test_scribd_modes_reject_unsupported_site_atomically(self):
        with self.assertRaises(ValueError):
            self.m.add([URL,'https://www.slideshare.net/slideshow/Example/123456'],['pdf'],'QA',str(self.out),True,True,official=True,legacy_viewer=True,image_ocr='eng')
        self.assertEqual(self.m.snapshot()['jobs'],[])
    def test_one_result_and_fallback_only_after_unoffered(self):
        id=self.add(official=True,legacy_viewer=True,image_ocr='eng')
        data=fixture_pdf()
        spec={'publisher':'QA original publisher','sha256':'qa-digest','url':'https://publisher.org/qa.pdf'}
        with patch('manager.acquire_viewer_export',side_effect=PublicMethodNotOffered('No public original')) as view,patch('manager.discover_image_pages',side_effect=PublicMethodNotOffered('No public page index')) as image,patch('manager.acquire_official',return_value=(data,'pdf','QA document',spec)) as official:
            self.m.action('resume',[id]);j=self.await_terminal(id)
            view.assert_called_once();image.assert_called_once();official.assert_called_once()
        self.assertEqual(j['status'],'Completed',j['message'])
        self.assertEqual(j['attemptedModes'],ORDER);self.assertEqual(j['resolvedMode'],'official')
        self.assertEqual(len(j['outputs']),1);self.assertTrue(j['identityVerified'])
        with self.assertRaises(ValueError):self.m.edit_job({'id':id,'acquisitionModes':['legacy_viewer'],'imageOcr':None,'authorized':True})
    def test_access_denial_stops_without_next_method(self):
        id=self.add(official=True,legacy_viewer=True,image_ocr='eng')
        with patch('manager.acquire_viewer_export',side_effect=Unavailable('Client Challenge')) as view,patch('manager.discover_image_pages') as image,patch('manager.acquire_official') as official:
            self.m.action('resume',[id]);j=self.await_terminal(id)
            view.assert_called_once();image.assert_not_called();official.assert_not_called()
        self.assertEqual(j['status'],'Unavailable');self.assertEqual(j['attemptedModes'],['legacy_viewer']);self.assertFalse(j['outputs'])
    def test_viewer_success_stops_other_modes(self):
        id=self.add(official=True,legacy_viewer=True,image_ocr='eng')
        with patch('manager.acquire_viewer_export',return_value=(fixture_pdf(),'pdf','QA',{ 'originalSha256':'fixture','pages':1})) as view,patch('manager.discover_image_pages') as image,patch('manager.acquire_official') as official:
            self.m.action('resume',[id]);j=self.await_terminal(id)
            view.assert_called_once();image.assert_not_called();official.assert_not_called()
        self.assertEqual(j['status'],'Completed',j['message']);self.assertEqual(j['resolvedMode'],'legacy_viewer');self.assertNotIn('official',j)
    def test_blocked_pages_are_not_classified_as_method_absence(self):
        for html in (b'<html><title>Client Challenge</title></html>',b'<html><title>Research Process</title><h1>Access denied</h1></html>',b'<html><title>Research Process</title><button>Sign in to download</button></html>'):
            def transport(*args,**kwargs):return html,'text/html','',URL
            with self.assertRaises(Unavailable) as original:
                verify_anonymous_original(URL,lambda:None,lambda *_:None,transport=transport)
            self.assertNotIsInstance(original.exception,PublicMethodNotOffered)
            with self.assertRaises(Unavailable) as images:
                image_manifest_from_response(URL,URL,html,'text/html',lambda:None)
            self.assertNotIsInstance(images.exception,PublicMethodNotOffered)

if __name__=='__main__':unittest.main()
