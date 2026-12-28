"""Source-specific boundary and ordering tests for explicit public image indexes."""
from __future__ import annotations
import unittest
from documents import Interrupted, Unavailable
from image_discovery import discover_image_pages,image_source_url

SCRIBD='https://www.scribd.com/document/42/Title'
SLIDESHARE='https://www.slideshare.net/slideshow/Title/42'
PUBLIC='https://publisher.org/index.html'
FIRST='https://publisher.org/public/page1.png'
SECOND='https://publisher.org/public/page2.jpg'


def index(*links,title='Original page images',total='2',extra=''):
    return (f'<!doctype html><html><head><title>{title}</title>{extra}</head>'
            f'<body><main data-page-count="{total}">'+'\n'.join(links)+'</main></body></html>')


def anchor(number,href,extra=''):
    return f'<a download data-page="{number}" href="{href}" {extra}>Download page {number}</a>'


class ImageDiscoveryTests(unittest.TestCase):
    def fetch(self,html,source=SCRIBD,final=None,mime='text/html',check=lambda:None):
        calls=[]
        def transport(url,check,progress,rate,**kwargs):
            calls.append(url)
            self.assertEqual(kwargs['url_validator'](url),url)
            self.assertEqual(kwargs['max_size'],5*1024*1024)
            check()
            return html.encode(),mime,'',final or source
        result=discover_image_pages(source,check,transport=transport)
        self.assertEqual(calls,[source]) # no speculative asset fetches
        return result

    def test_order_on_regular_document_and_presentation_sources(self):
        html=index(anchor(2,SECOND),anchor(1,FIRST),'<img src="https://img.scribdassets.com/preview.png">')
        for source in (SCRIBD,SLIDESHARE,'https://ar.scribd.com/presentation/42/Title'):
            with self.subTest(source=source):
                result=self.fetch(html,source=source)
                self.assertEqual(result,{'urls':[FIRST,SECOND],'pageCount':2,'source':source,
                    'title':'Original page images','countVerified':True})

    def test_standalone_public_relative_links_and_text_plain_html(self):
        html='<html><title>My images</title><a href="public/page1.png">Download page 1 of 2</a>' \
             '<a href="public/page2.jpg">Download page 2 of 2</a></html>'
        self.assertEqual(self.fetch(html,PUBLIC,mime='text/plain')['urls'],[FIRST,SECOND])

    def test_missing_conflicting_duplicate_and_ambiguous_counts(self):
        cases=[
            index(anchor(1,FIRST)),index(anchor(1,FIRST),anchor(3,SECOND)),
            index(anchor(1,FIRST),anchor(1,SECOND)),index(anchor(1,FIRST),anchor(2,FIRST)),
            index(anchor(1,FIRST),anchor(2,'https://PUBLISHER.ORG/public/page1.png')),
            index(anchor(1,FIRST),anchor(2,SECOND,'data-page-count="3"')),
            index(anchor(1,FIRST),anchor(2,SECOND),total='501'),
            '<html>'+anchor(1,FIRST)+anchor(2,SECOND)+'</html>',
            '<html><main data-page-count="2">'+anchor(1,FIRST)+'</main><main data-page-count="2">'+anchor(2,SECOND)+'</main></html>',
            '<html><a href="'+FIRST+'">Download page 1 of 2</a>'+anchor(2,SECOND)+'</html>',
            index(anchor(1,FIRST),'<a download href="'+SECOND+'">Download page image</a>')
        ]
        for html in cases:
            with self.subTest(html=html),self.assertRaises(Unavailable):self.fetch(html)

    def test_hidden_locked_preview_or_unoffered_pages(self):
        second=anchor(2,SECOND)
        options=[
            '<div hidden>'+second+'</div>','<div style="display: none">'+second+'</div>',
            '<div style="opacity:0 !important">'+second+'</div>','<div class="preview-page">'+second+'</div>',
            '<div data-access="premium">'+second+'</div>','<template>'+second+'</template>',
            '<script>'+second+'</script>','<iframe>'+second+'</iframe>',
            '<details>'+second+'</details>','<dialog>'+second+'</dialog>',
            '<img src="'+SECOND+'" alt="Download page 2">','<a href="'+SECOND+'">Page 2</a>',
            anchor(2,SECOND,'aria-label="Download page 2 (membership)"'),
            anchor(2,SECOND,'title="locked"'),
            anchor(2,'https://www.scribd.com/download/42/page2.jpg'),
            anchor(2,'https://img.scribdassets.com/page2.png'),
            anchor(2,'https://cdn.slideshare.net/page2.png'),
            anchor(2,'https://publisher.org/p%72eview/page2.jpg'),
            anchor(2,'https://publisher.org/page2.jpg?token=secret'),
            anchor(2,'https://user:secret@publisher.org/page2.jpg'),
            anchor(2,'https://127.0.0.1/page2.jpg'),
            anchor(2,'https://thing.local/page2.jpg')
        ]
        for link in options:
            with self.subTest(link=link),self.assertRaises(Unavailable):self.fetch(index(anchor(1,FIRST),link))

    def test_challenges_and_access_markers_fail_closed(self):
        html=index(anchor(1,FIRST),anchor(2,SECOND))
        for blocked in [html.replace('Original page images','Client Challenge'),
                        html.replace('<body>','<body><h1>Verify you are human</h1>'),
                        html.replace('<body>','<body><div id="challenge-form">Challenge</div>'),
                        index(anchor(1,FIRST),anchor(2,SECOND),extra='<meta itemprop="isAccessibleForFree" content="false">')]:
            with self.subTest(html=blocked),self.assertRaises(Unavailable):self.fetch(blocked)

    def test_source_validator_and_redirect_identity(self):
        for blocked in ('https://www.scribd.com/embeds/42/content','https://www.scribd.com/preview/42',
                        'https://www.slideshare.net/api/doc','https://www.scribd.com/document/42?signature=s',
                        'https://raw.githubusercontent.com/project/index.html?auth=secret',
                        'https://foo.local/index.html','https://127.0.0.1/index.html',
                        'https://user:password@publisher.org/index.html','https://publisher.org/a.pdf',
                        'https://publisher.org/%2e%2e/index.html'):
            with self.subTest(url=blocked),self.assertRaises(ValueError):image_source_url(blocked)
        self.assertEqual(image_source_url(SCRIBD+'#page1'),SCRIBD)
        html=index(anchor(1,FIRST),anchor(2,SECOND))
        canonical='https://ar.scribd.com/doc/42/Other-Title'
        self.assertEqual(self.fetch(html,final=canonical)['source'],canonical)
        for final in ('https://www.scribd.com/document/43/Title',PUBLIC,'https://www.scribd.com/login'):
            with self.subTest(final=final),self.assertRaises(Unavailable):self.fetch(html,final=final)

    def test_base_url_and_non_html_rejected(self):
        html=index(anchor(1,'public/page1.png'),anchor(2,'public/page2.jpg'),
                   extra='<base href="https://elsewhere.org/">')
        with self.assertRaises(Unavailable):self.fetch(html,PUBLIC)
        with self.assertRaises(Unavailable):self.fetch('not HTML',mime='text/plain')

    def test_deeply_nested_untrusted_markup_fails_closed(self):
        with self.assertRaisesRegex(Unavailable,'nested too deeply'):
            self.fetch('<html>'+'<div>'*130+'</div>'*130+'</html>')

    def test_cancellation_not_discarded(self):
        def cancel():raise Interrupted()
        with self.assertRaises(Interrupted):
            self.fetch(index(anchor(1,FIRST),anchor(2,SECOND)),check=cancel)


if __name__=='__main__':unittest.main()
