import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from manager import TransferManager, fixture_pdf
from official_sources import catalog, source_for, acquire_official
from documents import Unavailable

class OfficialTests(unittest.TestCase):
    def test_catalog_identity_scope(self):
        for entry in catalog():
            self.assertEqual(source_for(entry['scribdUrl']), entry)
            self.assertEqual(source_for('https://ar.scribd.com/doc/'+entry['id'])['id'],entry['id'])
            self.assertFalse(entry['exactScribdFile'])
            self.assertEqual(entry['matchScope'],'same_work_different_publisher_edition')
            self.assertNotEqual(entry['originalPages'],entry['pages'])
        for url in ('https://example.org/document/202897220','https://scribd.com/document/99999','https://scribd.com/download/202897220'):
            with self.assertRaises(ValueError): source_for(url)

    def test_mismatched_bytes_or_redirect_rejected(self):
        spec=catalog()[0]
        for final in (spec['url'],'https://example.org/file.pdf'):
            with self.assertRaises(Unavailable):
                acquire_official(spec['scribdUrl'],lambda:None,lambda *a:None,
                    transport=lambda *a:(fixture_pdf(),'application/pdf','fixture.pdf',final))

    def test_queue_atomic_validation_and_distinct_modes(self):
        with tempfile.TemporaryDirectory() as d:
            m=TransferManager(Path(d)/'state',default_folder=Path(d)/'out')
            try:
                entry=catalog()[0];url=entry['scribdUrl'];args=(['pdf'],'','',True,True)
                with self.assertRaises(ValueError):
                    m.add([url,'https://example.org/document/999'],*args,official=True)
                self.assertEqual(m.snapshot()['jobs'],[])
                with self.assertRaises(ValueError):
                    m.add([url],['pdf'],'','',False,True,official=True)
                direct=m.add([url],*args)['ids'][0]
                alternate=m.add([url],*args,official=True)['ids'][0]
                self.assertNotEqual(direct,alternate)
                j=m.snapshot()['jobs'][-1]
                self.assertEqual(j['source'],url);self.assertEqual(j['sourceType'],'official')
                self.assertEqual(j['official'],entry);self.assertFalse(j['identityVerified'])
                self.assertEqual(m.add([url],*args,official=True)['duplicates'],1)
                unknown=m.add(['https://www.scribd.com/document/999/Some-Title'],*args,official=True)['ids'][0]
                j=m.snapshot()['jobs'][-1];self.assertEqual(j['id'],unknown);self.assertEqual(j['official']['matchScope'],'pending');self.assertFalse(j['identityVerified'])
            finally:m.close()
