"""Original, offline conversion fixtures for source and packaged builds.

No remote URL, network transport or publisher data is used. The Windows
launcher additionally restricts PATH and can deny outbound traffic to all
the actual executables involved in the test.
"""
from __future__ import annotations

import io
import json
from pathlib import Path
import os
import sys
import traceback

from docx import Document
from pypdf import PdfReader
from documents import Unavailable, identify
from converters import (NOTE_BROWSER, PPTX_NEEDS_OFFICE, build_docx, convert, extract_text,
                        pdf_converters)
from ocr_pipeline import _runtime, ocr_available, ocr_page

DOCX_TEXT = 'OFFLINE DOCUMENT 6389'
TXT_TEXT = 'OFFLINE PLAIN TEXT 4826'
SLIDES = ('OFFLINE PRESENTATION ONE 5824', 'OFFLINE PRESENTATION TWO 9137')
FIRST = 'PUBLIC PAGE ONE 8427'
SECOND = 'PUBLIC PAGE TWO 9513'
ARABIC = 'جامعة الملك عبد العزيز'


def fixtures():
    return (Path(sys._MEIPASS)/'offline-fixtures' if getattr(sys,'frozen',False)
            else Path(__file__).resolve().parent/'tests'/'fixtures')


def searchable_text(pdf):
    return [page.extract_text() or '' for page in PdfReader(io.BytesIO(pdf)).pages]


def run(report: Path):
    """Run actual converters in the current app process with original local data."""
    frozen_windows = sys.platform=='win32' and bool(getattr(sys,'frozen',False))
    checks={}
    result={'ok':False,'frozenWindows':frozen_windows,'checks':checks,
            'fixtureSource':'original local QA fixtures','remoteAcquisition':False}
    try:
        converters={kind:pdf_converters(kind) for kind in ('docx','pptx','txt')}
        result['converters']=converters
        if not converters['docx'] or not converters['txt']:raise RuntimeError('No PDF converter found')
        exe,tessdata=_runtime()
        if frozen_windows:
            base=Path(sys.executable).resolve().parent
            checks['bundledOcr']=exe.resolve()==(base/'ocr'/'tesseract.exe').resolve() and tessdata.resolve()==(base/'ocr'/'tessdata').resolve()
            if not all(checks.values()):raise RuntimeError('External OCR selected')
            # Microsoft Office is driven over COM; prove that the binding is packaged.
            import pythoncom
            from win32com.client import dynamic
            pythoncom.CoInitialize()
            store=dynamic.Dispatch('Scripting.Dictionary');store.Add('key','value')
            checks['comBinding']=store.Item('key')=='value';store=None
        # The same runtime conversion function used by queue jobs.
        check=lambda:None
        doc=Document();doc.add_paragraph(DOCX_TEXT)
        docx=io.BytesIO();doc.save(docx)
        notes=[]
        checks['docxPdf']=DOCX_TEXT in '\n'.join(searchable_text(convert(docx.getvalue(),'docx','pdf',check,notes.append)))
        checks['docxNote']=notes==([NOTE_BROWSER] if converters['docx'][0]=='browser' else [])
        slides=(fixtures()/'offline-sample.pptx').read_bytes()
        if converters['pptx']:
            pages=searchable_text(convert(slides,'pptx','pdf',check))
            checks['pptxPdf']=len(pages)==2 and all(expected in text for expected,text in zip(SLIDES,pages))
        else:
            try:convert(slides,'pptx','pdf',check);checks['pptxPdf']=False
            except Unavailable as exc:checks['pptxPdf']=str(exc)==PPTX_NEEDS_OFFICE
        checks['txtPdf']=TXT_TEXT in '\n'.join(searchable_text(convert(TXT_TEXT.encode('utf-8-sig'),'txt','pdf',check)))
        # Every other direction, with Arabic text read back from each result.
        mixed=(TXT_TEXT+'\n'+ARABIC).encode('utf-8-sig')
        sources={'txt':mixed,'docx':build_docx([mixed.decode('utf-8-sig')],check),'pptx':convert(mixed,'txt','pptx',check),
                 'pdf':convert(mixed,'txt','pdf',check)}
        matrix={}
        for source,data in sources.items():
            for target in ('docx','pptx','txt','pdf'):
                if target==source or (source=='pptx' and target=='pdf' and not converters['pptx']):continue
                made=convert(data,source,target,check)
                words=' '.join(extract_text(made,target,check).split())
                matrix[source+'-'+target]=identify(made,'text/plain' if target=='txt' else '')==target and TXT_TEXT in words and ARABIC in words
        result['matrix']=matrix
        checks['matrix']=len(matrix)==(12 if converters['pptx'] else 11) and all(matrix.values())
        checks['ocrLanguages']=ocr_available('eng+ara')
        pdf1,text1=ocr_page('ocr-page-001.png',(fixtures()/'ocr-page-001.png').read_bytes(),'eng',check)
        pdf2,text2=ocr_page('ocr-page-002.png',(fixtures()/'ocr-page-002.png').read_bytes(),'eng+ara',check)
        checks['ocrEnglish']=FIRST in text1 and FIRST in '\n'.join(searchable_text(pdf1))
        checks['ocrArabicMixed']=SECOND in text2 and ARABIC in text2 and bool(''.join(searchable_text(pdf2)).strip())
        checks['ocrImagePreserved']=all(len(reader.pages)==1 and len(reader.pages[0].images)>0
                                        for reader in (PdfReader(io.BytesIO(pdf1)),PdfReader(io.BytesIO(pdf2))))
        # Preserve logical sidecar order in outputs (same conversion path).
        sidecar=(text1+'\n\n'+text2).encode('utf-8')
        recognized_docx=convert(sidecar,'txt','docx',check)
        docx_text='\n'.join(p.text for p in Document(io.BytesIO(recognized_docx)).paragraphs)
        checks['ocrDocxTxt']=all(t in docx_text and t in sidecar.decode('utf-8') for t in (FIRST,SECOND,ARABIC))
        result['ok']=len(checks)==(12 if frozen_windows else 10) and all(checks.values())
    except Exception as exc:
        result['error']=type(exc).__name__
        traceback.print_exc()
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result),flush=True)
    return 0 if result['ok'] else 1
