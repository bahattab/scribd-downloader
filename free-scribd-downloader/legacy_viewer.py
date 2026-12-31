"""Isolated browser session and v0.5 PDF stream reader used by ``viewer_engine``."""
from __future__ import annotations
import base64
from contextlib import contextmanager
import http.client
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.parse import urlsplit
from websockets.sync.client import connect
from websockets.exceptions import WebSocketException

from catalogue_browser import (_browser_args,_start_owned_browser,_release_owned_browser,
    _port_from_profile,_local_page_socket,_PageCDP,_CDPError)
from documents import (normalize_input_url, scribd_host, slideshare_host, SCRIBD_PAGE,
    Unavailable, MAX_SIZE, Interrupted)

STREAM_CHUNK=64*1024
MAX_WIRE=512*1024


class BrowserStalled(Unavailable):
    """The browser itself failed or stopped answering; a new one may work."""


def viewer_document_url(value):
    url=normalize_input_url(value)
    p=urlsplit(url)
    if slideshare_host(p.hostname):return url
    if not scribd_host(p.hostname) or not SCRIBD_PAGE.fullmatch(p.path) or p.query:
        raise ValueError('Use an ordinary Scribd document link for authorized viewer export.')
    return url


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
def _ordinary_viewer_page(url,check,validate_url,*,browsers,seconds=90,blocked=()):
    """Yield (page, folder) for one page in an owned headless browser.

    The profile is new, temporary and signed out, and is deleted afterwards.
    """
    with tempfile.TemporaryDirectory(prefix='fsd-legacy-viewer-',ignore_cleanup_errors=True) as td:
        root=Path(td);profile=root/'profile';proc=None
        deadline=time.monotonic()+seconds
        try:
            check()
            flags=({'creationflags':getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(subprocess,'CREATE_NO_WINDOW',0)}
                   if os.name=='nt' else {'start_new_session':True})
            # As in v0.5: a graphics driver must not be able to stop the export.
            argv=_browser_args(browsers[0],profile,False);argv.insert(-1,'--disable-gpu')
            proc=_start_owned_browser(argv,
                stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)
            startup=time.monotonic()+25;ws_url=None
            while ws_url is None and proc.poll() is None and time.monotonic()<startup:
                check()
                port=_port_from_profile(profile)
                if port:
                    try:ws_url=_local_page_socket(port,.6)
                    except (OSError,http.client.HTTPException,ValueError):pass
                if not ws_url:time.sleep(.15)
            if not ws_url:raise BrowserStalled('The isolated browser could not start.')
            with connect(ws_url,proxy=None,compression=None,max_size=MAX_WIRE,open_timeout=2,
                         close_timeout=.2,ping_interval=None) as ws:
                page=_ViewerPageCDP(ws,deadline,validate_url);page.check=check
                try:
                    page.command('Network.enable',seconds=2)
                    if blocked:page.command('Network.setBlockedURLs',{'urls':list(blocked)},seconds=2)
                    nav=page.command('Page.navigate',{'url':url},seconds=30)
                    if nav.get('errorText'):raise Unavailable('The document viewer could not be opened ('+str(nav['errorText'])[:60]+').')
                    yield page,root
                finally:
                    try:page.command('Browser.close',seconds=.5)
                    except (TimeoutError,OSError,WebSocketException,_CDPError,ValueError):pass
        except (Interrupted,Unavailable):raise
        except (OSError,ValueError,TimeoutError,WebSocketException,_CDPError,subprocess.SubprocessError) as exc:
            # A wrong page stays wrong; anything else can work in a new browser.
            kind=Unavailable if isinstance(exc,ValueError) else BrowserStalled
            raise kind('The isolated browser could not complete the export ('+(str(exc)[:120] or type(exc).__name__)+').') from exc
        finally:
            if proc is not None:_release_owned_browser(proc)
