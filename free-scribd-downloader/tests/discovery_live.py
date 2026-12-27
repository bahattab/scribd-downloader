"""Genuine anonymous HTTPS queue: dynamic IDs not in the pinned catalog + false match.
Record final successful GET observations, no response bodies, cookies or auth.
"""
import argparse, json, hashlib, tempfile, time, traceback, sys, threading
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import manager
from manager import TransferManager, TERMINAL
from documents import fetch
from official_sources import acquire_official, catalog
from pypdf import PdfReader
from docx import Document
from discovery import norm

TESTS=[
 ('https://www.scribd.com/document/807251946/1706-03762v1','1706.03762v1','Attention Is All You Need'),
 ('https://www.scribd.com/document/1072870173/2005-14165v4','2005.14165v4','Language Models are Few-Shot Learners'),
 ('https://www.scribd.com/document/1068235630/10-1371-journal-pone-0058129','10.1371/journal.pone.0058129','Human Chemokines as Antimicrobial Peptides with Direct Parasiticidal Effect on Leishmania mexicana In Vitro'),
]
NEGATIVE='https://www.scribd.com/document/1066028228/Attention-is-All-You-Need-Summary'
TITLE='https://www.scribd.com/document/861255935/Deep-Residual-Learning-for-Image-Recognition'
EDITED='https://www.scribd.com/document/999999999/1706-03762v1'
entries=[];lock=threading.Lock()
def observed(url,check,progress,rate):
    start=time.monotonic();stamp=datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
    payload,mime,filename,final=fetch(url,check,progress,rate)
    elapsed=(time.monotonic()-start)*1000
    with lock:entries.append({'startedDateTime':stamp,'time':elapsed,'request':{'method':'GET','url':final,'httpVersion':'','headers':[],'cookies':[],'queryString':[],'headersSize':-1,'bodySize':-1},
            'response':{'status':200,'statusText':'','httpVersion':'','headers':[],'cookies':[],'content':{'size':len(payload),'mimeType':mime},'redirectURL':'','headersSize':-1,'bodySize':len(payload)},'cache':{},'timings':{'blocked':-1,'dns':-1,'connect':-1,'ssl':-1,'send':-1,'wait':-1,'receive':-1}})
    return payload,mime,filename,final
def tracked_acquire(original,check,progress,rate,confirmation=None):
    return acquire_official(original,check,progress,rate,transport=observed,confirmation=confirmation)
def batch(root,tests,negative=False):
    m=TransferManager(root/'state',default_folder=root/'out')
    m.update_settings({'retries':0,'workers':2})
    try:
        urls=[t[0] for t in tests]
        assert not any(u in [x['scribdUrl'] for x in catalog()] for u in urls)
        ids=m.add(urls,['pdf','docx','txt'],'Discovery QA','',True,official=True)['ids']
        assert len(ids)==len(urls)
        until=time.monotonic()+240
        while time.monotonic()<until:
            jobs=m.snapshot()['jobs']
            if all(j['status'] in TERMINAL for j in jobs):break
            time.sleep(.25)
        confirmations={}
        if not negative:
            # Confirm only after juxtaposing the independently established test
            # fixture identifiers/titles with the dynamically returned official record.
            for j in jobs:
                if j['status']=='Unavailable':
                    expected=next(t for t in tests if t[0]==j['source'])
                    assert not j['outputs'] and not j.get('identityVerified'), 'Unconfirmed job saved files'
                    hits=[i for i,c in enumerate(j.get('candidates',[])) if c.get('canConfirm') and c.get('identifier')==expected[1] and norm(c.get('title'))==norm(expected[2])]
                    if len(hits)==1:
                        confirmations[j['id']]=True
                        assert m.action('confirmOfficial',[j['id']],hits[0])==1
            until=time.monotonic()+240
            while time.monotonic()<until:
                jobs=m.snapshot()['jobs']
                if all(j['status'] in TERMINAL for j in jobs):break
                time.sleep(.25)
        report=[]
        for j in jobs:
            row={'source':j['source'],'status':j['status'],'message':j['message'],'source_type':j['sourceType'],'identity_verified':j.get('identityVerified',False),'record':j.get('official'),'candidates':j.get('candidates',[]),'confirmation_required_and_performed':confirmations.get(j['id'],False),'formats':{}}
            expected=next(t for t in tests if t[0]==j['source'])
            if negative:
                row['ok']=j['status']=='Unavailable' and not j['outputs'] and not j.get('identityVerified')
                if j['source']==TITLE:row['ok']=row['ok'] and any(c.get('exactTitle') for c in row['candidates'])
            elif j['status']=='Completed':
                spec=j['official']
                assert j['identityVerified'] and spec['identifier']==expected[1] and norm(spec['title'])==norm(expected[2]) and spec['exactScribdFile'] is False and spec['identityBasis'] in {'public_document_metadata','public_title_author','user_confirmed_publication'}, row
                for o in j['outputs']:
                    p=Path(o['path']);data=p.read_bytes();digest=hashlib.sha256(data).hexdigest();fmt=o['format']
                    assert len(data)>0 and p.parent.resolve()==(root/'out').resolve()
                    if fmt=='pdf':assert digest==spec['sha256'] and len(PdfReader(p).pages)==spec['pages']
                    else:
                        text=p.read_text(encoding='utf-8-sig') if fmt=='txt' else ' '.join(z.text for z in Document(p).paragraphs)
                        assert norm(expected[2]) in norm(text) and norm(expected[1]) in norm(text),fmt
                    row['formats'][fmt]={'size':len(data),'sha256':digest,'verified':True}
                row['ok']=set(row['formats'])=={'pdf','docx','txt'}
            else:row['ok']=False
            report.append(row)
        return {'ok':len(report)==len(tests) and all(x['ok'] for x in report),'jobs':report}
    finally:m.close()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--report',type=Path,required=True);ap.add_argument('--har',type=Path,required=True);args=ap.parse_args()
    report={'ok':False}
    manager.acquire_official=tracked_acquire # instrument real requests; no mocked network data
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-discovery-') as d:
            root=Path(d)
            report['single']=batch(root/'single',TESTS[:1])
            report['bulk']=batch(root/'bulk',TESTS[1:])
            report['negative']=batch(root/'negative',[(NEGATIVE,'',''),(TITLE,'',''),(EDITED,'','')],True)
            report['ok']=all(x['ok'] for x in (report['single'],report['bulk'],report['negative']))
    except Exception as e:report['error']=str(e);traceback.print_exc()
    for path,obj in ((args.report,report),(args.har,{'log':{'version':'1.2','creator':{'name':'FSD actual successful fetch observation (final response only)','version':'1'},'entries':entries}})):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,indent=2,ensure_ascii=True),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True),flush=True)
    return 0 if report['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
