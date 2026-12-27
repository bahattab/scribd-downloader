"""Live, ordinary HTTPS downloads only. No account, hidden endpoints or bypass."""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import TransferManager, TERMINAL, fixture_pdf
from pypdf import PdfReader
from docx import Document

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--commit',required=True)
    ap.add_argument('--report',type=Path,required=True)
    args=ap.parse_args()
    if len(args.commit)!=40 or any(c not in '0123456789abcdef' for c in args.commit):
        ap.error('Expected a Git commit SHA')
    direct=f'https://raw.githubusercontent.com/bahattab/scribd-downloader/{args.commit}/free-scribd-downloader/tests/fixtures/public-sample.pdf'
    scribd='https://www.scribd.com/document/202897220/The-Constitution-of-the-United-States-With-Amendments'
    fallback='https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf'
    result={'ok':False,'public_direct':{},'direct_attempts':[],'scribd_public_domain':{}}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'outputs';out.mkdir()
            manager=TransferManager(root/'state',default_folder=out)
            try:
                manager.update_settings({'retries':2,'workers':3})
                first=manager.add([direct],['pdf','docx','txt'],'Live fixture',str(out),True)['ids'][0]
                alternate=manager.add([fallback],['pdf','docx','txt'],'W3C public test file',str(out),True)['ids'][0]
                second=manager.add([scribd],['pdf'],'Scribd probe',str(out),True)['ids'][0]
                for _ in range(180):
                    jobs={j['id']:j for j in manager.snapshot()['jobs']}
                    if all(jobs[i]['status'] in TERMINAL for i in (first,alternate,second)):break
                    time.sleep(1)
                probe=jobs[second]
                result['scribd_public_domain']={'status':probe['status'],'message':probe['message'],'download_succeeded':probe['status']=='Completed'}
                for ident,source,marker in [(first,'repository fixture','Original sample content'),(alternate,'W3C dummy PDF','Dummy PDF file')]:
                    j=jobs[ident]
                    item={'source':source,'status':j['status'],'message':j['message'],'attempts':j['attempt'],'formats':sorted(o['format'] for o in j['outputs']),'verified':False}
                    if j['status']=='Completed':
                        files={o['format']:Path(o['path']) for o in j['outputs']}
                        item['verified']=set(files)=={'pdf','docx','txt'} and (ident!=first or files['pdf'].read_bytes()==fixture_pdf()) and marker in PdfReader(files['pdf']).pages[0].extract_text() and marker in ' '.join(p.text for p in Document(files['docx']).paragraphs) and marker in files['txt'].read_text(encoding='utf-8-sig')
                    result['direct_attempts'].append(item)
                    if item['verified']:
                        result['ok']=True
                        result['public_direct']=item
                if not result['ok']:result['public_direct']={'status':'No verified direct download'}
            finally:manager.close()
    except Exception as error:result['error']=type(error).__name__
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result),flush=True)
    return 0 if result['ok'] else 1

if __name__=='__main__':raise SystemExit(main())
