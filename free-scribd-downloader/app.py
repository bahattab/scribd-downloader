"""Local application server and desktop-window launcher."""
import argparse, base64, json, secrets, threading, sys, os, subprocess, webbrowser, signal, mimetypes, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,unquote,parse_qs,quote
from manager import TransferManager,fixture_pdf,MAX_SIZE
from documents import safe_name
from image_import import images_to_pdf, MAX_IMAGE_COUNT, MAX_IMAGE_INPUT_BYTES
ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent));VERSION='0.6.10'

def make_server(manager, port=0):
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def respond(self,code,body,mime='application/json; charset=utf-8',headers=None):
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
            if p=='/api/session':return self.respond(200,{'token':token})
            if p=='/api/state':return self.respond(200,manager.snapshot())
            if p=='/api/health':return self.respond(200,{'status':'ok','version':VERSION})
            assets={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}
            if p in assets:
                f=ROOT/'web'/assets[p];return self.respond(200,f.read_bytes(),mimetypes.guess_type(f.name)[0]+'; charset=utf-8')
            return self.respond(404,{'error':'Not found.'})
        def body(self,limit):
            if self.headers.get('Transfer-Encoding'):raise ValueError('Chunked input is not accepted.')
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=limit:raise ValueError('Invalid request size.')
            data=self.rfile.read(size)
            if len(data)!=size:raise ValueError('Incomplete request.')
            return data
        def do_POST(self):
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
                    v=json.loads(self.body(800000 if p=='/api/action' else 250000));
                    if p=='/api/add':result=manager.add(v.get('urls'),v.get('formats'),v.get('category',''),v.get('folder',''),v.get('authorized'),v.get('paused',False),official=v.get('official',False))
                    elif p=='/api/podcast-preview':result=manager.preview_podcasts(v.get('url'))
                    elif p=='/api/podcast-search':result=manager.search_podcasts(v.get('query'),v.get('kind','all'),v.get('page',1),v.get('source','auto'),v.get('visible',False))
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
            except Exception as e:return self.respond(400,{'error':str(e)[:400] or type(e).__name__})
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.daemon_threads=True;return server

def launch(url):
    if os.name=='nt':
        for base in [os.environ.get('ProgramFiles(x86)',''),os.environ.get('ProgramFiles',''),os.environ.get('LOCALAPPDATA','')]:
            edge=Path(base)/'Microsoft/Edge/Application/msedge.exe'
            if edge.is_file():subprocess.Popen([str(edge),'--app='+url]);return
    webbrowser.open(url)

def self_test(report):
    """Run the real loopback API, queue, conversion and packaged assets in isolation."""
    import tempfile, urllib.request, urllib.error
    from pypdf import PdfReader
    from docx import Document
    checks={}
    result={'version':VERSION,'ok':False,'checks':checks}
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
                result['ok']=len(checks)==7 and all(checks.values())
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
    ap=argparse.ArgumentParser();ap.add_argument('--data-dir',type=Path);ap.add_argument('--port',type=int,default=0);ap.add_argument('--no-browser',action='store_true');ap.add_argument('--self-test',type=Path,metavar='REPORT');args=ap.parse_args()
    if args.self_test:return self_test(args.self_test)
    base=args.data_dir or (Path(os.environ.get('LOCALAPPDATA',Path.home()/'.local/share'))/'FreeScribdDownloader-0.6')
    base.mkdir(parents=True,exist_ok=True)
    # Prevent concurrent writers; OS releases the lock when the process exits.
    lock=(base/'run.lock').open('a+b');lock.write(b'0');lock.flush();lock.seek(0)
    try:
        if os.name=='nt':
            import msvcrt;msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl;fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:print('Free Scribd Downloader is already running for this queue.');return 2
    manager=TransferManager(base);server=make_server(manager,args.port);url=f'http://127.0.0.1:{server.server_port}/';print('Free Scribd Downloader '+VERSION+' • '+url,flush=True)
    if not args.no_browser:threading.Timer(.25,launch,args=(url,)).start()
    try:server.serve_forever(poll_interval=.25)
    except KeyboardInterrupt:pass
    finally:server.server_close();manager.close();lock.close()
    return 0
if __name__=='__main__':raise SystemExit(main())
