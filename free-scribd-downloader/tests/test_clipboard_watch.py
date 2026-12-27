"""Unit tests for clipboard sequence / classification; no native clipboard reads."""
import unittest
from unittest.mock import Mock, patch
from clipboard_links import extract_clipboard_links, supported_clipboard_links, watch_clipboard, ClipboardBusy

class ClipboardWatchTests(unittest.TestCase):
    def test_type_routing(self):
        text=' '.join([
            'https://www.scribd.com/embeds/123/content',
            'https://www.scribd.com/document/123',
            'https://www.slideshare.net/slideshow/example/321',
            'https://www.everand.com/listen/podcast/42',
            'https://www.everand.com/podcast-show/9/example',
            'https://example.org/paper.PDF',
            'https://example.org/feed',
            'https://example.org/feed.xml',
            'https://example.org/home',
            'https://www.everand.com/book/123/foo.pdf',
            'https://www.scribd.com/login',
            'https://127.0.0.1/file.pdf',
            'https://someone:secret@example.org/file.pdf'])
        self.assertEqual(supported_clipboard_links(extract_clipboard_links(text)),[
            {'kind':'document','url':'https://www.scribd.com/document/123'},
            {'kind':'document','url':'https://www.slideshare.net/slideshow/example/321'},
            {'kind':'podcast','url':'https://www.everand.com/listen/podcast/42'},
            {'kind':'podcast','url':'https://www.everand.com/podcast-show/9/example'},
            {'kind':'document','url':'https://example.org/paper.PDF'},
            {'kind':'podcast','url':'https://example.org/feed'},
            {'kind':'podcast','url':'https://example.org/feed.xml'}])

    def test_baseline_and_unchanged_do_not_read(self):
        read=Mock()
        self.assertEqual(watch_clipboard(None,lambda:True,sequence=lambda:11,read=read)['cursor'],11)
        self.assertEqual(watch_clipboard(11,lambda:True,timeout=0,sequence=lambda:11,read=read)['entries'],[])
        read.assert_not_called()

    def test_busy_retry_and_concurrent_change(self):
        sequence=Mock(side_effect=[12,12,12,13,13,13])
        read=Mock(side_effect=[ClipboardBusy(),['https://example.org/old.pdf'],['https://example.org/new.pdf']])
        with patch('clipboard_links.time.sleep'):
            result=watch_clipboard(11,lambda:True,sequence=sequence,read=read)
        self.assertEqual(result,{'supported':True,'cursor':13,'entries':[{'kind':'document','url':'https://example.org/new.pdf'}]})

    def test_disabled_and_unavailable(self):
        sequence=Mock(return_value=None);read=Mock()
        self.assertIsNone(watch_clipboard(1,lambda:False,sequence=sequence,read=read)['cursor'])
        sequence.assert_not_called();read.assert_not_called()
        self.assertFalse(watch_clipboard(None,lambda:True,sequence=sequence,read=read)['supported'])

    def test_changed_unrelated_is_consumed_without_content(self):
        result=watch_clipboard(4,lambda:True,sequence=lambda:5,read=lambda:['https://example.org/account'])
        self.assertEqual(result,{'supported':True,'cursor':5,'entries':[]})
