"""Converter selection, safety checks and content of every conversion."""
from __future__ import annotations
import io
import os
from pathlib import Path
import re
import sys
import tempfile
import types
import unicodedata
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import zipfile

from docx import Document
from PIL import Image
from pptx import Presentation
from pypdf import PdfReader

import converters
from converters import Unavailable, build_docx, build_pptx, convert, extract_text, make_pdf
from documents import identify

GO=lambda:None
ENGLISH='The quick brown fox 4826 & <b>tag</b>'
ARABIC='جامعة الملك عبد العزيز في جدة ٢٠٢٦'
LINES=[ENGLISH,ARABIC,'لا إله إلا الله، الإسلام والأخلاق','العدد 1234 من أصل 5,678 صفحة','البحث العلمي Research Process في SPSS نسخة 27',
       'جامعة الملك عبد العزيز','النتائج جيّدة (2019) ثمّ أُعيدت','Hello مرحبا بكم World 42','التاريخ 1446/05/12 هـ']
TEXT='\n'.join(LINES)
TXT=TEXT.encode('utf-8-sig')
flat=lambda text:unicodedata.normalize('NFC',' '.join(text.split()))


def common(first,second):
    """Length of the longest common subsequence: words that kept their order."""
    row=[0]*(len(second)+1)
    for a in first:
        last=0
        for n,b in enumerate(second):last,row[n+1]=row[n+1],last+1 if a==b else max(row[n+1],row[n])
    return row[-1]


def saved(document):
    out=io.BytesIO();document.save(out);return out.getvalue()


def picture(color='red',size=(400,200)):
    out=io.BytesIO();Image.new('RGB',size,color).save(out,'PNG');return out.getvalue()


def sample_docx():
    doc=Document();doc.add_heading('Main heading',1)
    p=doc.add_paragraph();p.add_run('The quick br');p.add_run('own fox 4826').bold=True;p.add_run(' & <b>tag</b>')
    doc.add_paragraph(ARABIC)
    table=doc.add_table(2,2)
    for cell,text in zip([c for r in table.rows for c in r.cells],('c1','c2','خلية','c4')):cell.text=text
    doc.add_picture(io.BytesIO(picture()));doc.add_paragraph('last line')
    return saved(doc)


def sample_pptx():
    deck=Presentation()
    for text in (ENGLISH,ARABIC):
        slide=deck.slides.add_slide(deck.slide_layouts[1]);slide.shapes.title.text='Title';slide.placeholders[1].text=text
    return saved(deck)


def edited(data,name,change):
    """The same package with one part changed or added."""
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old,zipfile.ZipFile(out,'w') as new:
        for item in old.namelist():
            if item!=name:new.writestr(item,old.read(item))
        new.writestr(name,change(old.read(name) if name in old.namelist() else b''))
    return out.getvalue()


def in_body(xml):
    return lambda body:body.replace(b'<w:body>',b'<w:body>'+xml.encode(),1)


def browsers():
    if os.environ.get('FSD_TEST_CHROMIUM'):return [os.environ['FSD_TEST_CHROMIUM']]
    return converters._browsers()


def only(*names):
    """Pretend that just these converters are installed."""
    return patch.object(converters,'pdf_converters',lambda kind:[n for n in names if n!='browser' or kind!='pptx'])


class ReadingTests(unittest.TestCase):
    def test_docx_keeps_words_tables_and_notes(self):
        text=extract_text(sample_docx(),'docx',GO)
        self.assertIn(ENGLISH,text.split('\n'));self.assertIn('c1\tc2',text);self.assertIn('خلية\tc4',text)

    def test_docx_skips_deleted_moved_and_duplicate_text(self):
        xml=('<w:p><w:r><w:t>keep</w:t><w:tab/><w:t>tab</w:t></w:r><w:del><w:r><w:delText>gone</w:delText></w:r></w:del>'
             '<w:moveFrom><w:r><w:t>moved</w:t></w:r></w:moveFrom><w:ins><w:r><w:t> added</w:t></w:r></w:ins></w:p>')
        text=extract_text(edited(saved(Document()),'word/document.xml',in_body(xml)),'docx',GO)
        self.assertEqual(text.strip(),'keep\ttab added')

    def test_slides_follow_presentation_order(self):
        deck=Presentation()
        for word in ('first','second','third'):
            deck.slides.add_slide(deck.slide_layouts[5]).shapes.title.text=word
        ids=deck.slides._sldIdLst;ids.insert(0,ids[2])
        self.assertEqual(extract_text(saved(deck),'pptx',GO),'third\n\nfirst\n\nsecond')

    def test_damaged_pdf_is_reported(self):
        with self.assertRaises(Unavailable):extract_text(b'%PDF-1.4 nothing','pdf',GO)

    def test_empty_document_is_reported(self):
        with self.assertRaisesRegex(Unavailable,'No extractable text'):convert(saved(Document()),'docx','txt',GO)


class OutputTests(unittest.TestCase):
    def test_docx_direction(self):
        doc=Document(io.BytesIO(build_docx([TEXT],GO)));marked=[p.text for p in doc.paragraphs if p._p.pPr is not None and p._p.pPr.find('{*}bidi') is not None]
        self.assertIn(ARABIC,marked);self.assertNotIn(ENGLISH,marked)
        self.assertEqual([p.text for p in doc.paragraphs],LINES)

    def test_long_text_to_slides_loses_nothing(self):
        words=[f'word{n}' for n in range(6000)]
        text='\n'.join(' '.join(words[n:n+400]) for n in range(0,6000,400))
        deck=Presentation(io.BytesIO(convert(text.encode(),'txt','pptx',GO)))
        self.assertGreater(len(deck.slides),20)
        self.assertEqual(' '.join(s.text_frame.text for slide in deck.slides for s in slide.shapes if s.has_text_frame).split(),words)

    def test_docx_headings_become_slide_titles(self):
        doc=Document()
        for n in (1,2):doc.add_heading(f'Part {n}',1);doc.add_paragraph(f'Body {n}')
        deck=Presentation(io.BytesIO(convert(saved(doc),'docx','pptx',GO)))
        self.assertEqual([s.shapes.title.text for s in deck.slides],['Part 1','Part 2'])
        self.assertIn('Body 2',[s.text_frame.text for s in deck.slides[1].shapes if s.has_text_frame])

    def test_picture_pages_become_picture_slides(self):
        out=io.BytesIO();pages=[Image.new('RGB',(400,300),c) for c in ('red','blue')]
        pages[0].save(out,'PDF',save_all=True,append_images=pages[1:])
        deck=Presentation(io.BytesIO(convert(out.getvalue(),'pdf','pptx',GO)))
        self.assertEqual([[s.shape_type for s in slide.shapes] for slide in deck.slides],[[13],[13]])
        red,_,blue=Image.open(io.BytesIO(deck.slides[1].shapes[0].image.blob)).convert('RGB').getpixel((9,9))
        self.assertGreater(blue,red)
        self.assertAlmostEqual(deck.slide_height/deck.slide_width,.75,places=3)

    def test_control_characters_do_not_break_office_files(self):
        data='a\x00b\x0bc\x1bd'.encode()
        for target in ('docx','pptx'):self.assertEqual(identify(convert(data,'txt',target,GO)),target)

    def test_same_format_is_untouched(self):
        data=sample_docx();self.assertIs(convert(data,'docx','docx',GO),data)


class SafetyTests(unittest.TestCase):
    def refuse(self,data,kind,message):
        with only('microsoft-office','libreoffice','browser'),patch.object(converters,'_pdf_microsoft_office') as a,patch.object(converters,'_pdf_libreoffice') as b,patch.object(converters,'_pdf_browser') as c:
            with self.assertRaisesRegex(Unavailable,message):make_pdf(data,kind,GO)
            for call in (a,b,c):call.assert_not_called()

    def test_macros(self):
        self.refuse(edited(sample_docx(),'word/vbaProject.bin',lambda _:b'x'),'docx','Macro')
        self.refuse(edited(sample_pptx(),'ppt/vbaProject.bin',lambda _:b'x'),'pptx','Macro')

    def test_external_resources(self):
        rel=lambda kind:lambda old:old.replace(b'</Relationships>',b'<Relationship Id="x9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'+kind+b'" Target="http://example.invalid/a" TargetMode="External"/></Relationships>')
        name='word/_rels/document.xml.rels'
        for kind in (b'image',b'attachedTemplate',b'oleObject'):self.refuse(edited(sample_docx(),name,rel(kind)),'docx','External')
        converters.reject_active_content(edited(sample_docx(),name,rel(b'hyperlink')))

    def test_dde_fields_even_when_split(self):
        split='<w:p><w:r><w:instrText>DD</w:instrText></w:r><w:r><w:instrText>EAUTO c:\\\\x.exe</w:instrText></w:r></w:p>'
        simple='<w:p><w:fldSimple w:instr="DDE Excel x"/></w:p>'
        for xml in (split,simple):self.refuse(edited(sample_docx(),'word/document.xml',in_body(xml)),'docx','DDE')

    def test_browser_page_has_no_active_content(self):
        page=converters.printable_html('<script>alert(1)</script>'.encode(),'txt',GO)
        self.assertNotIn('<script',page);self.assertIn("default-src 'none'",page)
        rel=lambda old:old.replace(b'</Relationships>',b'<Relationship Id="x9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="javascript:alert(1)" TargetMode="External"/></Relationships>')
        doc=edited(sample_docx(),'word/_rels/document.xml.rels',rel)
        doc=edited(doc,'word/document.xml',in_body('<w:p><w:hyperlink r:id="x9"><w:r><w:t>link</w:t></w:r></w:hyperlink></w:p>'))
        page=converters.printable_html(doc,'docx',GO)
        self.assertIn('link',page);self.assertNotIn('javascript',page);self.assertIn('data:image/png',page)


class SelectionTests(unittest.TestCase):
    def test_order(self):
        with patch.object(converters,'microsoft_office',return_value='w'),patch.object(converters,'libreoffice',return_value='l'),patch.object(converters,'_browsers',return_value=['b']):
            self.assertEqual(converters.pdf_converters('docx'),['microsoft-office','libreoffice','browser'])
            self.assertEqual(converters.pdf_converters('txt'),['microsoft-office','libreoffice','browser'])
            self.assertEqual(converters.pdf_converters('pptx'),['microsoft-office','libreoffice'])

    def test_failure_moves_to_the_next_converter(self):
        notes=[];pdf=(Path(__file__).parent/'fixtures/public-sample.pdf').read_bytes()
        with only('microsoft-office','libreoffice','browser'),patch.object(converters,'_pdf_microsoft_office',side_effect=Unavailable('Microsoft Office conversion timed out.')) as first,patch.object(converters,'_pdf_libreoffice',side_effect=OSError) as second,patch.object(converters,'_pdf_browser',return_value=pdf):
            self.assertEqual(make_pdf(TXT,'txt',GO,notes.append),pdf)
            self.assertEqual(first.call_args.args[1],'docx');second.assert_called_once()
            self.assertEqual(notes,[converters.NOTE_BROWSER])
            with self.assertRaisesRegex(Unavailable,'timed out.*PPTX needs'):make_pdf(sample_pptx(),'pptx',GO)

    def test_full_converters_give_no_warning(self):
        notes=[];pdf=(Path(__file__).parent/'fixtures/public-sample.pdf').read_bytes()
        with only('microsoft-office','browser'),patch.object(converters,'_pdf_microsoft_office',return_value=pdf):make_pdf(sample_docx(),'docx',GO,notes.append)
        self.assertEqual(notes,[])

    def test_no_converter_explains_what_is_needed(self):
        with only():
            with self.assertRaisesRegex(Unavailable,'PowerPoint or LibreOffice'):make_pdf(sample_pptx(),'pptx',GO)
            with self.assertRaisesRegex(Unavailable,'Microsoft Edge or Google Chrome'):make_pdf(TXT,'txt',GO)

    def test_cancel_is_not_treated_as_a_converter_failure(self):
        class Stop(Exception):pass
        with only('microsoft-office','browser'),patch.object(converters,'_pdf_microsoft_office',side_effect=Stop),patch.object(converters,'_pdf_browser') as browser:
            with self.assertRaises(Stop):make_pdf(TXT,'txt',GO)
            browser.assert_not_called()

    def test_microsoft_office_registration(self):
        with tempfile.TemporaryDirectory() as folder:
            real=Path(folder)/'WINWORD.EXE';real.touch();other=Path(folder)/'wps.exe';other.touch()
            def registry(command):
                return lambda path,*_,**__:'{000209FF-0000-0000-C000-000000000046}' if path=='Word.Application\\CLSID' else command if path.endswith('LocalServer32') else None
            with patch.object(converters.sys,'platform','win32'):
                for command,found in ((f'"{real}" /Automation',str(real)),(f'{real} /Automation',str(real)),(f'"{other}"',None),(f'"{folder}/gone/WINWORD.EXE"',None),(None,None)):
                    with patch.object(converters,'_registry',registry(command)):
                        self.assertEqual(converters.microsoft_office('docx'),found);self.assertIsNone(converters.microsoft_office('pptx'))

    def test_windows_libreoffice_ignores_path(self):
        with tempfile.TemporaryDirectory() as folder:
            program=Path(folder).resolve()/'LibreOffice'/'program';program.mkdir(parents=True);(program/'soffice.com').touch()
            with patch.object(converters.sys,'platform','win32'),patch.object(converters,'_registry',return_value=None),patch.object(converters.shutil,'which',side_effect=AssertionError('PATH searched')):
                with patch.dict(os.environ,{'ProgramFiles':str(program.parents[1])},clear=True):self.assertEqual(converters.libreoffice(),str(program/'soffice.com'))
                with patch.dict(os.environ,{},clear=True):self.assertIsNone(converters.libreoffice())
                with patch.dict(os.environ,{},clear=True),patch.object(converters,'_registry',return_value=str(program)):self.assertEqual(converters.libreoffice(),str(program/'soffice.com'))
                with patch.dict(os.environ,{'PATH':'elsewhere','PYTHONHOME':'x','UNO_PATH':'y'},clear=True):
                    env=converters.office_environment(program/'soffice.com')
                    self.assertNotIn('elsewhere',env['PATH']);self.assertNotIn('PYTHONHOME',env);self.assertNotIn('UNO_PATH',env)


class MicrosoftOfficeTests(unittest.TestCase):
    """The calls to Word and PowerPoint; real Office is not available in CI."""
    def work(self,kind,app,processes):
        com=types.SimpleNamespace(CoInitialize=lambda:None,CoUninitialize=lambda:None)
        with tempfile.TemporaryDirectory() as folder,patch.dict(sys.modules,{'pythoncom':com}),patch.object(converters,'_processes',side_effect=processes):
            code=converters.office_worker(kind,folder+'/input',folder+'/output.pdf',lambda progid:app)
            pid=Path(folder)/'office.pid'
            return code,pid.read_text() if pid.exists() else None

    def test_word(self):
        app=MagicMock();app.Documents.Count=0
        def opened(*args):
            self.assertEqual((app.AutomationSecurity,app.DisplayAlerts,app.Visible),(3,0,False))
            self.assertEqual(args[1:],(False,True,False,'-'));return app.document
        app.Documents.Open.side_effect=opened
        started={7:('svchost.exe',1),50:('winword.exe',7),60:('winword.exe',9),9:('explorer.exe',1)}
        code,pid=self.work('docx',app,[{},started])
        self.assertEqual((code,pid),(0,'50'))
        self.assertEqual(app.document.ExportAsFixedFormat.call_args.args[1:],(17,False))
        app.document.Close.assert_called_once_with(0);app.Quit.assert_called_once_with(0)

    def test_word_failure_still_quits(self):
        app=MagicMock();app.Documents.Count=0;app.Documents.Open.side_effect=RuntimeError
        self.assertEqual(self.work('docx',app,[{},{}]),(1,None));app.Quit.assert_called_once_with(0)

    def test_powerpoint_of_the_user_is_never_closed(self):
        app=MagicMock();app.Presentations.Count=0;app.DisplayAlerts=2;app.AutomationSecurity=1
        def opened(*args):
            self.assertEqual(app.AutomationSecurity,3);self.assertEqual(args[1:],(-1,0,0));return app.deck
        app.Presentations.Open.side_effect=opened
        running={7:('svchost.exe',1),80:('powerpnt.exe',7)}
        self.assertEqual(self.work('pptx',app,[running,running]),(0,None))
        app.Quit.assert_not_called();app.deck.Close.assert_called_once_with()
        self.assertEqual((app.AutomationSecurity,app.DisplayAlerts),(1,2))
        self.assertEqual(app.deck.SaveAs.call_args.args[1],32)

    def test_powerpoint_started_for_us_is_closed(self):
        app=MagicMock();app.Presentations.Count=0
        self.assertEqual(self.work('pptx',app,[{},{7:('svchost.exe',1),80:('powerpnt.exe',7)}]),(0,'80'))
        app.Quit.assert_called_once_with()



class SplitLineTests(unittest.TestCase):
    """One Arabic line in Calibri, as PDFium reported it on Windows.

    It came in two pieces. The first one starts with the dots of a letter,
    which are a glyph of their own below the baseline.
    """
    CHARS=[
        ('\u064a',443.9,732.2,445.0,733.5),('\u0641',445.0,732.2,446.1,733.5),(' ',431.2,736.2,431.2,736.2),('\u062c',430.6,735.2,438.1,741.0),
        ('\u062f',425.8,737.1,431.2,742.8),('\u0629',421.1,733.2,425.2,745.2),(' ',418.4,733.2,421.1,745.2),('\u0662',394.0,733.2,400.1,745.2),
        ('\u0660',400.1,733.2,406.2,745.2),('\u0662',406.2,733.2,412.3,745.2),('\u0666',412.3,733.2,418.3,745.2),('\r',420.4,736.2,420.4,736.2),
        ('\n',420.4,736.2,420.4,736.2),('\u0629',519.6,737.1,524.5,744.8),('\u0639',523.9,737.1,529.8,740.7),('\u0645',529.2,737.1,534.0,740.9),
        ('\u0627',535.2,737.1,537.4,744.7),('\u062c',536.8,735.2,544.3,741.0),(' ',516.5,733.2,519.2,745.2),('\u0643',494.2,736.8,503.2,744.8),
        ('\u0644',502.6,737.1,506.2,744.8),('\u0645',505.6,736.9,511.6,740.6),('\u0644',511.0,737.1,513.7,744.9),('\u0627',514.2,733.2,516.5,745.2),
        (' ',485.3,736.2,485.3,736.2),('\u062f',476.4,737.1,481.9,742.8),('\u0628',481.3,733.2,485.4,745.2),('\u0639',484.8,737.1,490.6,741.9),
        (' ',473.5,733.2,476.2,745.2),('\u0632',450.7,734.1,456.3,742.4),('\u064a',454.9,733.2,459.2,745.2),('\u0632',458.0,733.2,463.3,745.2),
        ('\u0639',462.7,737.1,468.6,740.7),('\u0644',468.0,737.1,470.7,744.9),('\u0627',471.2,733.2,473.5,745.2),('\r',474.2,736.2,474.2,736.2),
    ]

    def test_pieces_become_one_line(self):
        import pypdfium2.raw as raw
        def origin(page,i,x,y):y.value=733.8 if self.CHARS[i][4]<734 else 736.2
        page=SimpleNamespace(count_chars=lambda:len(self.CHARS),get_charbox=lambda i,loose=False:self.CHARS[i][1:])
        with patch.object(raw,'FPDFText_GetUnicode',lambda page,i:ord(self.CHARS[i][0])),patch.object(raw,'FPDFText_GetCharOrigin',origin):
            self.assertEqual(converters._page_text(page),ARABIC)


class RealConversionTests(unittest.TestCase):
    """Convert with the programs that are really installed on this computer."""
    def check_matrix(self,converter):
        source={'txt':TXT,'docx':sample_docx(),'pptx':sample_pptx()};expected=[ENGLISH,ARABIC]
        with only(converter),patch.object(converters,'_browsers',return_value=browsers()):
            for kind,data in list(source.items()):
                if kind=='pptx' and converter=='browser':continue
                with self.subTest(converter=converter,source=kind):
                    pdf=convert(data,kind,'pdf',GO);source.setdefault('pdf',pdf);words=flat(extract_text(pdf,'pdf',GO))
                    for line in LINES if kind=='txt' else expected:self.assertIn(flat(line),words)
                    if kind=='pptx':self.assertEqual(len(PdfReader(io.BytesIO(pdf)).pages),2)
                    if kind=='docx':self.assertEqual(sum(len(p.images) for p in PdfReader(io.BytesIO(pdf)).pages),1)
            # Forty wrapped lines: wrapping, brackets, numbers and Latin words.
            words=('أظهرت النتائج أنّ التعليم الإلكتروني (2019) يؤثّر في الأداء Research method لدى الطلبة بنسبة 15% من العيّنة، '
                   'ولا يختلف الأثر باختلاف الجامعة؛ لأنّ الأدوات واحدة في SPSS 27 كما ذكر الباحثان. '*20).split()
            with self.subTest(converter=converter,source='long Arabic text'):
                read=extract_text(convert(' '.join(words).encode(),'txt','pdf',GO),'pdf',GO).split()
                self.assertGreater(common(words,read)/len(words),.95)
            for kind,data in source.items():
                for target in {'docx','pptx','txt'}-{kind}:
                    with self.subTest(converter=converter,source=kind,target=target):
                        made=convert(data,kind,target,GO);self.assertEqual(identify(made,'text/plain' if target=='txt' else ''),target)
                        words=flat(extract_text(made,target,GO))
                        for line in expected:self.assertIn(flat(line),words)

    @unittest.skipUnless(browsers(),'No Edge or Chrome')
    def test_arabic_lines_that_mix_fonts(self):
        """Other programs' PDFs often take Latin and Arabic from two fonts."""
        import pypdfium2,pypdfium2.raw as raw
        found=browsers()
        for font in ('Calibri,Carlito','Consolas','"Times New Roman"'):
            with self.subTest(font=font),only('browser'),patch.object(converters,'_browsers',return_value=found),patch.object(converters,'_PAGE',converters._PAGE.replace('Arial,',font+',Arial,')):
                pdf=convert(build_docx(['\n'.join(LINES[:4])],GO),'docx','pdf',GO);words=flat(extract_text(pdf,'pdf',GO))
                page=pypdfium2.PdfDocument(pdf)[0].get_textpage()
                letters=[(hex(raw.FPDFText_GetUnicode(page,i)),[round(v,1) for v in page.get_charbox(i,loose=True)]) for i in range(page.count_chars())]
                for line in LINES[:4]:self.assertIn(flat(line),words,ascii(letters))

    @unittest.skipUnless(browsers(),'No Edge or Chrome')
    def test_browser_that_stops_once_is_replaced(self):
        import legacy_viewer
        found=browsers();real=legacy_viewer._ViewerPageCDP.command;prints=[]
        def command(page,method,params=None,seconds=2):
            if method=='Page.printToPDF':
                prints.append(1)
                if len(prints)==1:raise TimeoutError('no answer in 60 s')
            return real(page,method,params,seconds)
        with only('browser'),patch.object(converters,'_browsers',return_value=found),patch.object(legacy_viewer._ViewerPageCDP,'command',command):
            self.assertIn(ENGLISH,extract_text(convert(ENGLISH.encode(),'txt','pdf',GO),'pdf',GO))
        self.assertEqual(len(prints),2)

    @unittest.skipUnless(browsers(),'No Edge or Chrome')
    def test_browser(self):
        self.check_matrix('browser')

    @unittest.skipUnless(converters.libreoffice(),'LibreOffice is not installed')
    def test_libreoffice(self):
        self.check_matrix('libreoffice')


if __name__=='__main__':unittest.main()
