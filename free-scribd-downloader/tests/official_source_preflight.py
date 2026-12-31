"""Live preflight of two specifically identified public-domain official editions.
No Scribd file is reproduced or claimed byte-identical to the alternative.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import io
import json
import re
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from documents import fetch, identify
from converters import extract_text, convert
from pypdf import PdfReader
from docx import Document

# These map exact Scribd document IDs to the same public-domain legal works,
# verified from their published descriptions and publisher catalog metadata.
SOURCES = {
    '202897220': {
        'title':'U.S. Constitution and Amendments', 'original_pages':17, 'pages':20,
        'url':'https://constitution.congress.gov/static/files/Literal_Print_of_Constitution_MCT_1.9.26.pdf',
        'publisher':'Congress.gov — Constitution Annotated',
        'markers':['We the People of the United States','Amendment XXVII'],
    },
    '310912574': {
        'title':'Luther v. Borden, 48 U.S. (7 How.) 1 (1849)', 'original_pages':86, 'pages':88,
        'url':'https://tile.loc.gov/storage-services/service/ll/usrep/usrep048/usrep048001/usrep048001.pdf',
        'publisher':'Library of Congress — U.S. Reports',
        'markers':['Martin Luther','Luther M. Borden','1849','Rhode Island'],
    },
}

def normalized(s):
    return re.sub(r'[^a-z0-9]','',s.casefold())

def verify_markers(text, markers):
    t=normalized(text)
    return all(normalized(marker) in t for marker in markers)

def test_one(item):
    ident, spec = item
    start=time.monotonic()
    started=datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
    report={'id':ident,'source':spec['url'],'publisher':spec['publisher'],'title':spec['title'],
            'scribd_pages_reported':spec['original_pages'],'exact_scribd_file_verified':False,'ok':False}
    entry=None
    try:
        # fetch is the existing application's TLS-verified, public HTTPS acquisition.
        payload,mime,filename,final=fetch(spec['url'],lambda:None,lambda *args:None)
        elapsed=(time.monotonic()-start)*1000
        report.update(http_success=True,mime=mime,final_url=final,sha256=hashlib.sha256(payload).hexdigest(),bytes=len(payload))
        entry={'startedDateTime':started,'time':elapsed,'request':{'method':'GET','url':final,'httpVersion':'','headers':[],'cookies':[],'queryString':[],'headersSize':-1,'bodySize':-1},
           'response':{'status':200,'statusText':'','httpVersion':'','headers':[],'cookies':[],'content':{'size':len(payload),'mimeType':mime},'redirectURL':'','headersSize':-1,'bodySize':len(payload)},
           'cache':{},'timings':{'blocked':-1,'dns':-1,'connect':-1,'ssl':-1,'send':-1,'wait':-1,'receive':-1}}
        # Require the exact reviewed publisher URL as final source.
        assert final==spec['url'],'Unexpected publisher redirect'
        assert identify(payload,mime,filename or final)=='pdf'
        reader=PdfReader(io.BytesIO(payload));report['pages']=len(reader.pages)
        assert report['pages']==spec['pages'],'Edition page count changed'
        text=extract_text(payload,'pdf',lambda:None)
        report['identity_markers_verified']=verify_markers(text,spec['markers'])
        assert report['identity_markers_verified'],'Publisher document identity markers did not match'
        outputs={}
        for fmt in ('pdf','docx','txt'):
            data=convert(payload,'pdf',fmt,lambda:None)
            if fmt=='pdf':valid=data==payload
            elif fmt=='docx':valid=verify_markers(' '.join(p.text for p in Document(io.BytesIO(data)).paragraphs),spec['markers'])
            else:valid=verify_markers(data.decode('utf-8-sig'),spec['markers'])
            outputs[fmt]={'verified':valid,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
        report['formats']=outputs;report['ok']=all(v['verified'] for v in outputs.values())
    except Exception as exc:
        report['error']=f'{type(exc).__name__}: {str(exc)[:240]}'
    return report,entry

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--report',type=Path,required=True);ap.add_argument('--har',type=Path,required=True);args=ap.parse_args()
    # A truly independent single request, followed by a concurrent two-document batch.
    single=test_one(next(iter(SOURCES.items())))
    with ThreadPoolExecutor(max_workers=2) as ex:bulk=list(ex.map(test_one,SOURCES.items()))
    results=[single,*bulk]
    report={'ok':single[0]['ok'] and all(x[0]['ok'] for x in bulk),'single':single[0],'bulk':[x[0] for x in bulk],
            'scope':'official publisher PDFs only; same legal work, different file/page layout; no Scribd login or bypass'}
    har={'log':{'version':'1.2','creator':{'name':'FSD actual fetch observation (success, final URL only; aggregate elapsed time)','version':'1'},'entries':[x[1] for x in results if x[1] is not None]}}
    for path,obj in ((args.report,report),(args.har,har)):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True),flush=True)
    return 0 if report['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
