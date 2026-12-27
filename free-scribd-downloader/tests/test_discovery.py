"""Deterministic trust-boundary tests separate from the real Windows network checks."""
import unittest
from discovery import slug_identity, discover, verify_pdf, DiscoveryUnavailable, Metadata, norm
from documents import Unavailable
from manager import fixture_pdf
from unittest.mock import patch

class DiscoveryTests(unittest.TestCase):
    def test_explicit_filename_only(self):
        self.assertEqual(slug_identity('1706-03762v1'),('arxiv','1706.03762v1'))
        self.assertEqual(slug_identity('2005-14165v4-pdf'),('arxiv','2005.14165v4'))
        self.assertEqual(slug_identity('10-1371-journal-pone-0058129'),('doi','10.1371/journal.pone.0058129'))
        self.assertEqual(slug_identity('Journal-pone-0129463'),('doi','10.1371/journal.pone.0129463'))
        for s in ('1706-03762','1706-03762v1-Summary','notes-10-1371-journal-pone-0058129','Journal-pone-0129463-review','A Title'):
            self.assertIsNone(slug_identity(s))

    def test_title_only_search_never_downloads(self):
        calls=[]
        def bad(*args):calls.append(args[0]);raise AssertionError('Unexpected network')
        candidate={'title':'A real title','author':'First Author','identifier':'10.1371/journal.pone.1234567','exactTitle':True,'url':'https://doi.org/10.1371/journal.pone.1234567'}
        with patch('discovery.public_metadata',return_value={}),patch('discovery.search_title',return_value=([candidate],0)):
            with self.assertRaises(DiscoveryUnavailable) as ctx:
                discover('https://www.scribd.com/document/998/A-real-title',lambda:None,lambda *a:None,transport=bad)
        self.assertEqual(ctx.exception.candidates[0]['identifier'],candidate['identifier']);self.assertTrue(ctx.exception.candidates[0]['canConfirm']);self.assertEqual(calls,[])

    def test_conflicting_id_refused(self):
        with patch('discovery.public_metadata',return_value={'identity':('arxiv','2005.14165v4')}):
            with self.assertRaisesRegex(DiscoveryUnavailable,'Conflicting'):
                discover('https://www.scribd.com/document/998/1706-03762v1',lambda:None,lambda *a:None,transport=lambda *a:None)

    def test_editable_slug_is_not_confirmed(self):
        record={'url':'https://arxiv.org/pdf/1706.03762v1','recordUrl':'https://arxiv.org/abs/1706.03762v1','provider':'arXiv','publisher':'arXiv','identifier':'1706.03762v1','title':'Attention Is All You Need','author':'Ashish Vaswani'}
        with patch('discovery.public_metadata',return_value={}),patch('discovery.arxiv_record',return_value=record):
            with self.assertRaisesRegex(DiscoveryUnavailable,'unconfirmed') as exc:
                discover('https://www.scribd.com/document/999999999/1706-03762v1',lambda:None,lambda *a:None,transport=lambda *a: self.fail('No file before confirmation'))
            self.assertTrue(exc.exception.candidates[0]['canConfirm'])
        with patch('discovery.public_metadata',return_value={'title':'A different paper','publicationTitle':True}),patch('discovery.arxiv_record',return_value=record):
            with self.assertRaisesRegex(DiscoveryUnavailable,'title disagrees'):
                discover('https://www.scribd.com/document/999999999/1706-03762v1',lambda:None,lambda *a:None,transport=lambda *a:self.fail('No file after conflict'))

    def test_wrong_pdf_rejected(self):
        record={'url':'https://arxiv.org/pdf/1706.03762v1','provider':'arXiv','identifier':'1706.03762v1','title':'Attention Is All You Need','author':'Ashish Vaswani'}
        with self.assertRaisesRegex(Unavailable,'identity check'):
            verify_pdf(fixture_pdf(),'application/pdf',None,record['url'],record,lambda:None)
        with self.assertRaisesRegex(Unavailable,'different arXiv version'):
            verify_pdf(fixture_pdf(),'application/pdf',None,'https://arxiv.org/pdf/1706.03762v2',record,lambda:None)
        with self.assertRaisesRegex(Unavailable,'outside'):
            verify_pdf(fixture_pdf(),'application/pdf',None,'https://example.org/file.pdf',record,lambda:None)

    def test_metadata_ignores_reference_text(self):
        p=Metadata();p.feed('<meta name="citation_title" content="Actual Title"><p>DOI 10.1371/journal.pone.0058129</p><script>citation_doi: foo</script>')
        self.assertEqual(p.first('citation_title'),'Actual Title');self.assertEqual(p.first('citation_doi'),'')
