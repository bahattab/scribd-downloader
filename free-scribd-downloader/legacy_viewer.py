"""0.5 browser PDF printing, adapted for an explicitly authorized Scribd viewer.

Ported from the historic worker's Page.printToPDF and IO.read/IO.close routines.
The original embed rewrite and CSS manipulation are not used. Original-file comparison is optional after conversion.
Production viewer printing uses an ordinary visible Chrome window in an isolated
profile and requires an observed native window on Windows.
"""
from __future__ import annotations
import base64
from contextlib import contextmanager
import hashlib
import http.client
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.parse import urlsplit, urljoin
from pypdf import PdfReader
from websockets.sync.client import connect
from websockets.exceptions import WebSocketException

from catalogue_browser import (_browser_paths,_chrome_paths,_native_visible_browser_window,
    _browser_args,_start_owned_browser,
    _release_owned_browser,_port_from_profile,_local_page_socket,_PageCDP,_CDPError)
from documents import (checked_url, normalize_input_url, scribd_host, slideshare_host, SCRIBD_PAGE,
    PUBLIC_DOWNLOAD, PublicLinks, fetch, html_type, identify, Unavailable, MAX_SIZE,
    safe_name, name_for_url, Interrupted, PublicMethodNotOffered)
from image_discovery import parse_public_page
from legacy_page_merge import reassemble_printed_pages

STREAM_CHUNK=64*1024
MAX_WIRE=512*1024


def viewer_document_url(value):
    url=normalize_input_url(value)
    p=urlsplit(url)
    if slideshare_host(p.hostname):
        _ordinary_observation_identity(url)
        return url
    if not scribd_host(p.hostname) or not SCRIBD_PAGE.fullmatch(p.path) or p.query:
        raise ValueError('Use an ordinary Scribd document link for authorized viewer export.')
    return url


def _identity(value):
    return urlsplit(viewer_document_url(value)).path.split('/')[2]


def _same_document(value,expected):
    result=viewer_document_url(value)
    if _identity(result)!=expected:raise ValueError('Scribd viewer redirected to a different document.')
    return result


def _official_file_url(value,expected):
    url=checked_url(value);p=urlsplit(url)
    if not scribd_host(p.hostname) or p.query or not PUBLIC_DOWNLOAD.fullmatch(p.path) or p.path.split('/')[2]!=expected:
        raise ValueError('No explicit anonymous original download for the same Scribd document.')
    return url


def verify_anonymous_original(source,check,progress,rate=0,transport=fetch):
    """Only a public, same-ID official file download establishes the gate."""
    source=viewer_document_url(source);expected=_identity(source)
    doc_validator=lambda value:_same_document(value,expected)
    payload,mime,_,final=transport(source,check,lambda *_:None,rate,
                                 accept='text/html,application/xhtml+xml',url_validator=doc_validator)
    final=doc_validator(final)
    if not html_type(mime,payload):
        raise Unavailable('The regular Scribd viewer did not return a document page.')
    public=parse_public_page(payload,mime,check)
    parser=PublicLinks();parser.feed(payload.decode('utf-8','replace'));parser.close()
    candidates=[]
    for link in parser.links[:20]:
        try:
            candidate=_official_file_url(urljoin(final,link),expected)
            if candidate not in candidates:candidates.append(candidate)
        except ValueError:continue
    if not candidates:
        error=PublicMethodNotOffered if public.title.strip() and not public.malformed else Unavailable
        raise error('0.5 viewer export stopped: Scribd did not explicitly offer an anonymous original download for this document.')
    # Never retry other routes after an official link is denied. The ordinary
    # anonymous original must be a complete readable PDF before any rendering.
    download_validator=lambda value:_official_file_url(value,expected)
    data,mt,fn,download_final=transport(candidates[0],check,progress,rate,
                            accept='application/pdf',url_validator=download_validator)
    download_final=download_validator(download_final)
    if identify(data,mt,fn or download_final)!='pdf':
        raise Unavailable('Viewer export requires a public original PDF for completeness verification.')
    return final,data,safe_name(parser.title or name_for_url(final)),download_final


def _visible_status(page):
    # No document text is exported by this test. Only ordinary displayed page
    # count, loading/lock status and navigation identity are returned.
    expression=r"""(() => {
      const visible=e=>{if(!e || e.closest('[hidden],[inert],[aria-hidden="true"]'))return false;
        const r=e.getBoundingClientRect();if(!r.width||!r.height)return false;
        for(let a=e;a;a=a.parentElement){const s=getComputedStyle(a);
          if(s.display==='none'||s.visibility==='hidden'||s.visibility==='collapse'||Number(s.opacity)===0)return false;
          if(s.filter && s.filter!=='none' && /blur\(/i.test(s.filter))return false;
        }return true;};
      const pages=Array.from(document.querySelectorAll('.outer_page, [data-slide-number], .slide-container .slide'));
      const controls=Array.from(document.querySelectorAll('button,a,[role=dialog],h1,h2'));
      const blocked=controls.some(e=>visible(e)&&/upload (?:a document )?to download|start (?:a |your )?(?:\d+[- ]day )?free trial|(?:sign|log)[ -]?in to (?:download|print)|subscribe to (?:download|print)|need to download it|verify (?:that )?you are human/i.test((e.innerText||'').replace(/\s+/g,' ')))||
        /client challenge|access denied|just a moment|verify you are human/i.test(document.title)||
        Array.from(document.querySelectorAll('iframe[title*="captcha" i],iframe[title*="challenge" i],.paywall,.locked-page')).some(visible);
      return {url:location.href,ready:document.readyState,pages:pages.filter(visible).length,total:pages.length,blocked};
    })()"""
    result=page.command('Runtime.evaluate',{'expression':expression,'returnByValue':True},seconds=3)
    value=result.get('result',{}).get('value')
    if not isinstance(value,dict):raise Unavailable('The ordinary browser viewer is not readable.')
    return value


def _read_pdf_stream_to_file(page,handle,filename,check):
    """v0.5 read_pdf_stream_to_file port; bounded data and mandatory IO.close."""
    size=0
    try:
        with open(filename,'wb') as file_handle:
            for _ in range((MAX_SIZE//STREAM_CHUNK)*2+8):
                check()
                chunk=page.command('IO.read',{'handle':handle,'size':STREAM_CHUNK},seconds=5)
                encoded=chunk.get('data','')
                if not isinstance(encoded,str):raise Unavailable('Invalid browser PDF stream.')
                data=base64.b64decode(encoded,validate=True) if chunk.get('base64Encoded') else encoded.encode('utf-8')
                size+=len(data)
                if size>MAX_SIZE:raise Unavailable('Printed PDF exceeds 50 MB.')
                file_handle.write(data)
                if chunk.get('eof'):break
                if not data:raise Unavailable('The browser PDF stream stopped early.')
            else:raise Unavailable('Browser PDF stream exceeded its read limit.')
    finally:
        try:page.command('IO.close',{'handle':handle},seconds=2)
        except (TimeoutError,OSError,_CDPError,WebSocketException,ValueError):pass


class _ViewerPageCDP(_PageCDP):
    """Retain only HTTP status of the validated ordinary viewer document."""
    def __init__(self,ws,deadline,validate_url):
        super().__init__(ws,deadline)
        self.validate_url=validate_url

    def _event(self,event):
        if event.get('method')!='Network.responseReceived':return
        params=event.get('params',{})
        if not isinstance(params,dict) or params.get('type')!='Document':return
        response=params.get('response',{})
        if not isinstance(response,dict):return
        try:
            self.validate_url(response.get('url'))
            status=response.get('status')
            if type(status) in (int,float) and 100<=status<=599:self.http_status=int(status)
        except (TypeError,ValueError,OverflowError,AssertionError):pass


@contextmanager
def _ordinary_viewer_page(url,check,validate_url,*,visible,browsers=None,evidence=None):
    """Own one temporary profile and page, with no alternate navigation.

    Explicit browser binaries/headless are local test hooks only; production
    callers select installed stable Google Chrome and request its GUI window.
    """
    info={} if evidence is None else evidence
    info.update(browserMode='visible-chrome' if visible else 'headless-fixture',
                visibleWindowObserved=None,ordinaryNavigationAttempted=False,
                httpStatus=None)
    available=(_chrome_paths() if visible else _browser_paths()) if browsers is None else browsers
    if not available:raise Unavailable('Installed Google Chrome is required for visible viewer export.' if visible else 'No browser is available for the local fixture.')
    with tempfile.TemporaryDirectory(prefix='fsd-legacy-viewer-',ignore_cleanup_errors=True) as td:
        root=Path(td);profile=root/'profile';proc=None
        deadline=time.monotonic()+90
        try:
            check()
            flags=({'creationflags':getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0) |
                (0 if visible else getattr(subprocess,'CREATE_NO_WINDOW',0))} if os.name=='nt'
                else {'start_new_session':True})
            proc=_start_owned_browser(_browser_args(available[0],profile,visible),
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)
            startup=time.monotonic()+12;ws_url=None
            while proc.poll() is None and time.monotonic()<startup:
                check()
                if visible and os.name=='nt':
                    info['visibleWindowObserved']=_native_visible_browser_window(proc.pid)
                port=_port_from_profile(profile)
                if port and ws_url is None:
                    try:ws_url=_local_page_socket(port,.6)
                    except (OSError,http.client.HTTPException,ValueError):pass
                if ws_url and (not visible or os.name!='nt' or info['visibleWindowObserved'] is True):break
                time.sleep(.15)
            if not ws_url:raise Unavailable('The isolated Chrome browser could not start.')
            if visible and os.name=='nt' and info['visibleWindowObserved'] is not True:
                raise Unavailable('No native visible Chrome window was observed; viewer export stopped.')
            with connect(ws_url,proxy=None,compression=None,max_size=MAX_WIRE,open_timeout=2,
                         close_timeout=.2,ping_interval=None) as ws:
                page=_ViewerPageCDP(ws,deadline,validate_url)
                try:
                    page.command('Network.enable',seconds=2)
                    info['ordinaryNavigationAttempted']=True
                    nav=page.command('Page.navigate',{'url':url},seconds=15)
                    if nav.get('errorText'):raise Unavailable('Ordinary viewer navigation failed.')
                    yield page,root,proc,info
                finally:
                    info['httpStatus']=page.http_status
                    try:page.command('Browser.close',seconds=.5)
                    except (TimeoutError,OSError,WebSocketException,_CDPError,ValueError):pass
        except Interrupted:raise
        except Unavailable:raise
        except (OSError,ValueError,TimeoutError,WebSocketException,_CDPError,subprocess.SubprocessError) as exc:
            raise Unavailable('The isolated Chrome browser could not complete the ordinary viewer operation.') from exc
        finally:
            if proc is not None:_release_owned_browser(proc)


def _read_viewer_status(page,check,validate_url,until):
    """One read of ordinary public status; never read page content."""
    check()
    status=_visible_status(page)
    if status.get('blocked') or (page.http_status or 0)>=400:
        raise Unavailable('The ordinary viewer shows a download, login, or access restriction; no PDF printed.')
    if status.get('url')=='about:blank' and time.monotonic()<until:return None
    validate_url(status.get('url'))
    return status


def _render_normal_print(url,expected,check,validate_url,browsers=None,*,visible=True,evidence=None):
    """Normal print CSS only. Use ordinary visible viewer pages only.

    Installed stable Google Chrome is used in production. The optional browser
    and headless parameters are for project-owned local QA fixtures only; they
    are never sourced from a URL or exposed to the app API.
    """
    with _ordinary_viewer_page(url,check,validate_url,visible=visible,browsers=browsers,evidence=evidence) as (page,root,proc,info):
        until=time.monotonic()+25
        while True:
            status=_read_viewer_status(page,check,validate_url,until)
            if status and status.get('ready')=='complete':
                if expected is None and status.get('pages',0)>0:
                    time.sleep(.8)
                    again=_read_viewer_status(page,check,validate_url,until)
                    if again==status:break
                elif expected and status.get('pages')==expected and status.get('total')==expected:break
            if time.monotonic()>until:
                if expected is None and status and status.get('ready')=='complete' and status.get('total')==0 and page.http_status==200:
                    raise PublicMethodNotOffered('No printable viewer pages detected.')
                raise Unavailable('Viewer pages did not finish loading.')
            time.sleep(.2)
        if visible and os.name=='nt':
            info['visibleWindowObserved']=_native_visible_browser_window(proc.pid)
            if info['visibleWindowObserved'] is not True:
                raise Unavailable('The native Chrome window was lost before printing; no PDF printed.')
        # This is the 0.5 browser print mechanism, without removing
        # viewer styles, altering the DOM or isolating hidden pages.
        result=page.command('Page.printToPDF',{'landscape':False,'displayHeaderFooter':False,
            'printBackground':True,'scale':1,'preferCSSPageSize':True,
            'transferMode':'ReturnAsStream'},seconds=20)
        handle=result.get('stream')
        if not isinstance(handle,str) or not handle:raise Unavailable('The browser did not return a PDF stream.')
        output=root/'viewer.pdf';_read_pdf_stream_to_file(page,handle,output,check)
        data=output.read_bytes()
        _read_viewer_status(page,check,validate_url,until)
        if expected is None:
            count=len(PdfReader(io.BytesIO(data)).pages)
            if not count or count!=status['pages']:
                raise Unavailable('Print layout did not preserve the visible page count.')
            info.update(visiblePages=status['pages'],viewerSlots=status['total'])
            return data
        if identify(data)!='pdf' or len(PdfReader(io.BytesIO(data)).pages)!=expected:
            raise Unavailable('Printed PDF page count differs from the independently downloaded original.')
        return data


def _ordinary_observation_identity(source):
    """Restrict observation to a normal public result page, not preview routes."""
    value=checked_url(source);p=urlsplit(value)
    if p.query:raise ValueError('Use the ordinary result URL without a query.')
    if scribd_host(p.hostname) and SCRIBD_PAGE.fullmatch(p.path):
        return 'scribd',p.path.split('/')[2]
    if slideshare_host(p.hostname):
        match=re.fullmatch(r'/slideshow/[^/]+/([0-9]+)/?',p.path,re.I)
        if match:return 'slideshare',match[1]
    raise ValueError('Use an ordinary Scribd document or SlideShare slideshow result.')


def observe_public_viewer(source,check=lambda:None):
    """QA observation only, after a successful public catalogue search.

    Opens precisely one ordinary result page in visible isolated Chrome.
    Records navigation/access state, never prints, captures/saves content,
    reads document text, or establishes any download authorization.
    """
    identity=_ordinary_observation_identity(source)
    result={'platform':identity[0],'status':'unavailable','blocked':None,
            'visiblePageCount':None,'declaredPageCount':None,'captureVerified':False}
    def validator(value):
        if _ordinary_observation_identity(value)!=identity:
            raise ValueError('The ordinary viewer redirected to a different document.')
        return value
    try:
        with _ordinary_viewer_page(source,check,validator,visible=True,evidence=result) as (page,_,_,_):
            until=time.monotonic()+12
            while time.monotonic()<until:
                check()
                status=_visible_status(page)
                if status.get('blocked') or (page.http_status or 0)>=400:
                    result.update(status='access-restricted',blocked=True)
                    return result
                if status.get('url')=='about:blank':
                    time.sleep(.2);continue
                validator(status.get('url'))
                if status.get('ready')=='complete':
                    result.update(status='ordinary-navigation-complete',blocked=False)
                    # The existing page-count selector recognizes Scribd only.
                    # Do not invent a SlideShare count or equate a visible
                    # count with complete or authorized viewer pages.
                    if identity[0]=='scribd':
                        result.update(visiblePageCount=status.get('pages'),
                                      declaredPageCount=status.get('total'))
                    return result
                time.sleep(.2)
            result['status']='navigation-not-verified'
    except Interrupted:raise
    except (Unavailable,ValueError) as exc:
        result['reason']=str(exc)[:250]
    return result


def _text_identity(data,check):
    pages=[]
    for page in PdfReader(io.BytesIO(data)).pages:
        check()
        text=unicodedata.normalize('NFKC',page.extract_text() or '')
        text=''.join(text.split()).casefold()
        if not text:raise Unavailable('Textless pages cannot be independently matched to the viewer print; use the authorized original file.')
        pages.append(hashlib.sha256(text.encode()).hexdigest())
    return pages


def acquire_viewer_export(source,check,progress,rate=0,*,renderer=None):
    final=viewer_document_url(source)
    identity=_ordinary_observation_identity(final)
    def validator(value):
        if _ordinary_observation_identity(value)!=identity:
            raise ValueError('Viewer changed documents.')
        return value
    evidence={}
    data=(renderer or _render_normal_print)(final,None,check,validator,evidence=evidence)
    if identify(data)!='pdf':raise Unavailable('Invalid browser print.')
    pages=len(PdfReader(io.BytesIO(data)).pages)
    if not pages:raise Unavailable('Empty print.')
    data=reassemble_printed_pages(data,check)
    if len(data)>MAX_SIZE:raise Unavailable('Reassembled PDF exceeds 50 MB.')
    return data,'pdf',name_for_url(final)+' - viewer',dict(evidence,source=final,
        pages=pages,spooledPages=pages if pages>1 else 0,generatedSha256=hashlib.sha256(data).hexdigest(),matchedTextOrder=False)

def compare_after_conversion(source,data,check,rate):
    if not scribd_host(urlsplit(source).hostname):
        return 'Viewer copy. Full document not verified.'
    try:
        _,original,_,_=verify_anonymous_original(source,check,lambda *_:None,rate)
        if _text_identity(original,check)==_text_identity(data,check):
            return 'Viewer copy. Page text matches the original in order.'
        return 'Warning: viewer copy differs from the original.'
    except Interrupted:raise
    except Exception:
        return 'Viewer copy. Original unavailable for comparison or text not verifiable.'
