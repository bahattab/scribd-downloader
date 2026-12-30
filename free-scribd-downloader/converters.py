"""Local conversion between PDF, DOCX, PPTX and TXT.

PDF output uses the first available converter that succeeds:
  1. installed Microsoft Word or PowerPoint,
  2. installed LibreOffice,
  3. the installed Edge/Chrome browser (TXT and DOCX only, simplified layout).
Every other target is built from the text and page pictures of the source.

Input is untrusted. Files with macros, linked external resources or DDE fields
are refused before any converter starts. Each converter works on a private
temporary copy, has a time limit, and can be cancelled.
"""
from __future__ import annotations
import html
import io
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import warnings
import zipfile
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from documents import MAX_SIZE, Unavailable, identify

TIMEOUT=90
MAX_TEXT=5_000_000
MAX_PAGE_PIXELS=40_000_000
PPTX_NEEDS_OFFICE='Converting PPTX to PDF needs Microsoft PowerPoint or LibreOffice. Install one of them, then retry this transfer.'
PDF_NEEDS_CONVERTER='Converting this file to PDF needs Microsoft Word, LibreOffice, Microsoft Edge or Google Chrome. Install one of them, then retry this transfer.'
NOTE_BROWSER='Simplified formatting: Microsoft Word and LibreOffice were not available, so the browser made this PDF. Headers, footers, equations and the exact layout are not kept.'
NOTE_TEXT='Text only: pictures and the original layout are not kept.'
NOTE_SLIDES='Simplified slides: text and full-page pictures are kept, but not the original layout.'

W='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
A='{http://schemas.openxmlformats.org/drawingml/2006/main}'
M='{http://schemas.openxmlformats.org/officeDocument/2006/math}'
P='{http://schemas.openxmlformats.org/presentationml/2006/main}'
R='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
FALLBACK='{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback'
CONTROL=re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')


# ---------------------------------------------------------------- safety

def reject_active_content(data):
    """Refuse Office files that could run code or load something from outside."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            lower=name.lower()
            if 'vbaproject' in lower or 'vbadata' in lower:raise Unavailable('Macro-enabled Office resources are not supported.')
            if lower.endswith('.rels'):
                for rel in ET.fromstring(z.read(name)):
                    if rel.attrib.get('TargetMode')=='External' and not rel.attrib.get('Type','').endswith('/hyperlink'):
                        raise Unavailable('External Office resources are not supported.')
            elif lower.startswith('word/') and lower.endswith('.xml'):
                root=ET.fromstring(z.read(name))
                # A field can be split over several runs, so join them first.
                code=''.join(e.text or '' for e in root.iter(W+'instrText'))+' '.join(e.get(W+'instr','') for e in root.iter(W+'fldSimple'))
                if re.search(r'\bDDE(?:AUTO)?\b',code,re.I):raise Unavailable('Office files with DDE fields are not supported.')


# ---------------------------------------------------------------- reading text

def _inline(node):
    """Text of one paragraph. Runs join without breaks; removed text is skipped."""
    out=[]
    for child in node:
        tag=child.tag
        if tag in (W+'t',A+'t',M+'t'):out.append(child.text or '')
        elif tag==W+'tab':out.append('\t')
        elif tag in (W+'br',W+'cr',A+'br'):out.append('\n')
        elif tag==W+'noBreakHyphen':out.append('-')
        elif tag in (FALLBACK,W+'moveFrom',W+'del',W+'pPr',W+'rPr'):continue
        elif tag==A+'fld' and child.get('type')=='slidenum':continue
        elif tag in (W+'p',A+'p',W+'tbl',A+'tbl',W+'txbxContent'):out.append('\n'+'\n'.join(_blocks([child])))
        else:out.append(_inline(child))
    return ''.join(out)


def _blocks(nodes):
    """Paragraphs in reading order; a table row is one tab-separated line."""
    out=[]
    for node in nodes:
        tag=node.tag
        if tag in (W+'p',A+'p'):out.append(_inline(node))
        elif tag in (W+'tr',A+'tr'):
            cells=[c for c in node.iter() if c.tag in (W+'tc',A+'tc')] if tag==A+'tr' else node.findall(W+'tc')+[c for s in node.findall(W+'sdt') for c in s.iter(W+'tc')]
            out.append('\t'.join(' '.join(x for x in _blocks(list(cell)) if x) for cell in cells))
        elif tag in (W+'t',A+'t'):out.append(node.text or '')
        elif tag in (FALLBACK,W+'moveFrom',W+'del'):continue
        else:out.extend(_blocks(list(node)))
    return out


def _slide_names(z):
    """Slides in presentation order, not file-name order."""
    names=set(z.namelist())
    try:
        links={r.get('Id'):r.get('Target','') for r in ET.fromstring(z.read('ppt/_rels/presentation.xml.rels'))}
        order=[links[s.get(R+'id')] for s in ET.fromstring(z.read('ppt/presentation.xml')).iter(P+'sldId')]
        slides=[t.lstrip('/') if t.startswith('/') else 'ppt/'+t for t in order]
        if slides and all(s in names for s in slides):return slides
    except (KeyError,ET.ParseError):pass
    found=[n for n in names if re.fullmatch(r'ppt/slides/slide\d+\.xml',n)]
    return sorted(found,key=lambda n:int(re.search(r'(\d+)\.xml',n)[1]))


_RTL=re.compile('[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]')
_PRESENTATION=re.compile('[\ufb1d-\ufdff\ufe70-\ufefc]+')
_MIRROR=str.maketrans('()[]{}<>\u00ab\u00bb\u2039\u203a',')(][}{><\u00bb\u00ab\u203a\u2039')
_PAIRS=dict(zip(')]}>\u00bb\u203a','([{<\u00ab\u2039'))
# Letters for bidirectional classes; every other class becomes 'o'.
_WAYS={'L':'L','R':'R','AL':'R','EN':'N','AN':'N','CS':',','ET':'%','ES':'-','WS':'_'}
# Inside Arabic text these parts keep their left-to-right order: Latin words
# with a number beside them, and plain numbers with one trailing percent sign.
_LTR_PART=re.compile('(?:N(?:,?N)*[_-]?)?L(?:[^R]*L)?(?:[_,-]?N(?:,?N)*)?|N(?:,?N)*%?')

def _unbalanced(text):
    count=0;opened=[]
    for char in text:
        if char in _PAIRS.values():opened.append(char)
        elif char in _PAIRS:
            if opened and opened[-1]==_PAIRS[char]:opened.pop()
            else:count+=1
    return count+len(opened)


def _reading_order(cells):
    """Logical text of a line whose cells are sorted from left to right.

    This undoes the Unicode bidirectional algorithm for ordinary lines. A few
    layouts look the same for two texts; the more common text is returned.
    """
    ways=''.join(_WAYS.get(unicodedata.bidirectional(c[0]),'o') for c in cells)
    def read_rtl(start,end):
        parts=[];i=start
        while i<end:
            match=_LTR_PART.match(ways,i,end);stop=match.end() if match else i+1
            parts.append((''.join(cells[i:stop]),bool(match)));i=stop
        parts.reverse()
        # PDFs differ in whether a mirrored bracket is stored as seen or as typed.
        plain=''.join(t for t,_ in parts);turned=''.join(t if ltr else t.translate(_MIRROR) for t,ltr in parts)
        return plain if _unbalanced(plain)<_unbalanced(turned) else turned
    strong=re.sub('[^LR]','',ways)
    if strong[0]=='R' if strong[0]==strong[-1] else strong.count('R')*2>=len(strong):return read_rtl(0,len(cells))
    out=[];last=0
    for span in re.finditer('R(?:[^L]*R)?',ways):
        out+=cells[last:span.start()]+[read_rtl(*span.span())];last=span.end()
    return ''.join(out+cells[last:])


def _rtl_line(chars):
    """Text of a line with Arabic or Hebrew letters, from letter positions.

    PDFs store such lines in different orders, so the stored order is not used.
    `chars` holds (character, box). A space without width was added by PDFium:
    its place is unreliable, so it only separates groups of letters. A gap
    is a space, and more easily so between letters that are not stored side by side.
    """
    middle=lambda b:(b[0]+b[2])/2
    visible=[b for c,b in chars if not c.isspace()]
    if max(b[1] for b in visible)-min(b[1] for b in visible)>max(b[2] for b in visible)-min(b[0] for b in visible):
        return ''.join(c for c,_ in chars)  # rotated text keeps its stored order
    height=max(b[3]-b[1] for b in visible)
    clusters=[];marks=[];group=0  # cluster: [text, box, vowel marks, group]
    for char,box in chars:
        if char.isspace() and box[2]-box[0]<.01:group+=1;continue
        char=_PRESENTATION.sub(lambda m:unicodedata.normalize('NFKC',m[0]),char)
        if unicodedata.category(char[0])=='Mn':marks.append((char,box))
        elif clusters and clusters[-1][1]==box and not char.isspace():
            # Two letters in one box are one ligature: lam comes before alef.
            pair=clusters[-1][0]+char
            clusters[-1][0]=pair[::-1] if re.fullmatch('[\u0622\u0623\u0625\u0627]\u0644',pair) else pair
        else:clusters.append([char,box,'',group])
    letters=[c for c in clusters if not c[0].isspace()]
    def owner(box):
        """The letter under a vowel mark.

        One glyph can hold a letter and its marks. PDFium then cuts the box of
        the glyph into equal parts, with the letter on the right.
        """
        def score(cluster):
            other=cluster[1];gap=other[0]-box[2];width=box[2]-box[0]
            if abs(other[1]-box[1])<.05 and abs(other[3]-box[3])<.05 and abs(other[2]-other[0]-width)<.05 and -.05<=gap<=2*width:return (0,gap)
            return (1+max(other[0]-middle(box),middle(box)-other[2],0),abs(middle(other)-middle(box)))
        return min(letters,key=score)
    left={}  # a letter reaches as far as the parts of its glyph
    for char,box in marks:
        if letters:
            base=owner(box);left[id(base)]=min(left.get(id(base),base[1][0]),box[0])
            base[2]=char+base[2] if char=='\u0651' else base[2]+char  # shadda comes first
    for place,cluster in enumerate(clusters):
        cluster.append(place)
        if id(cluster) in left:cluster[1]=(left[id(cluster)],)+tuple(cluster[1][1:])
    clusters.sort(key=lambda c:middle(c[1]))
    cells=[]
    for n,(char,box,extra,group,place) in enumerate(clusters):
        if n:
            before=clusters[n-1]
            together=group==before[3] and abs(place-before[4])==1
            if not char.isspace() and not before[0].isspace() and box[0]-before[1][2]>(.2 if together else .15)*height:cells.append(' ')
        cells.append(char+extra)  # a ligature with its vowel marks is one cell
    text=_reading_order(cells)
    # A space drawn over a neighbouring bracket or colon can land on its wrong side.
    text=re.sub(r'(?<=\w) ([:\u061b\u060c,.!\u061f\u00bb)])(?=\w)',r'\1 ',text)
    return re.sub(r'(?<=\w)([(\u00ab]) (?=\w)',r' \1',text)


def _page_text(textpage):
    """Text of one PDF page in reading order."""
    import ctypes
    import pypdfium2.raw as raw
    chars=[chr(raw.FPDFText_GetUnicode(textpage,i)) for i in range(textpage.count_chars())]
    if not _RTL.search(''.join(chars)):lines=[''.join(chars)]
    else:
        x,y=ctypes.c_double(),ctypes.c_double();lines=[];previous=None;start=0
        for end in [i for i,c in enumerate(chars) if c=='\n']+[len(chars)]:
            cells=[(chars[i],textpage.get_charbox(i,loose=True)) for i in range(start,end) if chars[i] not in '\r\0']
            boxes=[(i,textpage.get_charbox(i,loose=True)) for i in range(start,end) if not chars[i].isspace() and chars[i]!='\0']
            here=None
            if not boxes and previous and cells:
                # A space drawn on its own must not separate the pieces around it.
                start=end+1;continue
            if boxes:
                # Dots can be glyphs of their own, above or below the baseline.
                baselines=set()
                for i,_ in boxes:
                    raw.FPDFText_GetCharOrigin(textpage,i,x,y);baselines.add(y.value)
                here=[baselines,min(b[0] for _,b in boxes),max(b[2] for _,b in boxes),max(b[3] for _,b in boxes)-min(b[1] for _,b in boxes)]
            # PDFium can cut one Arabic line into pieces. Pieces on the same
            # baseline without a wide gap are one line; a space without width
            # keeps their letters apart until the gaps are measured.
            if here and previous and any(abs(a-b)<.5 for a in here[0] for b in previous[0]) and _RTL.search(''.join(c for c,_ in lines[-1]+cells)) \
                    and -.25*max(here[3],previous[3])<=max(here[1]-previous[2],previous[1]-here[2])<=1.2*max(here[3],previous[3]):
                lines[-1]+=[(' ',(0,0,0,0))]+cells
                previous=[here[0]|previous[0],min(here[1],previous[1]),max(here[2],previous[2]),max(here[3],previous[3])]
            else:lines.append(cells);previous=here
            start=end+1
        lines=[_rtl_line(line) if _RTL.search(''.join(c for c,_ in line)) else ''.join(c for c,_ in line) for line in lines]
    # U+FFFE is PDFium's mark for a hyphen at the end of a line.
    text='\n'.join(lines).replace('\r','').replace('\ufffe','-')
    return CONTROL.sub('',text.encode('utf-16-le','surrogatepass').decode('utf-16-le','replace'))


# PDFium is not thread-safe, and transfers run in several threads.
_pdfium_lock=threading.Lock()
def _pdf_parts(data,check):
    import pypdfium2
    parts=[]
    with _pdfium_lock:
        try:document=pypdfium2.PdfDocument(data)
        except pypdfium2.PdfiumError:raise Unavailable('The PDF is damaged or protected.') from None
        try:
            for number in range(len(document)):
                check();page=document[number];textpage=page.get_textpage()
                try:parts.append(_page_text(textpage))
                finally:textpage.close();page.close()
        finally:document.close()
    return parts


def extract_parts(data,kind,check):
    """Text of each PDF page or slide; one part for DOCX and TXT."""
    if kind=='txt':parts=[data.decode('utf-8-sig')]
    elif kind=='pdf':parts=_pdf_parts(data,check)
    else:
        parts=[]
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if kind=='docx':
                lines=_blocks([ET.fromstring(z.read('word/document.xml'))])
                for extra in ('word/footnotes.xml','word/endnotes.xml'):
                    if extra in z.namelist():lines+=[x for x in _blocks([ET.fromstring(z.read(extra))]) if x.strip()]
                parts.append('\n'.join(lines))
            else:
                for name in _slide_names(z):
                    check();parts.append('\n'.join(x for x in _blocks([ET.fromstring(z.read(name))]) if x.strip()))
    if sum(map(len,parts))>MAX_TEXT:raise Unavailable('Extracted text exceeds limit.')
    return parts


def extract_text(data,kind,check):
    text='\n\n'.join(extract_parts(data,kind,check))
    if not text.strip():raise Unavailable('No extractable text; OCR is not included.')
    return text


def is_rtl(text):
    """Direction of the first letter that has one."""
    for char in text:
        way=unicodedata.bidirectional(char)
        if way in ('R','AL'):return True
        if way=='L':return False
    return False


# ---------------------------------------------------------------- DOCX and PPTX output

def build_docx(parts,check,font=None):
    from docx import Document
    from docx.enum.text import WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    doc=Document()
    if font:
        style=doc.styles['Normal'];style.font.name=font
        # Arabic letters need a proportional font; fixed widths pull words apart.
        style.element.rPr.rFonts.set(qn('w:cs'),'Arial')
    for index,part in enumerate(parts):
        if index:doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        for line in part.splitlines():
            check();paragraph=doc.add_paragraph(CONTROL.sub('',line))
            if is_rtl(line):
                paragraph._p.get_or_add_pPr().append(OxmlElement('w:bidi'))
                for run in paragraph.runs:run._r.get_or_add_rPr().append(OxmlElement('w:rtl'))
    output=io.BytesIO();doc.save(output);return output.getvalue()


SLIDE_LINES=15
SLIDE_COLUMNS=88

def _slide_chunks(text):
    """Split text so that every slide holds what fits; no word is dropped."""
    pieces=[]
    for line in text.strip('\n').splitlines():
        line=CONTROL.sub('',line).rstrip()
        limit=SLIDE_LINES*SLIDE_COLUMNS
        while len(line)>limit:
            cut=line.rfind(' ',1,limit)+1 or limit
            pieces.append(line[:cut].rstrip());line=line[cut:]
        pieces.append(line)
    slide=[];used=0
    for piece in pieces:
        height=max(1,-(-len(piece)//SLIDE_COLUMNS))
        if slide and used+height>SLIDE_LINES:yield slide;slide=[];used=0
        if slide or piece:slide.append(piece);used+=height
    if slide:yield slide


def _docx_sections(data,check):
    """[(heading, text)] so that each main heading starts a slide."""
    from docx import Document
    from docx.text.paragraph import Paragraph
    doc=Document(io.BytesIO(data));sections=[['',[]]]
    for block in doc.element.body:
        check()
        if block.tag==W+'p':
            text=_inline(block);style=Paragraph(block,doc).style
            if text.strip() and len(text)<=120 and '\n' not in text and style is not None and re.fullmatch(r'Title|Heading [12]',style.name or '',re.I):
                sections.append([text.strip(),[]]);continue
            sections[-1][1].append(text)
        else:sections[-1][1]+=_blocks([block])
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for extra in ('word/footnotes.xml','word/endnotes.xml'):
            if extra in z.namelist():sections[-1][1]+=[x for x in _blocks([ET.fromstring(z.read(extra))]) if x.strip()]
    return [(title,'\n'.join(lines)) for title,lines in sections if title or ''.join(lines).strip()]


def _page_picture(page,text):
    """(bytes, width, height) when the page is a picture, else None.

    A page counts as a picture when it has no text, or when its text is only
    the invisible layer that OCR adds over a scan.
    """
    try:
        if text.strip():
            stream=page.get_contents()
            if stream is None or not re.search(rb'(?<![\d.])3\s+Tr\b',stream.get_data()):return None
        images=list(page.images)
    except Exception:return None  # a damaged picture must not lose the page's text
    best=None
    for item in images:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error')
                image=item.image
                if image is None or image.width*image.height>MAX_PAGE_PIXELS:continue
                if best is None or image.width*image.height>best.width*best.height:best=image
        except Exception:continue
    if best is None:return None
    turn=(page.rotation or 0)%360
    if turn:best=best.rotate(-turn,expand=True)
    output=io.BytesIO();best.convert('RGB').save(output,'JPEG',quality=90)
    return output.getvalue(),best.width,best.height


def build_pptx(data,kind,check):
    from pptx import Presentation
    from pptx.enum.text import MSO_ANCHOR,PP_ALIGN
    from pptx.util import Emu,Inches,Pt
    slides=[]  # ('text', heading, lines) or ('picture', payload, notes)
    if kind=='pdf':
        from pypdf import PdfReader
        parts=extract_parts(data,kind,check)
        for page,text in zip(PdfReader(io.BytesIO(data)).pages,parts):
            check();picture=_page_picture(page,text)
            if picture:slides.append(('picture',picture,CONTROL.sub('',text).strip()))
            else:slides+=[('text','',lines) for lines in _slide_chunks(text)] or [('text','',[])]
    else:
        sections=_docx_sections(data,check) if kind=='docx' else [('',t) for t in extract_parts(data,kind,check)]
        for title,text in sections:
            for n,lines in enumerate(list(_slide_chunks(text)) or [[]]):slides.append(('text',title if n==0 else '',lines))
    if not any(s[0]=='picture' or s[1] or any(x.strip() for x in s[2]) for s in slides):
        raise Unavailable('No extractable text; OCR is not included.')
    if len(slides)>1000:raise Unavailable('The presentation would exceed 1,000 slides.')
    deck=Presentation();deck.slide_width=Inches(13.333);deck.slide_height=Inches(7.5)
    first=next((s[1] for s in slides if s[0]=='picture'),None)
    if first and all(s[0]=='picture' for s in slides):
        deck.slide_height=Emu(int(deck.slide_width*min(4,max(.25,first[2]/first[1]))))
    width,height,margin=deck.slide_width,deck.slide_height,Inches(.5)
    def fill(frame,lines,size,bold=False):
        frame.word_wrap=True
        for n,line in enumerate(lines):
            paragraph=frame.paragraphs[0] if n==0 else frame.add_paragraph()
            run=paragraph.add_run();run.text=line;run.font.size=Pt(size);run.font.bold=bold
            if is_rtl(line):paragraph.alignment=PP_ALIGN.RIGHT;paragraph._p.get_or_add_pPr().set('rtl','1')
    for shape,first_item,second in slides:
        check();title=first_item if shape=='text' else ''
        slide=deck.slides.add_slide(deck.slide_layouts[5 if title else 6])
        if shape=='picture':
            payload,w,h=first_item;scale=min(width/w,height/h);w,h=int(w*scale),int(h*scale)
            slide.shapes.add_picture(io.BytesIO(payload),(width-w)//2,(height-h)//2,w,h)
            if second:slide.notes_slide.notes_text_frame.text=second
            continue
        top=margin
        if title:
            box=slide.shapes.title;box.left,box.top,box.width,box.height=margin,Inches(.3),width-2*margin,Inches(1)
            fill(box.text_frame,[CONTROL.sub('',title)],28,True);box.text_frame.vertical_anchor=MSO_ANCHOR.MIDDLE
            top=Inches(1.35)
        if second:fill(slide.shapes.add_textbox(margin,top,width-2*margin,height-top-Inches(.2)).text_frame,second,18)
    output=io.BytesIO();deck.save(output);return output.getvalue()


# ---------------------------------------------------------------- finding converters

def _registry(path,value='',hive='HKEY_CLASSES_ROOT'):
    """A registry string from the 64-bit or 32-bit view, or None."""
    import winreg
    for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(getattr(winreg,hive),path,0,winreg.KEY_READ|view) as key:
                found,kind=winreg.QueryValueEx(key,value)
            if isinstance(found,str) and found:return winreg.ExpandEnvironmentStrings(found) if kind==winreg.REG_EXPAND_SZ else found
        except OSError:continue
    return None


OFFICE_APPS={'docx':('Word.Application','WINWORD.EXE'),'pptx':('PowerPoint.Application','POWERPNT.EXE')}

def microsoft_office(kind):
    """Path of the desktop program that Windows registered for this file kind."""
    if sys.platform!='win32':return None
    progid,exe=OFFICE_APPS['pptx' if kind=='pptx' else 'docx']
    clsid=_registry(progid+'\\CLSID')
    if not clsid or not re.fullmatch(r'\{[0-9A-Fa-f-]{36}\}',clsid):return None
    server=re.match(r'\s*"?([^"]+?\.exe)\b',_registry('CLSID\\'+clsid+'\\LocalServer32') or '',re.I)
    path=Path(server[1]) if server else None
    # Another suite may register the same name; only the real program is used.
    return str(path) if path and path.name.upper()==exe and path.is_file() else None


def libreoffice():
    """Installed LibreOffice. Windows never searches PATH or writable folders."""
    if sys.platform=='win32':
        roots=[]
        installed=_registry('SOFTWARE\\LibreOffice\\UNO\\InstallPath',hive='HKEY_LOCAL_MACHINE')
        if installed:roots.append(Path(installed))
        for variable in ('ProgramW6432','ProgramFiles','ProgramFiles(x86)'):
            base=os.environ.get(variable)
            if base and Path(base).is_absolute():roots.append(Path(base)/'LibreOffice'/'program')
        return next((str(root/name) for root in roots for name in ('soffice.com','soffice.exe') if (root/name).is_file()),None)
    paths=[shutil.which('soffice'),shutil.which('libreoffice'),'/Applications/LibreOffice.app/Contents/MacOS/soffice']
    return next((str(Path(p).resolve()) for p in paths if p and Path(p).is_file()),None)


def _browsers():
    from catalogue_browser import _browser_paths
    return _browser_paths()


def pdf_converters(kind):
    """Names of the usable converters for this kind, in order of preference."""
    names=[]
    if microsoft_office(kind):names.append('microsoft-office')
    if libreoffice():names.append('libreoffice')
    if kind!='pptx' and _browsers():names.append('browser')
    return names


_status=(0.0,None)
def converter_status():
    """First converter per kind for the settings page; refreshed every 15 s."""
    global _status
    if _status[1] is None or time.monotonic()-_status[0]>15:
        _status=(time.monotonic(),{kind:next(iter(pdf_converters(kind)),None) for kind in ('docx','pptx','txt')})
    return dict(_status[1])


# ---------------------------------------------------------------- Microsoft Office

def _processes():
    """{pid: (name, parent pid)} from the Windows process snapshot."""
    import ctypes
    from ctypes import wintypes
    class Entry(ctypes.Structure):
        _fields_=[('dwSize',wintypes.DWORD),('cntUsage',wintypes.DWORD),('pid',wintypes.DWORD),('heap',ctypes.c_size_t),
                  ('module',wintypes.DWORD),('threads',wintypes.DWORD),('parent',wintypes.DWORD),('priority',wintypes.LONG),
                  ('flags',wintypes.DWORD),('name',wintypes.WCHAR*260)]
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    kernel.CreateToolhelp32Snapshot.argtypes=[wintypes.DWORD,wintypes.DWORD]
    for call in (kernel.Process32FirstW,kernel.Process32NextW):call.argtypes=[wintypes.HANDLE,ctypes.POINTER(Entry)];call.restype=wintypes.BOOL
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    handle=kernel.CreateToolhelp32Snapshot(2,0);found={}
    if handle==wintypes.HANDLE(-1).value:return found
    try:
        entry=Entry();entry.dwSize=ctypes.sizeof(Entry);more=kernel.Process32FirstW(handle,ctypes.byref(entry))
        while more:found[entry.pid]=(entry.name.lower(),entry.parent);more=kernel.Process32NextW(handle,ctypes.byref(entry))
    finally:kernel.CloseHandle(handle)
    return found


def _started_by_us(before,after,exe):
    """The one new Office process that Windows started for automation, or None.

    A program opened by the user has Explorer or another program as parent.
    """
    new=[pid for pid,(name,parent) in after.items() if name==exe.lower() and pid not in before
         and after.get(parent,('',0))[0]=='svchost.exe']
    return new[0] if len(new)==1 else None


def _has_visible_window(pid):
    import ctypes
    from ctypes import wintypes
    user32=ctypes.WinDLL('user32');found=[]
    callback=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    user32.IsWindowVisible.argtypes=[wintypes.HWND]
    user32.GetWindowThreadProcessId.argtypes=[wintypes.HWND,ctypes.POINTER(wintypes.DWORD)]
    @callback
    def examine(hwnd,_):
        owner=wintypes.DWORD();user32.GetWindowThreadProcessId(hwnd,ctypes.byref(owner))
        if owner.value==pid and user32.IsWindowVisible(hwnd):found.append(hwnd);return False
        return True
    user32.EnumWindows(examine,0)
    return bool(found)


def _stop_office(pidfile,exe):
    """End a stuck hidden Office process that we started; never the user's own."""
    try:pid=int(pidfile.read_text())
    except (OSError,ValueError):return
    if _processes().get(pid,('',0))[0]!=exe.lower() or _has_visible_window(pid):return
    subprocess.run(['taskkill','/PID',str(pid),'/F'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                   timeout=5,check=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def _create_office(progid):
    import pythoncom
    from win32com.client import dynamic
    server=pythoncom.CoCreateInstance(progid,None,pythoncom.CLSCTX_LOCAL_SERVER,pythoncom.IID_IDispatch)
    return dynamic.Dispatch(server)


def export_with_word(app,source,target):
    app.Visible=False
    app.DisplayAlerts=0            # wdAlertsNone
    app.AutomationSecurity=3       # msoAutomationSecurityForceDisable
    document=None
    try:
        # FileName, ConfirmConversions, ReadOnly, AddToRecentFiles, PasswordDocument.
        # A wrong password makes a protected file fail instead of asking for one.
        document=app.Documents.Open(str(source),False,True,False,'-')
        document.ExportAsFixedFormat(str(target),17,False)  # wdExportFormatPDF
    finally:
        if document is not None:document.Close(0)           # wdDoNotSaveChanges
        if app.Documents.Count==0:app.Quit(0)
        else:app.DisplayAlerts=-1;app.Visible=True      # the user opened a file in this instance


def export_with_powerpoint(app,source,target,shared):
    """PowerPoint has one instance: with `shared` it is the user's open program."""
    alerts,security=app.DisplayAlerts,app.AutomationSecurity
    deck=None
    try:
        app.DisplayAlerts=1        # ppAlertsNone
        app.AutomationSecurity=3   # msoAutomationSecurityForceDisable
        try:deck=app.Presentations.Open(str(source),-1,0,0)  # ReadOnly, not Untitled, no window
        finally:app.AutomationSecurity=security
        deck.SaveAs(str(target),32)                          # ppSaveAsPDF
    finally:
        if deck is not None:deck.Close()
        app.DisplayAlerts=alerts
        if not shared and app.Presentations.Count==0:app.Quit()


def office_worker(kind,source,target,create=_create_office):
    """Runs in its own process, so that a stuck Office cannot stop the app."""
    import pythoncom
    source,target=Path(source),Path(target);progid,exe=OFFICE_APPS[kind]
    pythoncom.CoInitialize()
    try:
        before=_processes();shared=any(name==exe.lower() for name,_ in before.values())
        app=create(progid)
        pid=_started_by_us(before,_processes(),exe)
        if pid:(target.parent/'office.pid').write_text(str(pid))
        if kind=='pptx':export_with_powerpoint(app,source,target,shared)
        else:export_with_word(app,source,target)
        app=None
        return 0
    except Exception as exc:
        (target.parent/'office-error.txt').write_text(f'{type(exc).__name__}: {exc}'[:500],encoding='utf-8')
        return 1
    finally:pythoncom.CoUninitialize()


def _worker_command(*args):
    if getattr(sys,'frozen',False):return [sys.executable,'--office-worker',*args]
    return [sys.executable,str(Path(__file__).resolve().parent/'app.py'),'--office-worker',*args]


def _wait(proc,check,name):
    until=time.monotonic()+TIMEOUT
    while proc.poll() is None:
        check()
        if time.monotonic()>until:raise Unavailable(name+' conversion timed out.')
        time.sleep(.1)


_office_lock=threading.Lock()
def _pdf_microsoft_office(data,kind,check):
    # One at a time: Office shares global state between automation clients.
    while not _office_lock.acquire(timeout=.2):check()
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-office-',ignore_cleanup_errors=True) as folder:
            root=Path(folder).resolve();source,target=root/('input.'+kind),root/'output.pdf';source.write_bytes(data)
            proc=subprocess.Popen(_worker_command(kind,str(source),str(target)),cwd=str(root),stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:_wait(proc,check,'Microsoft Office')
            except BaseException:
                if proc.poll() is None:proc.kill();proc.wait(5)
                _stop_office(root/'office.pid',OFFICE_APPS[kind][1]);raise
            if proc.returncode or not target.is_file():raise Unavailable('Microsoft Office could not convert this file.')
            if target.stat().st_size>MAX_SIZE:raise Unavailable('Converted file exceeds the size limit.')
            return target.read_bytes()
    finally:_office_lock.release()


# ---------------------------------------------------------------- LibreOffice

def office_environment(binary):
    """Inherit the OS, but not developer paths or this app's private libraries."""
    env=os.environ.copy()
    for key in ('UNO_PATH','URE_BOOTSTRAP','UNO_TYPES','UNO_SERVICES','PYTHONHOME','PYTHONPATH'):env.pop(key,None)
    if sys.platform=='win32':
        system=Path(env.get('SystemRoot','C:/Windows'))
        env['PATH']=os.pathsep.join((str(Path(binary).parent),str(system/'System32'),str(system)))
    elif getattr(sys,'frozen',False):
        original=env.get('LD_LIBRARY_PATH_ORIG')
        if original is None:env.pop('LD_LIBRARY_PATH',None)
        else:env['LD_LIBRARY_PATH']=original
    return env


_dll_lock=threading.Lock()
@contextmanager
def _system_libraries():
    """Start an outside program without this app's private DLL folder.

    PyInstaller sets that folder for the process, and children inherit it.
    """
    if sys.platform!='win32' or not getattr(sys,'frozen',False):yield;return
    import ctypes
    kernel=ctypes.WinDLL('kernel32');kernel.SetDllDirectoryW.argtypes=[ctypes.c_wchar_p]
    with _dll_lock:
        kernel.SetDllDirectoryW(None)
        try:yield
        finally:kernel.SetDllDirectoryW(sys._MEIPASS)


def stop_owned_office_process(proc):
    """Stop only the converter launched for a private temporary profile."""
    if proc.poll() is None:
        try:
            if os.name=='nt':
                # The unique profile prevents reuse of an existing session, and
                # taskkill is restricted to our still-live launcher.
                subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],
                               stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                               timeout=2,check=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            else:os.killpg(proc.pid,signal.SIGKILL)
        except (OSError,subprocess.SubprocessError):pass
        if proc.poll() is None:
            try:proc.kill()
            except OSError:pass
    try:proc.wait(timeout=1)
    except (OSError,subprocess.SubprocessError):pass


def _pdf_libreoffice(data,kind,check):
    binary=libreoffice()
    if not binary:raise Unavailable('LibreOffice is not installed.')
    with tempfile.TemporaryDirectory(prefix='fsd-convert-',ignore_cleanup_errors=True) as folder:
        root=Path(folder);source=root/('input.'+kind);source.write_bytes(data)
        profile=root/'profile';user=profile/'user';user.mkdir(parents=True)
        # A fresh profile never inherits trusted macro locations or user
        # settings from another Office installation. Highest macro security.
        (user/'registrymodifications.xcu').write_text(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            '</item></oor:items>',encoding='utf-8')
        with _system_libraries():
            proc=subprocess.Popen([binary,'-env:UserInstallation='+profile.as_uri(),'--headless','--nologo','--nodefault','--norestore',
                                   '--convert-to','pdf','--outdir',str(root),str(source)],cwd=str(Path(binary).parent),env=office_environment(binary),
                                  stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),start_new_session=os.name!='nt')
        try:
            _wait(proc,check,'LibreOffice')
            target=root/'input.pdf'
            if proc.returncode or not target.is_file():raise Unavailable('LibreOffice could not convert this file.')
            if target.stat().st_size>MAX_SIZE:raise Unavailable('Converted file exceeds the size limit.')
            return target.read_bytes()
        finally:stop_owned_office_process(proc)


# ---------------------------------------------------------------- browser

_PAGE='''<!doctype html><html dir="%s"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title></title><style>
@page{size:A4;margin:18mm}
body{margin:0;font:12pt/1.5 Arial,"Segoe UI",Tahoma,"Noto Sans Arabic",sans-serif;overflow-wrap:anywhere}
p,h1,h2,h3,h4,h5,h6,li,td,th,pre{unicode-bidi:plaintext;text-align:start}
h1,h2,h3,h4,h5,h6{break-after:avoid}
pre{margin:0;white-space:pre-wrap;font:10.5pt/1.45 Consolas,"Courier New","DejaVu Sans Mono","Noto Sans Arabic",monospace}
pre.rtl{font-family:Arial,"Segoe UI",Tahoma,"Noto Sans Arabic",sans-serif}
img{max-width:100%%;height:auto}
table{border-collapse:collapse;max-width:100%%}td,th{border:1px solid #999;padding:3pt 6pt;vertical-align:top}td p,th p{margin:0}
hr.page{break-after:page;border:0;margin:0;height:0}
</style></head><body>%s</body></html>'''


def printable_html(data,kind,check):
    """Static page without scripts, remote addresses or local file links."""
    if kind=='txt':
        text=CONTROL.sub('',data.decode('utf-8-sig'))
        lines=[f'<pre{" class=rtl" if _RTL.search(line) else ""}>{html.escape(line) or "<br>"}</pre>' for line in text.splitlines()]
        return _PAGE%('rtl' if is_rtl(text) else 'ltr',''.join(lines))
    import mammoth
    from lxml import html as markup
    body=mammoth.convert_to_html(io.BytesIO(data),style_map="br[type='page'] => hr.page").value
    if not body.strip():raise Unavailable('The document has no content that the browser can print.')
    check();root=markup.fragment_fromstring(body,create_parent='div')
    for node in root.iter():
        for name in ('href','src'):
            value=node.get(name)
            if value is None:continue
            scheme=urlsplit(value.strip()).scheme.lower() if not value.startswith('#') else '#'
            allowed={'data'} if name=='src' else {'http','https','mailto','#'}
            if scheme not in allowed:del node.attrib[name]
    way='rtl' if is_rtl(root.text_content()) else 'ltr'
    return _PAGE%(way,markup.tostring(root,encoding='unicode'))


def _pdf_browser(data,kind,check):
    from legacy_viewer import BrowserStalled
    browsers=_browsers()
    if kind=='pptx' or not browsers:raise Unavailable('No browser can convert this file.')
    page_html=printable_html(data,kind,check)
    try:return _print_html(page_html,browsers[0],check)
    except BrowserStalled:return _print_html(page_html,browsers[1%len(browsers)],check)


def _print_html(page_html,browser,check):
    from legacy_viewer import _ordinary_viewer_page,_read_pdf_stream_to_file
    def only_blank(url):
        if url!='about:blank':raise ValueError('Unexpected page.')
        return url
    with _ordinary_viewer_page('about:blank',check,only_blank,browsers=[browser],seconds=TIMEOUT) as (page,root):
        page.command('Emulation.setScriptExecutionDisabled',{'value':True})
        page.command('Network.setBlockedURLs',{'urls':['http://*','https://*','ws://*','wss://*','ftp://*']})
        source=root/'input.html';source.write_text(page_html,encoding='utf-8')
        result=page.command('Page.navigate',{'url':source.as_uri()},seconds=30)
        if result.get('errorText'):raise Unavailable('The browser could not open the converted document.')
        until=time.monotonic()+30
        probe="location.protocol==='file:'&&document.readyState==='complete'&&[...document.images].every(i=>i.complete)"
        while True:
            check()
            answer=page.command('Runtime.evaluate',{'expression':probe,'returnByValue':True},seconds=10)
            if answer.get('result',{}).get('value') is True:break
            if time.monotonic()>until:raise Unavailable('Browser conversion timed out.')
            time.sleep(.1)
        printed=page.command('Page.printToPDF',{'printBackground':True,'preferCSSPageSize':True,'transferMode':'ReturnAsStream'},seconds=60)
        target=root/'output.pdf';_read_pdf_stream_to_file(page,printed.get('stream'),target,check)
        return target.read_bytes()


# ---------------------------------------------------------------- entry points

def make_pdf(data,kind,check,note=None):
    """Try each available converter in order; report simplified output."""
    if kind!='txt':reject_active_content(data)
    names=pdf_converters(kind)
    if not names:raise Unavailable(PPTX_NEEDS_OFFICE if kind=='pptx' else PDF_NEEDS_CONVERTER)
    prepared=None;problems=[]
    for name in names:
        check()
        try:
            if name=='browser':pdf=_pdf_browser(data,kind,check)
            else:
                # Plain text goes to Office as a DOCX with a direction for each
                # line, because Office opens Arabic text files left to right.
                if prepared is None:prepared=(build_docx([data.decode('utf-8-sig')],check,'Courier New'),'docx') if kind=='txt' else (data,kind)
                pdf=(_pdf_microsoft_office if name=='microsoft-office' else _pdf_libreoffice)(*prepared,check)
            identify(pdf)
        except (Unavailable,OSError,subprocess.SubprocessError) as exc:
            problems.append(str(exc) if isinstance(exc,Unavailable) else name+' could not start.');continue
        if name=='browser' and note:note(NOTE_BROWSER)
        return pdf
    if kind=='pptx':problems.append('PPTX needs a working Microsoft PowerPoint or LibreOffice.')
    raise Unavailable(' '.join(dict.fromkeys(problems)))


def convert(data,kind,target,check,note=None):
    """Convert bytes. `note` receives one sentence when formatting is reduced."""
    check()
    if target==kind:return data
    if target=='pdf':return make_pdf(data,kind,check,note)
    if target=='txt':return extract_text(data,kind,check).encode('utf-8-sig')
    if target=='docx':
        parts=extract_parts(data,kind,check)
        if not any(p.strip() for p in parts):raise Unavailable('No extractable text; OCR is not included.')
        result=build_docx(parts,check)
        if note and kind!='txt':note(NOTE_TEXT)
        return result
    if target=='pptx':
        result=build_pptx(data,kind,check)
        if note and kind!='txt':note(NOTE_SLIDES)
        return result
    raise ValueError('Unknown format.')
