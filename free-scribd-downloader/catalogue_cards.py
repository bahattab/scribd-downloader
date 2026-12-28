"""Read visible metadata from an ordinary public catalogue in a temporary browser."""
import http.client, os, subprocess, tempfile, time
from pathlib import Path
from websockets.sync.client import connect
from websockets.exceptions import WebSocketException
from catalogue_browser import (_browser_paths,_browser_args,_start_owned_browser,_release_owned_browser,
    _port_from_profile,_local_page_socket,_PageCDP,_CDPError)
from documents import Unavailable

_VISIBLE=r"""(() => {
 const visible=e=>{if(!e||e.closest('[hidden],[inert],[aria-hidden="true"],.sr-only,.visually-hidden'))return false;
  const r=e.getBoundingClientRect();if(!r.width||!r.height)return false;
  for(let a=e;a;a=a.parentElement){const s=getComputedStyle(a);
   if(s.display==='none'||s.visibility==='hidden'||s.visibility==='collapse'||s.opacity==='0')return false;}
  return true;};
 const blocked=/client challenge|access denied|just a moment|verify (?:that )?you are human/i.test(document.title)||
   [...document.querySelectorAll('h1,h2,[role="dialog"],iframe[title*="captcha" i],iframe[title*="challenge" i]')].some(e=>visible(e)&&/captcha|client challenge|access denied|verify (?:that )?you are human|sign in to (?:search|continue)|log in to (?:search|continue)/i.test((e.innerText||e.title||'').slice(0,512)));
 const links=blocked?[]:[...document.querySelectorAll('a[href]')].filter(visible).slice(0,450).map(a=>({url:a.href.slice(0,2048),title:(a.getAttribute('aria-label')||a.innerText||a.title||[...a.querySelectorAll('img[alt]')].filter(visible).map(i=>i.alt).join(' ')).trim().slice(0,300)}));
 return {url:location.href,blocked,ready:document.readyState,links};
})()"""

def render_cards(url,validate,project,*,browsers=None):
    available=_browser_paths() if browsers is None else browsers
    if not available:return None
    deadline=time.monotonic()+25
    with tempfile.TemporaryDirectory(prefix='fsd-content-search-',ignore_cleanup_errors=True) as name:
        profile=Path(name)/'profile';proc=None;navigated=False
        try:
            flags=({'creationflags':getattr(subprocess,'CREATE_NEW_PROCESS_GROUP',0)|getattr(subprocess,'CREATE_NO_WINDOW',0)} if os.name=='nt' else {'start_new_session':True})
            proc=_start_owned_browser(_browser_args(available[0],profile,False),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**flags)
            ws_url=None;startup=time.monotonic()+8
            while proc.poll() is None and time.monotonic()<startup:
                port=_port_from_profile(profile)
                if port:
                    try:ws_url=_local_page_socket(port,.6)
                    except (OSError,http.client.HTTPException,ValueError):pass
                    if ws_url:break
                time.sleep(.15)
            if not ws_url:return None
            with connect(ws_url,proxy=None,compression=None,max_size=2*1024*1024,open_timeout=2,close_timeout=.2,ping_interval=None) as ws:
                page=_PageCDP(ws,deadline)
                try:
                    navigated=True
                    try:nav=page.command('Page.navigate',{'url':url},seconds=8)
                    except TimeoutError:nav={}
                    if nav.get('errorText'):raise Unavailable('Ordinary public search navigation did not load.')
                    while time.monotonic()<deadline-1:
                        js=page.command('Runtime.evaluate',{'expression':_VISIBLE,'returnByValue':True},seconds=2)
                        val=js.get('result',{}).get('value',{})
                        if val.get('url')=='about:blank':time.sleep(.25);continue
                        validate(val.get('url'))
                        if val.get('blocked'):raise Unavailable('Official search displayed a challenge; stopped.')
                        rows=project(val.get('links',[]))
                        if rows:return rows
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
