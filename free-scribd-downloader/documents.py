"""Authorization-respecting document acquisition and conversion."""
from __future__ import annotations
import http.client, socket, ssl, ipaddress, re, time, zipfile, io, shutil, subprocess, os, tempfile
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, unquote, quote
from email.message import Message
from xml.etree import ElementTree as ET

MAX_SIZE = 50 * 1024 * 1024
EXTS = {'pdf','docx','txt','pptx'}
FORMATS = {'pdf','docx','txt'}
class Unavailable(Exception): pass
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
    if p.hostname in ('scribd.com','www.scribd.com') and not (re.fullmatch(r'/(doc|document)/\d+(?:/[^?#]*)?/?', p.path) or Path(p.path).suffix.lower().lstrip('.') in EXTS):
        raise ValueError('Use a Scribd document page or a permitted direct file URL.')
    return p._replace(fragment='').geturl()

def name_for_url(url):
    p=urlsplit(url); slug=unquote(p.path.rstrip('/').split('/')[-1]);return safe_name(slug.replace('-', ' ') if p.hostname in ('scribd.com','www.scribd.com') else slug)

class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host,port=443,timeout=15,context=ssl.create_default_context()); self.address=address
    def connect(self):
        conn=socket.create_connection((self.address,443),self.timeout)
        try: self.sock=self._context.wrap_socket(conn,server_hostname=self.host)
        except BaseException: conn.close(); raise

def fetch(url, check, progress, rate=0):
    for _ in range(5):
        check();url=checked_url(url);p=urlsplit(url)
        # Resolve once and pin the selected public address; never follow private redirects.
        try: infos=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
        except OSError as e: raise TemporaryFailure('Could not resolve the source host.') from e
        addresses=list(dict.fromkeys(info[4][0] for info in infos))
        if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses): raise Unavailable('Non-public network destination rejected.')
        address=next((ip for ip in addresses if ':' not in ip),addresses[0]); conn=PinnedHTTPS(p.hostname,address)
        try:
            path=quote(p.path or '/',safe="/%:@!$&'()*+,;=-._~")+('?' + quote(p.query,safe="%=&?/:+!$'()*;,.-_~") if p.query else '')
            conn.request('GET',path,headers={'User-Agent':'Free-Scribd-Downloader/0.6','Accept':'application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.openxmlformats-officedocument.presentationml.presentation,text/plain,text/html','Accept-Encoding':'identity','Connection':'close'})
            res=conn.getresponse()
            if res.status in (301,302,303,307,308):
                loc=res.getheader('Location');
                if not loc: raise Unavailable('Redirect without a destination.')
                url=urljoin(url,loc);continue
            if res.status in (401,403,404,451): raise Unavailable(f'Source unavailable or access restricted (HTTP {res.status}).')
            if res.status==429 or res.status>=500: raise TemporaryFailure(f'Source temporarily unavailable (HTTP {res.status}).')
            if res.status!=200: raise Unavailable(f'HTTP {res.status}: no document returned.')
            if res.getheader('Content-Encoding','identity').lower()!='identity': raise Unavailable('Unexpected response encoding.')
            mime=res.getheader('Content-Type','').split(';')[0].lower(); total=int(res.getheader('Content-Length') or 0)
            limit=2*1024*1024 if mime=='text/html' else MAX_SIZE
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
                if mime!='text/html' and (now-last>.2 or len(body)==total):progress(len(body),total,len(body)/max(.01,now-start));last=now
                if now-start>300:raise TemporaryFailure('Transfer timed out.')
            if total and total!=len(body):raise TemporaryFailure('Incomplete response.')
            if mime!='text/html':progress(len(body),total or len(body),0)
            message=Message();message['Content-Disposition']=res.getheader('Content-Disposition','')
            return bytes(body),mime,message.get_filename(),url
        except (OSError,http.client.HTTPException) as e:raise TemporaryFailure('Network connection failed or timed out.') from e
        finally:conn.close()
    raise Unavailable('Too many redirects.')

class PublicLinks(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.links=[];self.current=None;self.title='';self.in_title=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='title':self.in_title=True
        if tag=='meta' and a.get('property')=='og:title':self.title=a.get('content','')
        if tag=='a':self.current=[a, '']
    def handle_data(self,data):
        if self.in_title and not self.title:self.title=data.strip()
        if self.current is not None:self.current[1]+=data
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if tag=='a' and self.current is not None:
            a,label=self.current;self.current=None
            # Only explicit public file download anchors, not embed/preview/internal APIs.
            href=a.get('href','');ext=Path(urlsplit(href).path).suffix.lower().lstrip('.')
            if href and ext in EXTS and ('download' in a or re.search(r'\bdownload\b|تنزيل|تحميل',label,re.I)):
                if not any(x in (a.get('class','')+' '+a.get('aria-label','')).lower() for x in ('disabled','preview','locked')): self.links.append(href)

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
    if mime=='text/html':
        p=urlsplit(final)
        if p.hostname not in ('scribd.com','www.scribd.com'):raise Unavailable('Not a direct document link.')
        parser=PublicLinks();parser.feed(data.decode('utf-8','replace'))
        if not parser.links:raise Unavailable('No public download link was offered. Use the official download option or import a permitted file.')
        for link in parser.links[:5]:
            check()
            try:
                result=transport(checked_url(urljoin(final,link)),check,progress,rate)
                doc,mt,fn,_=result; kind=identify(doc,mt,fn or link);return doc,kind,safe_name(fn or parser.title or title)
            except (Unavailable,ValueError):continue
        raise Unavailable('The public links did not return a downloadable document.')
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
    paths=[shutil.which('soffice'),shutil.which('libreoffice'),str(Path(os.environ.get('ProgramFiles','C:/Program Files'))/'LibreOffice/program/soffice.exe'),'/Applications/LibreOffice.app/Contents/MacOS/soffice'];return next((p for p in paths if p and Path(p).is_file()),None)

def make_pdf(data,kind,check):
    binary=office_binary()
    if not binary:raise Unavailable('Install LibreOffice for DOCX, PPTX or TXT → PDF conversion.')
    # Never run macros; do not load office files with external resource relationships.
    if kind in ('docx','pptx'):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.endswith('.rels'):
                    for rel in ET.fromstring(z.read(n)):
                        if rel.attrib.get('TargetMode')=='External' and not rel.attrib.get('Type','').endswith('/hyperlink'):raise Unavailable('External Office resources are not supported.')
    with tempfile.TemporaryDirectory(prefix='fsd-convert-') as folder:
        d=Path(folder);src=d/f'input.{kind}';src.write_bytes(data)
        p=subprocess.Popen([binary,'-env:UserInstallation='+ (d/'profile').as_uri(),'--headless','--convert-to','pdf','--outdir',str(d),str(src)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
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
            if p.poll() is None:p.kill();p.wait()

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

def save_unique(folder,title,extension,data,check):
    if len(data)>MAX_SIZE:raise Unavailable('Converted file exceeds 50 MB.')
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
