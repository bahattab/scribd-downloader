"""Page engine: the v0.5 Scribd exporter restored, plus public SlideShare slides.

Scribd: the v0.5 worker opened the document's public embed viewer, asked the
viewer's own ``docManager`` for bounded page batches, printed every page as
one PDF sheet, and merged the sheets only when none was missing. This module
ports that sequence from Selenium to the CDP client that the application
already uses, so no ChromeDriver is needed. Source: commit b643a60,
free-scribd-downloader/upstream/scribd-downloader.py (themrsami, README: MIT).

SlideShare: the public slideshow page lists its slide images. They are fetched
in order at the largest listed size and merged. The approach follows
luigi8bits/scribd-dl (MIT).

Always anonymous. No login, cookies, challenge solving, automation masking or
un-blurring. A document that the site does not display is refused, and nothing
is saved unless every page is present.
"""
from __future__ import annotations
import hashlib
import io
import json
import re
import tempfile
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlsplit

from PIL import Image

from documents import (MAX_SIZE, SCRIBD_PAGE, Unavailable, checked_url, fetch,
                       html_type, name_for_url, normalize_input_url, safe_name, scribd_host,
                       slideshare_host)
from legacy_page_merge import merge_spooled_pages
from catalogue_browser import _browser_paths
from legacy_viewer import BrowserStalled, _ordinary_viewer_page, _read_pdf_stream_to_file

MAX_PAGES=500
BATCH=10
# Seconds to open the viewer, load ten pages, print one: first try, second, last.
LIMITS=((60,45,60),(120,120,180),(180,120,300))
# Statistics, payment and advertising scripts of the viewer. The pages do not use them.
NOT_NEEDED=['*://'+host+'/*' for host in ('wa.scribd.com','connect.facebook.net','browser.sentry-cdn.com',
    'www.datadoghq-browser-agent.com','js.stripe.com')]
MAX_RESTARTS=12
SLIDE_HOST='image.slidesharecdn.com'
MAX_SLIDE_PIXELS=40_000_000

# The viewer's state only: no document text is returned.
_STATE=r"""(() => {
  const shown=e=>{const r=e.getBoundingClientRect();return r.width>0&&r.height>0&&getComputedStyle(e).visibility!=='hidden'};
  const challenge=/client challenge|access denied|just a moment|verify (?:that )?you are human/i.test(document.title)||
    [...document.querySelectorAll('iframe[src*="hcaptcha"],iframe[src*="recaptcha"],iframe[title*="captcha" i],iframe[title*="challenge" i]')].some(shown);
  const logo=document.querySelector('a.scribd_logo');
  return {url:location.href,ready:document.readyState,challenge,
    refused:!!document.querySelector('.auto__embeds_unavailable'),
    pages:document.querySelectorAll('.outer_page').length,
    managed:window.docManager&&window.docManager.pages?Object.keys(window.docManager.pages).length:0,
    source:logo?logo.href:''};
})()"""

# v0.5 prepare_document_for_print + inject_print_styles.
_PREPARE=r"""(() => {
  document.querySelectorAll('.toolbar_top,.toolbar_bottom').forEach(e=>e.remove());
  document.querySelectorAll('.document_scroller').forEach(e=>e.setAttribute('data-print-root',''));
  const s=document.createElement('style');
  s.textContent=`
    [class*="cookie" i],[id*="cookie" i],[class*="consent" i],[id*="consent" i],
    [class*="osano"],[id*="osano"],.mobile_overlay{display:none!important}
    [data-print-root]{position:static!important;inset:auto!important;overflow:visible!important;
      height:auto!important;max-height:none!important;margin:0!important;padding:0!important}`;
  document.head.appendChild(s);
})()"""

# v0.5 load_page_batch: the viewer's own loader, waiting for page and images.
_LOAD=r"""(async (numbers,timeout) => {
  const m=window.docManager;const errors={};const started=Date.now();
  for(const n of numbers){const p=m.pages[n];
    if(!p){errors[n]='page object missing';continue}
    try{if(!p.innerPageElem&&!p.loadHasStarted)p.load()}catch(e){errors[n]=String(e).slice(0,120)}}
  const pending=()=>numbers.filter(n=>{if(errors[n])return false;const p=m.pages[n];
    if(!p.innerPageElem)return true;
    try{p.display();if(!p._imagesTurnedOn)p.turnOnImages()}catch(e){errors[n]=String(e).slice(0,120);return false}
    return [...p.innerPageElem.querySelectorAll('img')].some(i=>!i.complete)});
  let left=pending();
  while(left.length&&Date.now()-started<timeout){await new Promise(r=>setTimeout(r,50));left=pending()}
  for(const n of left)errors[n]='page or image load timed out';
  for(const n of numbers){const p=m.pages[n];if(errors[n]||!p)continue;
    if([...p.innerPageElem.querySelectorAll('img')].some(i=>i.src&&!i.naturalWidth))errors[n]='page image failed to load'}
  if(document.fonts)await Promise.race([document.fonts.ready,new Promise(r=>setTimeout(r,5000))]);
  return errors;
})"""

# v0.5 isolated-page-print-style: one document page becomes one PDF sheet.
_ISOLATE=r"""((index) => {
  document.getElementById('isolated-page-print-style')?.remove();
  const pages=[...document.querySelectorAll('.outer_page')],target=pages[index];
  if(!target)return null;
  pages.forEach(p=>p.removeAttribute('data-export-target'));
  const r=target.getBoundingClientRect(),w=Math.ceil(r.width),h=Math.ceil(r.height);
  target.setAttribute('data-export-target','true');
  const s=document.createElement('style');s.id='isolated-page-print-style';
  s.textContent=`@page{size:${w}px ${h}px;margin:0}
   @media print{
    html,body{width:${w}px!important;height:${h}px!important;min-width:0!important;min-height:0!important;
      margin:0!important;padding:0!important;overflow:hidden!important;print-color-adjust:exact!important}
    .outer_page{display:none!important}
    .outer_page[data-export-target="true"]{display:block!important;visibility:visible!important;
      position:absolute!important;inset:0 auto auto 0!important;width:${w}px!important;height:${h}px!important;
      margin:0!important;padding:0!important;transform:none!important;overflow:hidden!important}}`;
  document.head.appendChild(s);
  return {width:w,height:h};
})"""

_RELEASE=r"""((numbers) => {for(const n of numbers){try{window.docManager.pages[n].remove()}catch(e){}}})"""


def page_source(value):
    """Return ('scribd'|'slideshare', ordinary URL) or raise ValueError."""
    url=normalize_input_url(value);p=urlsplit(url)
    if scribd_host(p.hostname) and SCRIBD_PAGE.fullmatch(p.path):return 'scribd',url
    if slideshare_host(p.hostname):return 'slideshare',url
    raise ValueError('Use a Scribd document or SlideShare slideshow page.')


def is_challenge(html):
    title=re.search(rb'<title[^>]*>(.*?)</title>',html,re.S|re.I)
    return bool(title and re.search(rb'client challenge|access denied|just a moment|verify (?:that )?you are human|captcha',title[1],re.I))


def _evaluate(page,expression,seconds=5):
    result=page.command('Runtime.evaluate',{'expression':expression,'returnByValue':True,'awaitPromise':True},seconds=seconds)
    if result.get('exceptionDetails'):raise Unavailable('The document viewer reported a script error.')
    return result.get('result',{}).get('value')


def _wait_for_viewer(page,check,validate,seconds):
    until=time.monotonic()+seconds;state=None
    while True:
        check()
        state=_evaluate(page,_STATE)
        if isinstance(state,dict) and state.get('url')!='about:blank':
            if state['challenge']:raise Unavailable('Scribd asked for a human check. Open the document in your browser.')
            if (page.http_status or 0)>=400:raise Unavailable(f'Scribd viewer unavailable (HTTP {page.http_status}).')
            validate(state['url'])
            if state['refused']:raise Unavailable('Scribd does not display this document publicly (removed, private or restricted).')
            # 'complete' would also wait for other companies' scripts and images.
            if state['ready']!='loading' and state['pages'] and state['managed']>=state['pages']:return state
        if time.monotonic()>until:
            seen=f"{state['ready']}, {state['pages']} pages, HTTP {page.http_status or 'unknown'}" if isinstance(state,dict) else 'no page'
            raise BrowserStalled(f'The Scribd document viewer did not load in {seconds} s ({seen}).')
        time.sleep(.2)


def _print_session(url,validate,check,progress,browser,folder,files,expected,open_seconds,load_seconds,print_seconds):
    """Add the remaining pages to `files` with one browser; return (count, source)."""
    with _ordinary_viewer_page(url,check,validate,browsers=[browser],seconds=1800,blocked=NOT_NEEDED) as (page,_):
        state=_wait_for_viewer(page,check,validate,open_seconds)
        count=state['pages']
        if count>MAX_PAGES:raise Unavailable(f'Document has {count} pages; the limit is {MAX_PAGES}.')
        if expected not in (None,count):raise Unavailable('The page count changed during export; nothing saved.')
        progress(len(files),count)
        _evaluate(page,_PREPARE)
        for start in range(len(files),count,BATCH):
            numbers=list(range(start+1,min(count,start+BATCH)+1))
            check()
            errors=_evaluate(page,f'{_LOAD}({json.dumps(numbers)},{load_seconds*1000})',load_seconds+15)
            if errors:
                first=next(iter(errors));text=f'Page {first} of {count} did not load ({errors[first]}); no incomplete PDF saved.'
                raise (BrowserStalled if 'timed out' in errors[first] else Unavailable)(text)
            for number in numbers:
                check()
                size=_evaluate(page,f'{_ISOLATE}({number-1})')
                if not size or size['width']<=0 or size['height']<=0:
                    raise Unavailable(f'Page {number} of {count} is missing; no incomplete PDF saved.')
                result=page.command('Page.printToPDF',{'printBackground':True,'scale':1,
                    'paperWidth':size['width']/96,'paperHeight':size['height']/96,
                    'marginTop':0,'marginBottom':0,'marginLeft':0,'marginRight':0,
                    'preferCSSPageSize':True,'transferMode':'ReturnAsStream'},seconds=print_seconds)
                path=folder/f'page-{number:04d}.pdf'
                _read_pdf_stream_to_file(page,result.get('stream'),path,check)
                if sum(f.stat().st_size for f in files)+path.stat().st_size>4*MAX_SIZE:raise Unavailable('Exported pages exceed the size limit.')
                files.append(path);progress(number,count)
            _evaluate(page,f'{_RELEASE}({json.dumps(numbers)})')
        if _evaluate(page,_STATE)['pages']!=count:raise Unavailable('The page count changed during export; nothing saved.')
        return count,state['source']


def print_viewer_pages(url,validate,check,progress,*,browsers=None):
    """Print each viewer page to one PDF sheet; return (pdf, count, source link).

    A browser can stop answering in the middle of a document. A new one then
    continues with the first missing page, with another installed browser when
    there is one, and with more time for each step.
    """
    browsers=_browser_paths() if browsers is None else browsers
    if not browsers:raise Unavailable('Install Google Chrome or Microsoft Edge to export Scribd pages.')
    with tempfile.TemporaryDirectory(prefix='fsd-pages-',ignore_cleanup_errors=True) as td:
        files=[];count=None;failures=0
        def counted(number,total):
            nonlocal count
            count=total;progress(number,total)
        for _ in range(MAX_RESTARTS+1):
            before=len(files)
            try:
                count,source=_print_session(url,validate,check,counted,browsers[(0,1,0)[failures]%len(browsers)],
                    Path(td),files,count,*LIMITS[failures])
                return merge_spooled_pages(files,count,check),count,source
            except BrowserStalled as exc:
                failures=1 if len(files)>before else failures+1
                problem=exc
                if failures==len(LIMITS):break
        where=f'after page {len(files)} of {count}' if files else 'before the first page'
        if count is None:raise Unavailable(f'{problem} Check the connection and try again.') from problem
        raise Unavailable(f'The browser stopped responding {where}, also after a restart; no incomplete PDF saved. Try again, or close other programs first.') from problem


def export_scribd(source,check,progress,*,browsers=None):
    kind,url=page_source(source)
    if kind!='scribd':raise ValueError('Use a Scribd document page.')
    identity=urlsplit(url).path.split('/')[2]
    embed=f'https://www.scribd.com/embeds/{identity}/content'
    def validate(value):
        p=urlsplit(value or '')
        if p.scheme!='https' or not scribd_host(p.hostname) or p.path!=f'/embeds/{identity}/content':
            raise ValueError('The viewer opened a different document.')
        return value
    data,count,link=print_viewer_pages(embed,validate,check,progress,browsers=browsers)
    title=name_for_url(url)
    if title==identity:
        # An ID-only link has no name. The viewer links back to the full one.
        try:
            full=page_source(link)[1]
            if urlsplit(full).path.split('/')[2]==identity:title=name_for_url(full)
        except ValueError:pass
    return data,title if title!=identity else 'Scribd '+identity,None,{'engine':'scribd-viewer','pages':count}


def _slides(html):
    match=re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',html,re.S)
    try:show=json.loads(match[1])['props']['pageProps']['slideshow'];show['slides'];return show
    except (TypeError,KeyError,ValueError):raise Unavailable('This SlideShare page does not list a public slideshow.') from None


def slide_urls(show):
    """Slide images in order, at the largest size that the page itself lists."""
    slides=show.get('slides') or {};count=show.get('totalSlides')
    if show.get('isPrivate') is not False or show.get('isViewable') is not True:
        raise Unavailable('This SlideShare slideshow is private or not viewable.')
    if show.get('allowDownloads') is not True:
        raise Unavailable('The author has disabled downloads for this slideshow.')
    if type(count) is not int or not 1<=count<=MAX_PAGES:raise Unavailable(f'Slide count is missing or above {MAX_PAGES}.')
    try:size=max(slides['imageSizes'],key=lambda s:s['width']);width,quality=int(size['width']),int(size['quality'])
    except (KeyError,TypeError,ValueError):raise Unavailable('SlideShare did not list slide images.') from None
    # The site names images "slide" when a title has no Latin letters.
    location,title=slides.get('imageLocation'),slides.get('title') or 'slide'
    if (slides.get('host')!='https://'+SLIDE_HOST or not isinstance(title,str) or '/' in title
            or not isinstance(location,str) or not re.fullmatch(r'[\w.-]+',location) or location.strip('.')==''):
        raise Unavailable('SlideShare did not list slide images.')
    return [f'https://{SLIDE_HOST}/{location}/{quality}/{quote(title,safe="")}-{n}-{width}.jpg' for n in range(1,count+1)]


def _slide_pdf(payload,width=2048):
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        try:
            with Image.open(io.BytesIO(payload)) as image:
                if image.format not in {'JPEG','PNG','WEBP'} or image.width*image.height>MAX_SLIDE_PIXELS:raise ValueError
                image=image.convert('RGB');image.thumbnail((width,width))
                output=io.BytesIO()
                # 13.33 in wide, as a standard widescreen slide.
                image.save(output,'PDF',quality=85,resolution=image.width/13.333)
                return output.getvalue()
        except (OSError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning) as exc:
            raise Unavailable('A slide image is not readable.') from exc


def export_slideshare(source,check,progress,rate=0,*,transport=fetch):
    kind,url=page_source(source)
    if kind!='slideshare':raise ValueError('Use a SlideShare slideshow page.')
    data,mime,_,final=transport(url,check,lambda *_:None,rate,accept='text/html,application/xhtml+xml')
    if not slideshare_host(urlsplit(final).hostname) or not html_type(mime,data):
        raise Unavailable('SlideShare did not return a slideshow page.')
    show=_slides(data.decode('utf-8','replace'))
    expected=re.fullmatch(r'/slideshow/[^/]+/([0-9]+)/?',urlsplit(url).path)
    if expected and str(show.get('id'))!=expected[1]:raise Unavailable('SlideShare opened a different slideshow.')
    urls=slide_urls(show)
    def validator(value):
        p=urlsplit(checked_url(value))
        if p.hostname!=SLIDE_HOST:raise ValueError('Slide image moved to another host.')
        return value
    # Long decks use smaller images so the whole PDF stays below the 50 MB limit.
    width=2048 if len(urls)<=150 else 1280
    digest=hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='fsd-slides-') as folder:
        files=[]
        def save(item):
            number,address=item
            try:
                payload=transport(address,check,lambda *_:None,rate/4,accept='image/jpeg,image/png,image/webp',url_validator=validator)[0]
                path=Path(folder)/f'{number:04d}.pdf';path.write_bytes(_slide_pdf(payload,width))
            except Unavailable as exc:raise Unavailable(f'Slide {number} of {len(urls)}: {exc} No incomplete PDF saved.') from exc
            return path,hashlib.sha256(payload).digest()
        workers=ThreadPoolExecutor(max_workers=4)
        try:
            # map() yields in slide order, whichever download finishes first.
            for number,(path,sha) in enumerate(workers.map(save,enumerate(urls,1)),1):
                files.append(path);digest.update(sha);progress(number,len(urls))
        finally:workers.shutdown(wait=True,cancel_futures=True)
        pdf=merge_spooled_pages(files,len(urls),check)
    # Slides are images, so TXT/DOCX use the transcript that the page publishes.
    text='\n\n'.join(' '.join(str(t).split()) for t in show.get('transcript') or [] if t).strip()
    return pdf,safe_name(show.get('title') or name_for_url(url)),text or None,{'engine':'slideshare-slides','pages':len(urls),'imageSha256':digest.hexdigest()}


def export_pages(source,check,progress,rate=0):
    """(pdf, title, separate text or None, evidence) for either site."""
    if page_source(source)[0]=='slideshare':return export_slideshare(source,check,progress,rate)
    return export_scribd(source,check,progress)
