"""Local application server and desktop-window launcher."""
import argparse, base64, json, secrets, threading, sys, os, subprocess, webbrowser, signal, mimetypes, time, select
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,unquote,parse_qs,quote
from manager import ManagerClosed, TransferManager,fixture_pdf,MAX_SIZE
from documents import safe_name, VERSION
from content_search import search_public_content
from image_import import images_to_pdf, MAX_IMAGE_COUNT, MAX_IMAGE_INPUT_BYTES
from browser_handoff import BrowserHandoffs, extension_origin
from catalogue_browser import stop_owned_catalogue_browsers
from clipboard_links import windows_clipboard_links, watch_clipboard
from desktop_runtime import (RUNTIME_FILE, RuntimeLog, DesktopLeases, desktop_evidence, notify,
                             prepare_stdio, prove, verified_endpoint, write_endpoint, raise_clipboard_window)
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))

def make_server(manager, port=0, runtime_secret=None, desktop_window=False):
    token=secrets.token_urlsafe(32)
    leases=DesktopLeases() if desktop_window else None
    handoffs=BrowserHandoffs(manager._store_search_result)
    extension_folder=(Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else ROOT)/'browser-extension'
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def respond(self,code,body,mime='application/json; charset=utf-8',headers=None):
            self.discard_body()
            if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
            self.send_response(code);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            for k,v in (headers or {}).items():self.send_header(k,v)
            self.end_headers();self.wfile.write(body)
        def allowed(self,write=False):
            host=f'127.0.0.1:{self.server.server_port}'
            if self.headers.get('Host')!=host or self.headers.get('Sec-Fetch-Site')=='cross-site':return False
            if write and (self.headers.get('Origin')!=f'http://{host}' or not secrets.compare_digest(self.headers.get('X-FSD-Token',''),token)):return False
            return True
        def do_GET(self):
            if not self.allowed():return self.respond(403,{'error':'Request rejected.'})
            p=urlsplit(self.path).path
            if p=='/api/session':return self.respond(200,{'token':token, **({'desktopLease':True} if leases else {})})
            if p=='/api/state':return self.respond(200,manager.snapshot())
            if p=='/api/health':return self.respond(200,{'status':'ok','version':VERSION})
            if p=='/api/runtime-proof':
                proof=prove(runtime_secret,self.headers.get('X-FSD-Challenge',''))
                return self.respond(200,{'proof':proof}) if proof else self.respond(403,{'error':'Request rejected.'})
            assets={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if p in assets:
                f=ROOT/'web'/assets[p];return self.respond(200,f.read_bytes(),mimetypes.guess_type(f.name)[0]+'; charset=utf-8')
            return self.respond(404,{'error':'Not found.'})
        def body(self,limit):
            if self.headers.get('Transfer-Encoding'):raise ValueError('Chunked input is not accepted.')
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=limit:raise ValueError('Invalid request size.')
            self.body_seen=True
            data=self.rfile.read(size)
            if len(data)!=size:raise ValueError('Incomplete request.')
            return data
        def discard_body(self):
            """Read a small refused body: closing with unread data can cancel the reply on Windows."""
            if self.command!='POST' or getattr(self,'body_seen',False):return
            self.body_seen=True
            try:
                left=min(int(self.headers.get('Content-Length','0')),65536);self.connection.settimeout(1)
                while left>0:
                    data=self.rfile.read1(left)
                    if not data:break
                    left-=len(data)
            except (OSError,ValueError):pass
        def extension_headers(self):
            origin=self.headers.get('Origin')
            if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}' or not extension_origin(origin):
                return None
            return {'Access-Control-Allow-Origin':origin,'Vary':'Origin'}
        def do_OPTIONS(self):
            h=self.extension_headers() if urlsplit(self.path).path=='/api/browser-handoff' else None
            requested={v.strip().lower() for v in self.headers.get('Access-Control-Request-Headers','').split(',') if v.strip()}
            if h is None or self.headers.get('Access-Control-Request-Method')!='POST' or not requested.issubset({'content-type'}):
                return self.respond(403,{'error':'Request rejected.'})
            h.update({'Access-Control-Allow-Methods':'POST','Access-Control-Allow-Headers':'Content-Type'})
            if self.headers.get('Access-Control-Request-Private-Network')=='true':h['Access-Control-Allow-Private-Network']='true'
            return self.respond(204,b'',headers=h)
        def desktop_stream(self):
            if leases is None:return self.respond(404,{'error':'Desktop lifecycle is not enabled.'})
            if not leases.acquire():return self.respond(409,{'error':'Desktop connection limit reached or shutting down.'})
            try:
                # A close-delimited HTTP response remains open while this UI
                # exists. Browser connection teardown, not timer scheduling,
                # ties the desktop engine's lifetime to the real page.
                self.connection.settimeout(2)
                self.send_response(200)
                self.send_header('Content-Type','text/plain; charset=utf-8')
                self.send_header('Cache-Control','no-store')
                self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Connection','close')
                self.end_headers()
                while not leases.stopped.is_set():
                    self.wfile.write(b'.\n');self.wfile.flush()
                    # A readable socket here means peer EOF, abort or
                    # unexpected input; there is no second request on this
                    # close-delimited response. Also detect crashed clients
                    # via the next write if a socket reports no readable EOF.
                    if select.select([self.connection],[],[],1)[0]:break
            except (OSError,ValueError):
                pass
            finally:
                self.close_connection=True
                leases.release()
        def do_POST(self):
            if getattr(manager,'closed',False) or (leases and leases.stopped.is_set()):return self.respond(503,{'error':'Desktop engine is shutting down.'})
            if urlsplit(self.path).path=='/api/browser-handoff':
                h=self.extension_headers()
                if h is None:return self.respond(403,{'error':'Request rejected.'})
                try:
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('JSON required.')
                    return self.respond(200,handoffs.submit(json.loads(self.body(250000))),headers=h)
                except Exception as e:return self.respond(400,{'error':str(e)[:400] or type(e).__name__},headers=h)
            if not self.allowed(True):return self.respond(403,{'error':'Request rejected.'})
            try:
                p=urlsplit(self.path).path
                if p=='/api/import':
                    data=self.body(MAX_SIZE);q=parse_qs(urlsplit(self.path).query);result=manager.add([],q.get('format',[]),q.get('category',[''])[0],q.get('folder',[''])[0],q.get('authorized')==['true'],q.get('paused')==['true'],local=(unquote(self.headers.get('X-Filename','document.pdf')),data))
                elif p=='/api/import-images':
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('JSON required.')
                    v=json.loads(self.body(4*((MAX_IMAGE_INPUT_BYTES+2)//3)+50000))
                    if v.get('authorized') is not True:raise ValueError('Confirm that you own or have permission to use these images.')
                    files=v.get('files')
                    if not isinstance(files,list) or not 1<=len(files)<=MAX_IMAGE_COUNT:raise ValueError('Select 1–50 PNG/JPEG images.')
                    images=[];total=0
                    for entry in files:
                        if not isinstance(entry,dict) or not isinstance(entry.get('name'),str) or not isinstance(entry.get('data'),str):raise ValueError('Invalid image entry.')
                        payload=base64.b64decode(entry['data'],validate=True);total+=len(payload)
                        if total>MAX_IMAGE_INPUT_BYTES:raise ValueError('Image inputs exceed 50 MB.')
                        images.append((entry['name'],payload))
                    pdf=images_to_pdf(images)
                    result=manager.add([],['pdf'],'Local images',v.get('folder',''),True,v.get('paused',False),local=(safe_name(v.get('title') or 'Local images')+'.pdf',pdf))
                else:
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('JSON required.')
                    v=json.loads(self.body(1200000 if p=='/api/image-urls' else 800000 if p=='/api/action' else 250000));
                    if p=='/api/desktop-lease':
                        if v!={}:raise ValueError('Invalid desktop lease request.')
                        return self.desktop_stream()
                    elif p=='/api/add':result=manager.add(v.get('urls'),v.get('formats'),v.get('category',''),v.get('folder',''),v.get('authorized'),v.get('paused',False),official=v.get('official',False),image_ocr=v.get('imageOcr'),legacy_viewer=v.get('legacyViewer',False))
                    elif p=='/api/image-urls':result=manager.add_image_urls(v.get('urls'),v.get('title'),v.get('folder',''),v.get('authorized'),v.get('paused',False),v.get('expectedPages'),v.get('ocr'),v.get('formats'))
                    elif p=='/api/edit-job':result=manager.edit_job(v)
                    elif p=='/api/clipboard-links':
                        if v!={}:raise ValueError('Invalid clipboard-link request.')
                        try:result={'links':windows_clipboard_links()}
                        except (OSError,ValueError):result={'links':[]}
                    elif p=='/api/clipboard-watch':
                        if not isinstance(v,dict) or set(v)!={'cursor'} or (v['cursor'] is not None and (type(v['cursor']) is not int or not 0<=v['cursor']<=0xffffffff)):
                            raise ValueError('Invalid clipboard cursor.')
                        result=watch_clipboard(v['cursor'],lambda: manager.settings.get('clipboardMonitor') is True and not manager.closed)
                    elif p=='/api/clipboard-focus':
                        if v!={}:raise ValueError('Invalid clipboard focus request.')
                        result={'focused':bool(desktop_window and manager.settings.get('clipboardMonitor') and raise_clipboard_window())}
                    elif p=='/api/podcast-preview':result=manager.preview_podcasts(v.get('url'))
                    elif p=='/api/content-search':result=search_public_content(v.get('query'),v.get('platform','all'),v.get('index',True),visible_chrome=v.get('visibleChrome',True))
                    elif p=='/api/podcast-search':result=manager.search_podcasts(v.get('query'),v.get('kind','all'),v.get('page',1),v.get('source','auto'),v.get('visible',False))
                    elif p=='/api/browser-handoff-start':result=handoffs.start(v.get('query'),v.get('kind','all'),v.get('page',1),self.server.server_port,extension_folder)
                    elif p=='/api/browser-handoff-status':result=handoffs.status(v.get('token'))
                    elif p=='/api/browser-handoff-cancel':result=handoffs.cancel(v.get('token'))
                    elif p=='/api/podcast-search-preview':result=manager.preview_search_podcast(v.get('ticket'),v.get('index'))
                    elif p=='/api/podcast-add':result=manager.add_podcasts(v.get('ticket'),v.get('indices'),v.get('folder',''),v.get('authorized'),v.get('paused',False),all_episodes=v.get('all',False),identity_confirmed=v.get('identityConfirmed',False))
                    elif p=='/api/demo':result=manager.add([],v.get('formats',['pdf','docx','txt']),'Local samples',v.get('folder',''),True,local=('Local test document.pdf',fixture_pdf()))
                    elif p=='/api/action':result={'count':manager.action(v.get('action'),v.get('ids'),v.get('value'))}
                    elif p=='/api/settings':result=manager.update_settings(v)
                    elif p=='/api/open':manager.open_path(v['id'],v.get('index'));result={'ok':True}
                    elif p=='/api/pick-folder':
                        import tkinter as tk
                        from tkinter import filedialog
                        root=tk.Tk();root.withdraw();root.attributes('-topmost',True)
                        try:folder=filedialog.askdirectory(parent=root,initialdir=manager.settings['folder'])
                        finally:root.destroy()
                        result={'folder':folder}
                    elif p=='/api/shutdown':threading.Thread(target=self.server.shutdown,daemon=True).start();result={'ok':True}
                    else:return self.respond(404,{'error':'Not found.'})
                return self.respond(200,result)
            except ManagerClosed as e:return self.respond(503,{'error':str(e)})
            except Exception as e:return self.respond(400,{'error':str(e)[:400] or type(e).__name__})
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.daemon_threads=True;server.desktop_leases=leases;return server

def launch(url):
    if os.name=='nt':
        for base in [os.environ.get('ProgramFiles(x86)'),os.environ.get('ProgramFiles'),os.environ.get('LOCALAPPDATA')]:
            if not base or not Path(base).is_absolute():continue
            edge=Path(base)/'Microsoft/Edge/Application/msedge.exe'
            if edge.is_file():
                try:subprocess.Popen([str(edge),'--app='+url],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));return True
                except OSError:continue
    try:return bool(webbrowser.open(url))
    except (OSError,webbrowser.Error):return False

def self_test(report):
    """Run the real loopback API, queue, conversion and packaged assets in isolation."""
    import tempfile, urllib.request, urllib.error
    from pypdf import PdfReader
    from docx import Document
    checks={}
    result={'version':VERSION,'ok':False,'checks':checks,'desktop_engine':desktop_evidence()}
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-self-test-') as temp:
            base=Path(temp);out=base/'outputs';out.mkdir()
            manager=TransferManager(base/'state',default_folder=out)
            server=make_server(manager)
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            origin=f'http://127.0.0.1:{server.server_port}'
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def get(path):
                with opener.open(origin+path,timeout=15) as response:return response.read()
            def post(path,data,token=''):
                req=urllib.request.Request(origin+path,data=json.dumps(data).encode(),headers={'Origin':origin,'Content-Type':'application/json','X-FSD-Token':token})
                with opener.open(req,timeout=15) as response:return json.load(response)
            try:
                checks['health']=json.loads(get('/api/health'))=={'status':'ok','version':VERSION}
                checks['assets']=all(len(get(path))>100 for path in ('/','/app.js','/style.css'))
                try:post('/api/demo',{})
                except urllib.error.HTTPError as error:checks['write_token_rejected']=error.code==403
                token=json.loads(get('/api/session'))['token']
                ids=post('/api/demo',{'formats':['pdf','docx','txt']},token)['ids']
                deadline=time.monotonic()+45
                while time.monotonic()<deadline:
                    job=next(j for j in json.loads(get('/api/state'))['jobs'] if j['id']==ids[0])
                    if job['status'] in ('Completed','Partial','Failed','Unavailable','Cancelled'):break
                    time.sleep(.2)
                checks['queue_completed']=job['status']=='Completed'
                files={o['format']:Path(o['path']) for o in job['outputs']}
                checks['pdf']='Original sample content' in PdfReader(files['pdf']).pages[0].extract_text()
                checks['docx']='Original sample content' in ' '.join(p.text for p in Document(files['docx']).paragraphs)
                checks['txt']='Original sample content' in files['txt'].read_text(encoding='utf-8-sig')
                result['ok']=len(checks)==7 and all(checks.values()) and (os.name!='nt' or not result['desktop_engine']['frozen'] or result['desktop_engine'].get('windowless') is True)
            finally:
                server.shutdown();server.server_close();worker.join(5);manager.close()
    except Exception as error:
        import traceback;traceback.print_exc()
        result['error']=type(error).__name__
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result),flush=True)
    return 0 if result['ok'] else 1

def main():
    windowless=prepare_stdio()
    ap=argparse.ArgumentParser();ap.add_argument('--data-dir',type=Path);ap.add_argument('--port',type=int,default=0);ap.add_argument('--no-browser',action='store_true');ap.add_argument('--self-test',type=Path,metavar='REPORT');ap.add_argument('--offline-self-test',type=Path,metavar='REPORT');ap.add_argument('--office-worker',nargs=3,help=argparse.SUPPRESS);args=ap.parse_args()
    if args.office_worker:
        from converters import office_worker
        return office_worker(*args.office_worker)
    if args.self_test:return self_test(args.self_test)
    if args.offline_self_test:
        from offline_self_test import run
        return run(args.offline_self_test)
    base=args.data_dir or (Path(os.environ.get('LOCALAPPDATA',Path.home()/'.local/share'))/'FreeScribdDownloader-0.6')
    try:
        base.mkdir(parents=True,exist_ok=True)
        # Prevent concurrent queue writers. The OS also releases a crashed
        # process's lock; the endpoint file alone never implies it is running.
        lock=(base/'run.lock').open('a+b')
        if lock.tell()==0:lock.write(b'0');lock.flush()
        lock.seek(0)
    except OSError:
        notify('Unable to open the local queue directory.',windowless and not args.no_browser);return 1
    try:
        if os.name=='nt':
            import msvcrt;msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl;fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        lock.close()
        # A duplicate noninteractive engine always fails. A second desktop
        # click may reopen a still-running engine (e.g. during reload grace).
        if not args.no_browser:
            for _ in range(3):
                existing=verified_endpoint(base)
                if existing:
                    if launch(existing):return 0
                    break
                time.sleep(.25)
        notify('Free Scribd Downloader is already running for this queue. Open the existing window or use Exit before launching again.',windowless and not args.no_browser)
        return 2
    manager=server=timer=runtime_log=lease_worker=None
    failed_launch=threading.Event()
    result=0
    try:
        runtime_log=RuntimeLog(base)
        runtime_log.event('engine-starting')
        secret=secrets.token_hex(32)
        manager=TransferManager(base);server=make_server(manager,args.port,runtime_secret=secret,desktop_window=not args.no_browser)
        url=f'http://127.0.0.1:{server.server_port}/'
        write_endpoint(base,server.server_port,secret)
        print('Free Scribd Downloader '+VERSION+' • '+url,flush=True)
        runtime_log.event('engine-ready')
        if not args.no_browser:
            lease_worker=threading.Thread(target=server.desktop_leases.watch,args=(server.shutdown,runtime_log),daemon=True);lease_worker.start()
            def open_ui():
                try:
                    opened=launch(url)
                except Exception as exc:
                    runtime_log.event('desktop-launch-failed',exc);opened=False
                if not opened:
                    failed_launch.set();runtime_log.event('desktop-window-unavailable')
                    notify('Unable to open the application window. Check the default web browser and try again.',windowless)
                    server.shutdown()
            timer=threading.Timer(.25,open_ui);timer.daemon=True;timer.start()
        server.serve_forever(poll_interval=.25)
        if failed_launch.is_set():result=1
    except KeyboardInterrupt:pass
    except Exception as exc:
        result=1
        if runtime_log:runtime_log.event('engine-failed',exc)
        if not windowless:
            import traceback;traceback.print_exc()
        notify('Free Scribd Downloader could not start or stopped unexpectedly. See runtime.log in the local queue folder.',windowless and not args.no_browser)
    finally:
        if timer:timer.cancel()
        try:
            if manager:manager.begin_close()
            if server:
                if server.desktop_leases:server.desktop_leases.stop()
                server.server_close()
            if lease_worker:lease_worker.join(2)
            if server:stop_owned_catalogue_browsers()
            if manager:manager.close()
        finally:
            try:(base/RUNTIME_FILE).unlink(missing_ok=True)
            except OSError:
                if runtime_log:runtime_log.event('runtime-metadata-cleanup-failed')
            lock.close()
            if runtime_log:
                runtime_log.event('engine-stopped');runtime_log.close()
    return result
if __name__=='__main__':raise SystemExit(main())
