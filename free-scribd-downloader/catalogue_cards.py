"""Read visible metadata from an ordinary public catalogue in a temporary browser."""
import http.client, os, subprocess, tempfile, time, threading
from pathlib import Path
from websockets.sync.client import connect
from websockets.exceptions import WebSocketException
from catalogue_browser import (_browser_paths,_browser_args,_start_owned_browser,_release_owned_browser,
    _port_from_profile,_local_page_socket,_PageCDP,_CDPError,_chrome_paths,_native_visible_browser_window)
from documents import Unavailable

_VISIBLE=r"""(() => {
 const visible=e=>{if(!e||e.closest('[hidden],[inert],[aria-hidden="true"],.sr-only,.visually-hidden'))return false;
  const r=e.getBoundingClientRect();if(!r.width||!r.height)return false;
  for(let a=e;a;a=a.parentElement){const s=getComputedStyle(a);
   if(s.display==='none'||s.visibility==='hidden'||s.visibility==='collapse'||s.opacity==='0')return false;}
  return true;};
 const blocked=/client challenge|access denied|just a moment|verify (?:that )?you are human/i.test(document.title)||
   [...document.querySelectorAll('h1,h2,[role="dialog"],iframe[title*="captcha" i],iframe[title*="challenge" i]')].some(e=>visible(e)&&/captcha|client challenge|access denied|verify (?:that )?you are human|sign in to (?:search|continue)|log in to (?:search|continue)/i.test((e.innerText||e.title||'').slice(0,512)));
 const links=blocked?[]:[...document.querySelectorAll('a[href]')].filter(visible).slice(0,450).map(a=>({url:a.href.slice(0,2048),title:(a.innerText.trim()||a.title||a.getAttribute('aria-label')||[...a.querySelectorAll('img[alt]')].filter(visible).map(i=>i.alt).join(' ')).trim().slice(0,300)}));
 return {url:location.href,blocked,ready:document.readyState,links};
})()"""

_STARTUP_LOCK=threading.Lock()

class _SearchPageCDP(_PageCDP):
    def __init__(self,ws,end,validate):
        super().__init__(ws,end);self.validate=validate
    def _event(self,event):
        # Only retain status of the validated public search document, never
        # content or network headers. The Everand-only matcher in _PageCDP
        # expects a different URL representation.
        if event.get('method')!='Network.responseReceived':return
        params=event.get('params',{})
        if not isinstance(params,dict) or params.get('type')!='Document':return
        response=params.get('response',{})
        if not isinstance(response,dict):return
        try:
            self.validate(response.get('url'))
            status=response.get('status')
            if type(status) in (int,float) and 100<=status<=599:self.http_status=int(status)
        except (ValueError,TypeError,OverflowError,AssertionError):pass


def _attempt(browser,url,validate,project,*,visible=False,evidence=None):
    if evidence is None:evidence={}
    evidence.update(headless=not visible,navigationStarted=False,visibleWindowObserved=None)
    with tempfile.TemporaryDirectory(prefix='fsd-content-search-',ignore_cleanup_errors=True) as name:
        profile=Path(name)/'profile';proc=None;navigated=False
        try:
            flags=({'creationflags':getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)|(0 if visible else getattr(subprocess,'CREATE_NO_WINDOW',0))} if os.name=='nt' else {'start_new_session':True})
            # Serialise only process startup, not catalogue navigation. Never
            # retry a site after a challenge or a navigation attempt.
            with _STARTUP_LOCK:
                proc=_start_owned_browser(_browser_args(browser,profile,visible),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)
                ws_url=None;startup=time.monotonic()+25
                while proc.poll() is None and time.monotonic()<startup:
                    port=_port_from_profile(profile)
                    if port and not ws_url:
                        try:ws_url=_local_page_socket(port,.6)
                        except (OSError,http.client.HTTPException,ValueError):pass
                    if ws_url:
                        window=_native_visible_browser_window(proc.pid) if visible else None
                        evidence['visibleWindowObserved']=window
                        if not visible or os.name!='nt' or window is True:break
                    time.sleep(.15)
                if not ws_url or (visible and os.name=='nt' and evidence['visibleWindowObserved'] is not True):
                    evidence['startupReason']='No isolated Chrome debugging page or visible native window.'
                    return None
            deadline=time.monotonic()+25
            with connect(ws_url,proxy=None,compression=None,max_size=2*1024*1024,open_timeout=2,close_timeout=.2,ping_interval=None) as ws:
                page=_SearchPageCDP(ws,deadline,validate)
                try:
                    page.command('Network.enable',seconds=2)
                    navigated=True;evidence['navigationStarted']=True
                    try:nav=page.command('Page.navigate',{'url':url},seconds=8)
                    except TimeoutError:nav={}
                    if nav.get('errorText'):raise Unavailable('Ordinary public search navigation did not load.')
                    while time.monotonic()<deadline-1:
                        js=page.command('Runtime.evaluate',{'expression':_VISIBLE,'returnByValue':True},seconds=2)
                        val=js.get('result',{}).get('value',{})
                        if val.get('url')=='about:blank':time.sleep(.25);continue
                        if val.get('blocked') or page.http_status in (401,403,429,451):
                            raise Unavailable('Official search displayed a challenge or access restriction; stopped.')
                        validate(val.get('url'))
                        rows=project(val.get('links',[]))
                        if rows:
                            if visible and os.name=='nt':
                                evidence['visibleWindowObserved']=_native_visible_browser_window(proc.pid)
                                if evidence['visibleWindowObserved'] is not True:raise Unavailable('The visible Chrome window closed or was hidden before search results were returned.')
                            return rows
                        time.sleep(.5)
                    return []
                finally:
                    try:page.command('Browser.close',seconds=.3)
                    except (TimeoutError,WebSocketException,OSError,_CDPError,ValueError):pass
        except Unavailable:raise
        except (OSError,ValueError,TimeoutError,TypeError,WebSocketException,_CDPError,subprocess.SubprocessError) as exc:
            if navigated:raise Unavailable('Ordinary public browser search did not complete.') from exc
            return None
        finally:
            if proc is not None:_release_owned_browser(proc)

def render_cards(url,validate,project,*,browsers=None,visible=False,evidence=None):
    if type(visible) is not bool:raise ValueError('Invalid visible Chrome option.')
    if evidence is None:evidence={}
    available=(_chrome_paths() if visible else _browser_paths()) if browsers is None else browsers
    evidence.update(chrome=bool(visible and browsers is None and available),headless=not visible,
                    visibleWindowObserved=None,navigationStarted=False)
    if not available:
        evidence['startupReason']='Google Chrome is not installed.' if visible else 'No installed browser.'
        return None
    # A second installed browser is tried only when the first could not start
    # and no site navigation occurred. No challenge retries or identity changes.
    for browser in (available[:2] if len(available)>1 else available*2):
        result=_attempt(browser,url,validate,project,visible=visible,evidence=evidence)
        if result is not None:
            evidence.pop("startupReason",None)
            return result
        if evidence.get("navigationStarted"):break
    return None

