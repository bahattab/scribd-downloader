"""Authorization-respecting document acquisition and conversion."""
from __future__ import annotations
import http.client, socket, ssl, ipaddress, re, time, zipfile, io, shutil, subprocess, os, tempfile, signal, sys
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, unquote, quote
from email.message import Message
from xml.etree import ElementTree as ET

MAX_SIZE = 50 * 1024 * 1024
EXTS = {'pdf','docx','txt','pptx'}
FORMATS = {'pdf','docx','txt'}
DOCUMENT_MIME = {
    'application/pdf','application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.openxmlformats-officedocument.presentationml.presentation','text/plain',
}
SCRIBD_PAGE = re.compile(r'/(?:doc|document|presentation)/[0-9]+(?:/[^?#]*)?/?',re.I)
SCRIBD_HOST = re.compile(r'(?:www\.|[a-z]{2}(?:-[a-z]{2})?\.)?scribd\.com',re.I)
PUBLIC_DOWNLOAD = re.compile(r'/download(?:s)?/[0-9]+(?:/[^?#]*)?/?',re.I)
BLOCKED_ROUTE = re.compile(r'(?:^|/)(?:embeds?|preview|reader|read|api|login|log-in|sign-in|signin|signup|sign-up|subscribe|subscription|checkout|account|captcha|challenge|paywall)(?:/|$)',re.I)
DOWNLOAD_LABEL = re.compile(r'\bdownload\b|تنزيل|تحميل|\bdescargar\b|\bbaixar\b|télécharger|herunterladen|\bunduh\b',re.I)
AUTH_LABEL = re.compile(r'\b(?:sign[ -]?in|log[ -]?in|subscribe|subscription|membership|unlock|premium|preview|captcha)\b|تسجيل الدخول|اشتراك|معاينة',re.I)

def scribd_host(host):
    return bool(host and SCRIBD_HOST.fullmatch(host))

def slideshare_host(host):
    return host in {'slideshare.net','www.slideshare.net'}

def normalize_input_url(value):
    # Accept user-facing embed links only as a reference to the regular page.
    # Never access the embed/reader endpoints.
    raw=str(value).strip();p=urlsplit(raw)
    if scribd_host(p.hostname) and p.path.startswith('/embeds/'):
        m=re.fullmatch(r'/embeds/([0-9]+)(?:/content)?/?',p.path)
        if not m or p.scheme!='https' or p.username or p.password or p.port not in (None,443):
            raise ValueError('Use a Scribd document or regular embed reference.')
        return checked_url('https://www.scribd.com/document/'+m[1])
    return checked_url(raw)

def html_type(mime, data):
    return mime in {'text/html','application/xhtml+xml'} or bool(re.match(rb'\s*(?:<!doctype\s+html|<html(?:\s|>))',data[:512],re.I))

def explicit_file(path):
    return Path(path).suffix.lower().lstrip('.') in EXTS

class Unavailable(Exception): pass
class PublicMethodNotOffered(Unavailable):
    """A normal public page explicitly lacks this optional acquisition method.

    Never use for access denial, incomplete/ambiguous content, or transport errors.
    """

class NoPublicDownloadLink(Unavailable):
    """A normal public platform HTML page did not offer a whole-file link.

    The original response can be checked for explicitly offered complete page
    downloads by the queue. HTTP errors, failed challenges, and failed file
    transfers never produce this exception.
    """
    def __init__(self,message,source,final,html,mime):
        super().__init__(message)
        self.source,self.final,self.html,self.mime=source,final,html,mime
class Interrupted(Exception): pass
class TemporaryFailure(Exception): pass

def safe_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]', ' ', str(name))
    name = re.sub(r'\s+', ' ',name).strip(' .')
    if Path(name).suffix.lower().lstrip('.') in EXTS: name=Path(name).stem
    name=name[:110].strip(' .') or 'Document'
    if re.match(r'^(con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)',name,re.I): name='_'+name
    return name

def checked_url(value):
    value=str(value).strip(); p=urlsplit(value)
    if len(value)>2048 or re.search(r'[\x00-\x20\\]',value) or p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443) or '.' not in p.hostname or p.hostname.endswith('.'):
        raise ValueError('Use a complete HTTPS document or direct file URL.')
    try: ipaddress.ip_address(p.hostname)
    except ValueError: pass
    else: raise ValueError('Literal network addresses are not accepted.')
    if scribd_host(p.hostname) and (BLOCKED_ROUTE.search(unquote(p.path)) or not (SCRIBD_PAGE.fullmatch(p.path) or PUBLIC_DOWNLOAD.fullmatch(p.path) or explicit_file(p.path))):
        raise ValueError('Use a Scribd document page or a permitted direct file URL.')
    if slideshare_host(p.hostname) and (BLOCKED_ROUTE.search(unquote(p.path)) or not re.fullmatch(r'/(?:slideshow/[^/]+/[0-9]+|[^/]+/[^/]+)/?',p.path)):
        raise ValueError('Use a public SlideShare slideshow or legacy presentation page.')
    return p._replace(fragment='').geturl()

def name_for_url(url):
    p=urlsplit(url); slug=unquote(p.path.rstrip('/').split('/')[-1]);return safe_name(slug.replace('-', ' ') if scribd_host(p.hostname) else slug)

def external_slideshare_url(value):
    url=checked_url(value)
    if any(part in (urlsplit(url).hostname or '') for part in ('slideshare','scribd','sscdn','everand')):
        raise ValueError('Use an external publisher download, not a platform rendering endpoint.')
    return url

def explicit_slideshare_file(value):
    """Accept only an explicitly offered, ordinary same-site file path."""
    url=checked_url(value);p=urlsplit(url)
    if (not slideshare_host(p.hostname) or p.query or not explicit_file(p.path)
            or BLOCKED_ROUTE.search(unquote(p.path)) or any(x in ('.','..') for x in unquote(p.path).split('/'))):
        raise ValueError('Not an explicit public SlideShare file.')
    return url

def public_image_url(value):
    url=checked_url(value);p=urlsplit(url);host=p.hostname or ''
    if (p.query or not re.search(r'\.(?:png|jpe?g)$',p.path,re.I) or BLOCKED_ROUTE.search(unquote(p.path))
            or any(part in host for part in ('slideshare','scribd','sscdn','everand'))
            or re.search(r'\.(?:local|localhost|localdomain|internal|intranet|lan|onion|invalid|test|example)$',host,re.I)):
        raise ValueError('Use an authorized public publisher PNG or JPEG link, not a platform preview.')
    return url

class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host,port=443,timeout=15,context=ssl.create_default_context()); self.address=address
    def connect(self):
        conn=socket.create_connection((self.address,443),self.timeout)
        try: self.sock=self._context.wrap_socket(conn,server_hostname=self.host)
        except BaseException: conn.close(); raise

def fetch(url, check, progress, rate=0, *, max_size=MAX_SIZE, accept=None, url_validator=checked_url):
    for _ in range(5):
        check();url=url_validator(url);p=urlsplit(url)
        # Resolve once and pin the selected public address; never follow private redirects.
        try: infos=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
        except OSError as e: raise TemporaryFailure('Could not resolve the source host.') from e
        addresses=list(dict.fromkeys(info[4][0] for info in infos))
        if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses): raise Unavailable('Non-public network destination rejected.')
        address=next((ip for ip in addresses if ':' not in ip),addresses[0]); conn=PinnedHTTPS(p.hostname,address)
        try:
            path=quote(p.path or '/',safe="/%:@!$&'()*+,;=-._~")+('?' + quote(p.query,safe="%=&?/:+!$'()*;,.-_~") if p.query else '')
            conn.request('GET',path,headers={'User-Agent':'Free-Scribd-Downloader/0.6.8','Accept':accept or 'application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.presentationml.presentation,text/plain,text/html,application/json,application/atom+xml','Accept-Encoding':'identity','Connection':'close'})
            res=conn.getresponse()
            if res.status in (301,302,303,307,308):
                loc=res.getheader('Location');
                if not loc: raise Unavailable('Redirect without a destination.')
                try:url=url_validator(urljoin(url,loc))
                except ValueError as exc:raise Unavailable('Source redirected to a restricted or non-document destination. Open the official source.') from exc
                continue
            if res.status in (401,403,404,451): raise Unavailable(f'Source unavailable or access restricted (HTTP {res.status}).')
            if res.status==429 or res.status>=500: raise TemporaryFailure(f'Source temporarily unavailable (HTTP {res.status}).')
            if res.status!=200: raise Unavailable(f'HTTP {res.status}: no document returned.')
            if res.getheader('Content-Encoding','identity').lower()!='identity': raise Unavailable('Unexpected response encoding.')
            mime=res.getheader('Content-Type','').split(';')[0].lower(); total=int(res.getheader('Content-Length') or 0)
            is_markup=mime in {'text/html','application/xhtml+xml'}
            limit=min(5*1024*1024,max_size) if is_markup else max_size
            if total>limit: raise Unavailable('File exceeds size limit.')
            body=bytearray();start=time.monotonic();last=start
            while True:
                check();chunk=res.read(65536)
                if not chunk:break
                body.extend(chunk)
                if len(body)>limit:raise Unavailable('File exceeds size limit.')
                if rate:
                    wait=len(body)/(rate*1024)-(time.monotonic()-start)
                    while wait>0:check();s=min(.2,wait);time.sleep(s);wait-=s
                now=time.monotonic()
                if not is_markup and (now-last>.2 or len(body)==total):progress(len(body),total,len(body)/max(.01,now-start));last=now
                if now-start>300:raise TemporaryFailure('Transfer timed out.')
            if total and total!=len(body):raise TemporaryFailure('Incomplete response.')
            if not is_markup:progress(len(body),total or len(body),0)
            message=Message();message['Content-Disposition']=res.getheader('Content-Disposition','')
            return bytes(body),mime,message.get_filename(),url
        except (OSError,http.client.HTTPException) as e:raise TemporaryFailure('Network connection failed or timed out.') from e
        finally:conn.close()
    raise Unavailable('Too many redirects.')

class PublicLinks(HTMLParser):
    """Discover only ordinary visible public file anchors, never script/embed data.

    An explicit download attribute, a document MIME type, or an explicit file
    suffix may identify an extensionless or direct public file. Generic buttons
    and dynamic actions are observations, not endpoints to synthesize.
    """
    VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    HIDDEN={'script','style','template','noscript','head','iframe','svg','object'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[];self.explicit_downloads=set();self.title='';self.in_title=False
        self.stack=[];self.controls=0;self.current=None
    def handle_starttag(self,tag,attrs):
        a={k:(v if v is not None else '') for k,v in attrs}
        if tag=='title':self.in_title=True
        if tag=='meta' and a.get('property')=='og:title':self.title=a.get('content','')
        blocked=bool(self.stack and self.stack[-1][1]) or tag in self.HIDDEN or (
            'hidden' in a or 'inert' in a or 'disabled' in a or
            a.get('aria-hidden','').lower()=='true' or a.get('aria-disabled','').lower()=='true' or
            bool(re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden)',a.get('style',''),re.I)) or
            bool(re.search(r'(?:^|[\s_-])(?:hidden|disabled|locked|premium|paywall|preview)(?:$|[\s_-])',a.get('class',''),re.I)))
        if tag not in self.VOID:self.stack.append((tag,blocked))
        if tag in {'a','button'} and not blocked:self.current=[tag,a,'']
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.VOID:self.handle_endtag(tag)
    def handle_data(self,data):
        if self.in_title and not self.title:self.title=data.strip()
        if self.current is not None and not (self.stack and self.stack[-1][1]):self.current[2]+=data
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if self.current is not None and tag==self.current[0]:
            kind,a,label=self.current;self.current=None
            label=' '.join([label,a.get('aria-label',''),a.get('title','')]).strip()
            if ('download' in a or DOWNLOAD_LABEL.search(label)) and not AUTH_LABEL.search(label):
                self.controls+=1
                href=a.get('href','').strip()
                if kind=='a' and href:
                    try:
                        p=urlsplit(href);path=unquote(p.path)
                        if p.scheme not in ('','https') or BLOCKED_ROUTE.search(path):raise ValueError()
                        # A posted individual image is not the whole document.
                        if re.search(r'\.(?:png|jpe?g)$',path,re.I):raise ValueError()
                        if explicit_file(path) or 'download' in a or a.get('type','').split(';')[0].lower() in DOCUMENT_MIME or PUBLIC_DOWNLOAD.fullmatch(path):
                            if href not in self.links:self.links.append(href)
                            if 'download' in a or a.get('type','').split(';')[0].lower() in DOCUMENT_MIME:self.explicit_downloads.add(href)
                    except ValueError:pass
        for index in range(len(self.stack)-1,-1,-1):
            if self.stack[index][0]==tag:
                del self.stack[index:];break

def zip_kind(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            items=z.infolist()
            if len(items)>5000 or sum(i.file_size for i in items)>200*1024*1024 or any(i.flag_bits&1 for i in items):raise Unavailable('Office archive is encrypted or too large.')
            names=set(z.namelist())
            # Reject macros and external relationships on office documents handled by LibreOffice.
            if any(n.lower().endswith('vbaproject.bin') or 'activex/' in n.lower() or 'embeddings/' in n.lower() for n in names):raise Unavailable('Embedded active content is not supported.')
            for n in names:
                if n.endswith('.rels') and b'TargetMode="External"' in z.read(n):
                    # Hyperlinks are normal, but don't allow automatic external resource loading during conversion.
                    pass
            if 'word/document.xml' in names:return 'docx'
            if 'ppt/presentation.xml' in names:return 'pptx'
    except zipfile.BadZipFile:pass
    raise Unavailable('Invalid or unsupported Office document.')

def identify(data,mime='',filename=''):
    if data.startswith(b'%PDF-'):
        from pypdf import PdfReader
        try:
            reader=PdfReader(io.BytesIO(data));
            if reader.is_encrypted:raise Unavailable('Encrypted PDF is not supported.')
            if not 1<=len(reader.pages)<=500:raise Unavailable('PDF exceeds 500 pages or contains no pages.')
        except Unavailable:raise
        except Exception as e:raise Unavailable('Invalid PDF document.') from e
        return 'pdf'
    if data.startswith(b'PK\x03\x04'):return zip_kind(data)
    if mime=='text/plain' or str(filename).lower().endswith('.txt'):
        try:
            text=data.decode('utf-8-sig')
            if not text.strip() or '\x00' in text or re.match(r'\s*(?:<!doctype|<html|<script)',text,re.I):raise ValueError()
            return 'txt'
        except (UnicodeError,ValueError):raise Unavailable('Invalid UTF-8 text document.')
    raise Unavailable('Source did not return an approved document format.')

def acquire(url,check,progress,rate=0,transport=fetch):
    data,mime,filename,final=transport(url,check,progress,rate)
    title=safe_name(filename or name_for_url(final))
    if html_type(mime,data):
        p=urlsplit(final)
        if not (scribd_host(p.hostname) or slideshare_host(p.hostname)):
            message='Not a direct document link. Open the official source to download or import a permitted file.'
            # An explicitly posted, standalone publisher HTML page index may
            # also be a normal input. Its manifest is validated by the queue.
            if p.path.lower().endswith(('.html','.htm')):
                raise NoPublicDownloadLink(message,url,final,data,mime)
            raise Unavailable(message)
        platform='SlideShare' if slideshare_host(p.hostname) else 'Scribd'
        parser=PublicLinks();parser.feed(data.decode('utf-8','replace'));parser.close()
        if not parser.links:
            message=(platform+' shows a download control, but no direct anonymous file link. Open the source to use its official download option.' if parser.controls else
                     platform+' did not offer a public anonymous download link. Open the source or import a permitted file.')
            raise NoPublicDownloadLink(message,url,final,data,mime)
        transient=None
        for link in parser.links[:5]:
            check()
            try:
                resolved=checked_url(urljoin(final,link))
                if resolved==final:continue
                # Only an explicit visible same-site file or external publisher
                # link. Never synthesize a URL or use a rendering/CDN endpoint.
                validator=checked_url
                if platform=='SlideShare':
                    if slideshare_host(urlsplit(resolved).hostname):
                        if link not in parser.explicit_downloads:continue
                        exact=explicit_slideshare_file(resolved)
                        def validator(value):
                            if explicit_slideshare_file(value)!=exact:
                                raise ValueError('SlideShare file redirected away from its explicit public URL.')
                            return exact
                    else:
                        validator=external_slideshare_url
                        if not explicit_file(urlsplit(resolved).path) and link not in parser.explicit_downloads:continue
                    validator(resolved)
                doc,mt,fn,download_final=(fetch(resolved,check,progress,rate,url_validator=validator) if platform=='SlideShare' and transport is fetch else transport(resolved,check,progress,rate))
                if platform=='SlideShare':validator(download_final)
                if html_type(mt,doc):continue # login/paywall/HTML is never a file
                kind=identify(doc,mt,fn or link)
                return doc,kind,safe_name(fn or parser.title or title)
            except TemporaryFailure as exc:transient=exc
            except (Unavailable,ValueError):continue
        if transient is not None:raise transient
        raise Unavailable(platform+' offered a link, but it did not return a public downloadable file. Open the source or import a permitted file.')
    return data,identify(data,mime,filename or final),title

def extract_text(data,kind,check):
    if kind=='txt':return data.decode('utf-8-sig')
    if kind=='pdf':
        from pypdf import PdfReader
        reader=PdfReader(io.BytesIO(data));parts=[]
        for page in reader.pages:check();parts.append(page.extract_text() or '')
        result='\n\n'.join(parts)
    else:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if kind=='docx': names=['word/document.xml'];tag='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t'
            else:names=sorted([n for n in z.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)], key=lambda x:int(re.search(r'(\d+)\.xml',x)[1]));tag='{http://schemas.openxmlformats.org/drawingml/2006/main}t'
            parts=[]
            for n in names:
                check();root=ET.fromstring(z.read(n));parts.append('\n'.join(el.text or '' for el in root.iter(tag)))
            result='\n\n'.join(parts)
    if not result.strip():raise Unavailable('No extractable text; OCR is not included.')
    if len(result)>5_000_000:raise Unavailable('Extracted text exceeds limit.')
    return result

def office_binary():
    """Prefer the packaged private runtime; frozen Windows never searches PATH."""
    if sys.platform=='win32':
        frozen=bool(getattr(sys,'frozen',False))
        base=(Path(sys.executable).resolve().parent/'office' if frozen
              else Path(__file__).resolve().parent/'build'/'office-runtime')
        candidates=[base/'program'/'soffice.com', base/'program'/'soffice.exe']
        if frozen:
            # A damaged package must report missing bundled runtime rather
            # than silently execute software from an ambient user PATH.
            return next((str(p) for p in candidates if p.is_file()),None)
        for variable in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'):
            root=os.environ.get(variable)
            if root and Path(root).is_absolute():
                install=Path(root)/'LibreOffice'/'program'
                candidates.extend((install/'soffice.com',install/'soffice.exe'))
        candidates.extend(Path(p).resolve() for p in
                          (shutil.which('soffice.com'),shutil.which('soffice'),shutil.which('libreoffice')) if p)
        return next((str(p) for p in candidates if p.is_file()),None)
    paths=[shutil.which('soffice'),shutil.which('libreoffice'),'/Applications/LibreOffice.app/Contents/MacOS/soffice']
    return next((str(Path(p).resolve()) for p in paths if p and Path(p).is_file()),None)

def office_environment(binary):
    """Keep Windows conversion app-local; inherit the OS, not developer PATH."""
    env=os.environ.copy()
    for key in ('UNO_PATH','URE_BOOTSTRAP','UNO_TYPES','UNO_SERVICES','PYTHONHOME','PYTHONPATH'):
        env.pop(key,None)
    if sys.platform=='win32' and getattr(sys,'frozen',False):
        system=Path(env.get('SystemRoot','C:/Windows'))
        env['PATH']=os.pathsep.join((str(Path(binary).parent),str(system/'System32'),str(system)))
    if getattr(sys,'frozen',False) and sys.platform!='win32':
        original=env.get('LD_LIBRARY_PATH_ORIG')
        if original is None:env.pop('LD_LIBRARY_PATH',None)
        else:env['LD_LIBRARY_PATH']=original
    return env

def stop_owned_office_process(proc):
    """Stop only the converter launched for a private temporary profile."""
    if proc.poll() is None:
        try:
            if os.name=='nt':
                # The unique profile prevents reuse of an existing Office
                # session. Taskkill is restricted to our still-live launcher.
                subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],
                               stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                               timeout=2,check=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            else:
                os.killpg(proc.pid,signal.SIGKILL)
        except (OSError,subprocess.SubprocessError):pass
        if proc.poll() is None:
            try:proc.kill()
            except OSError:pass
    try:proc.wait(timeout=1)
    except (OSError,subprocess.SubprocessError):pass

def make_pdf(data,kind,check):
    binary=office_binary()
    if not binary:
        if sys.platform=='win32' and getattr(sys,'frozen',False):
            raise Unavailable('Bundled Office runtime is missing. Reinstall the complete application.')
        raise Unavailable('Source/developer mode requires LibreOffice for DOCX, PPTX or TXT → PDF conversion.')
    # Never run macros; do not load office files with external resource relationships.
    if kind in ('docx','pptx'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if 'vbaproject' in n.lower() or 'vbadata' in n.lower():raise Unavailable('Macro-enabled Office resources are not supported.')
                if n.endswith('.rels'):
                    for rel in ET.fromstring(z.read(n)):
                        if rel.attrib.get('TargetMode')=='External' and not rel.attrib.get('Type','').endswith('/hyperlink'):raise Unavailable('External Office resources are not supported.')
    with tempfile.TemporaryDirectory(prefix='fsd-convert-') as folder:
        d=Path(folder);src=d/f'input.{kind}';src.write_bytes(data)
        profile=d/'profile';user=profile/'user';user.mkdir(parents=True)
        # A fresh profile never inherits trusted macro locations or user
        # settings from another Office installation. Highest macro security.
        (user/'registrymodifications.xcu').write_text(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            '</item></oor:items>',encoding='utf-8')
        p=subprocess.Popen([binary,'-env:UserInstallation='+profile.as_uri(),'--headless','--nologo','--nodefault','--norestore','--convert-to','pdf','--outdir',str(d),str(src)],cwd=str(Path(binary).parent),env=office_environment(binary),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),start_new_session=os.name!='nt')
        start=time.monotonic()
        try:
            while p.poll() is None:
                check();
                if time.monotonic()-start>90:raise Unavailable('Office conversion timed out.')
                time.sleep(.15)
            out=d/'input.pdf'
            if p.returncode or not out.exists() or out.stat().st_size>MAX_SIZE:raise Unavailable('LibreOffice conversion failed.')
            pdf=out.read_bytes();identify(pdf);return pdf
        finally:
            stop_owned_office_process(p)

def convert(data,kind,target,check):
    check()
    if target==kind:return data
    if target=='pdf':return make_pdf(data,kind,check)
    text=extract_text(data,kind,check)
    if target=='txt':return text.encode('utf-8-sig')
    if target=='docx':
        from docx import Document
        doc=Document()
        for line in text.splitlines():
            check();doc.add_paragraph(re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]','',line))
        output=io.BytesIO();doc.save(output);return output.getvalue()
    raise ValueError('Unknown format.')

def save_unique(folder,title,extension,data,check,max_size=MAX_SIZE):
    if len(data)>max_size:raise Unavailable('Converted file exceeds the size limit.')
    path=Path(folder).expanduser().resolve(strict=True)
    if not path.is_dir():raise ValueError('Destination must be an existing folder.')
    for i in range(10000):
        check();name=safe_name(title)+(f' ({i})' if i else '')+'.'+extension;out=path/name
        try:f=out.open('xb')
        except FileExistsError:continue
        try:
            with f:
                for pos in range(0,len(data),65536):check();f.write(data[pos:pos+65536])
                f.flush();os.fsync(f.fileno())
            return str(out)
        except BaseException:out.unlink(missing_ok=True);raise
    raise Unavailable('Too many duplicate filenames.')

