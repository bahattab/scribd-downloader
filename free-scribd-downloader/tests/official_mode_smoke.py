"""Actual public HTTPS, integrated queue and all output formats. No mocks."""
import argparse
import hashlib
import json
import sys
import tempfile
import time
import traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from manager import TransferManager, TERMINAL
from official_sources import catalog
from official_source_preflight import SOURCES, verify_markers
from pypdf import PdfReader
from docx import Document

def run_batch(entries,root):
    manager=TransferManager(root/'state',default_folder=root/'outputs')
    try:
        ids=manager.add([x['scribdUrl'] for x in entries],['pdf','docx','txt'],'QA','',True,official=True)['ids']
        assert len(ids)==len(entries), 'Unexpected queued ID count'
        until=time.monotonic()+180
        while time.monotonic()<until:
            jobs=manager.snapshot()['jobs']
            if all(j['status'] in TERMINAL for j in jobs):break
            time.sleep(.25)
        results=[]
        for job in jobs:
            spec=next(e for e in entries if e['scribdUrl']==job['source'])
            assert job['status']=='Completed',job['message']
            assert job['sourceType']=='official' and job['identityVerified'] is True and job['official']==spec, 'Provenance/state mismatch'
            assert spec['exactScribdFile'] is False, 'Unexpected exact Scribd file claim'
            formats={}
            for output in job['outputs']:
                fmt=output['format'];p=Path(output['path']);payload=p.read_bytes();digest=hashlib.sha256(payload).hexdigest()
                assert 'Official edition' in p.name and p.parent.resolve()==(root/'outputs').resolve() and len(payload)>0, 'Filename/destination/size check: '+p.name
                if fmt=='pdf':
                    assert digest==spec['sha256'] and len(PdfReader(p).pages)==spec['pages'], 'PDF identity mismatch'
                else:
                    txt=p.read_text(encoding='utf-8-sig') if fmt=='txt' else ' '.join(para.text for para in Document(p).paragraphs)
                    assert verify_markers(txt,SOURCES[spec['id']]['markers']), 'Converted '+fmt+' identity markers missing'
                formats[fmt]={'bytes':len(payload),'sha256':digest,'verified':True}
            assert set(formats)=={'pdf','docx','txt'}, 'Output formats incomplete'
            results.append({'source':job['source'],'publisher':spec['publisher'],'url':spec['url'],'pages':spec['pages'],'scribd_pages':spec['originalPages'],'match_scope':spec['matchScope'],'exact_scribd_file':False,'identity_verified':True,'formats':formats,'ok':True})
        assert len(results)==len(entries), 'Result count mismatch'
        return {'ok':True,'count':len(results),'jobs':results}
    finally:manager.close()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--report',type=Path,required=True);args=ap.parse_args()
    report={'ok':False}
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-official-qa-') as scratch:
            root=Path(scratch);entries=catalog()
            report['single']=run_batch(entries[:1],root/'single')
            report['bulk']=run_batch(entries,root/'bulk')
            report['ok']=True
    except Exception as exc:
        report['error']=f'{type(exc).__name__}: {exc}';traceback.print_exc()
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True),flush=True)
    return 0 if report['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
