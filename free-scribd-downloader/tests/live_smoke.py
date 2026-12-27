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
    result={'ok':False,'public_direct':{},'scribd_public_domain':{}}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'outputs';out.mkdir()
            manager=TransferManager(root/'state',default_folder=out)
            try:
                manager.update_settings({'retries':0})
                first=manager.add([direct],['pdf','docx','txt'],'Live fixture',str(out),True)['ids'][0]
                second=manager.add([scribd],['pdf'],'Scribd probe',str(out),True)['ids'][0]
                for _ in range(150):
                    jobs={j['id']:j for j in manager.snapshot()['jobs']}
                    if all(jobs[i]['status'] in TERMINAL for i in (first,second)):break
                    time.sleep(1)
                j=jobs[first];probe=jobs[second]
                result['public_direct']={'status':j['status'],'message':j['message'],'formats':sorted(o['format'] for o in j['outputs'])}
                result['scribd_public_domain']={'status':probe['status'],'message':probe['message'],'download_succeeded':probe['status']=='Completed'}
                files={o['format']:Path(o['path']) for o in j['outputs']}
                result['ok']=j['status']=='Completed' and files['pdf'].read_bytes()==fixture_pdf() and 'Original sample content' in PdfReader(files['pdf']).pages[0].extract_text() and 'Original sample content' in ' '.join(p.text for p in Document(files['docx']).paragraphs) and 'Original sample content' in files['txt'].read_text(encoding='utf-8-sig')
            finally:manager.close()
    except Exception as error:result['error']=type(error).__name__
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result),flush=True)
    return 0 if result['ok'] else 1

if __name__=='__main__':raise SystemExit(main())
