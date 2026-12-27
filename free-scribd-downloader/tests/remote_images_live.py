"""Actual anonymous HTTPS image downloads from original project-owned fixtures."""
import argparse,hashlib,json,re,sys,tempfile,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from manager import TransferManager
from media_live import wait_jobs
from test_remote_images import verify_order

def urls_for(commit):
    assert re.fullmatch('[a-f0-9]{40}',commit)
    base=f'https://raw.githubusercontent.com/bahattab/scribd-downloader/{commit}/free-scribd-downloader/tests/fixtures/'
    return [base+'public-page-001.png',base+'public-page-002.jpg']

def run(commit,report):
    urls=urls_for(commit)
    with tempfile.TemporaryDirectory(prefix='fsd-real-image-') as tmp:
        root=Path(tmp);out=root/'out';out.mkdir()
        manager=TransferManager(root/'state',default_folder=out)
        try:
            result=manager.add_image_urls(urls,'Original QA pages',str(out),True,expected=2)
            job=wait_jobs(manager,result['ids'],120)[0]
            assert job['status']=='Completed',job['message']
            assert len(job['outputs'])==1
            payload=Path(job['outputs'][0]['path']).read_bytes()
            report['success']={'status':job['status'],'pages':verify_order(payload),'sha256':hashlib.sha256(payload).hexdigest(),'bytes':len(payload),'urls':urls}
            negative=manager.add_image_urls([urls[0],urls[1].replace('002.jpg','missing.jpg')],'Missing page',str(out),True,expected=2)
            failed=wait_jobs(manager,negative['ids'],120)[0]
            assert failed['status']=='Unavailable',failed['message']
            assert not failed['outputs'] and not (out/'Missing page.pdf').exists()
            report['missingPage']={'status':failed['status'],'message':failed['message'],'partialOutput':False}
        finally:manager.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit',required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args();report={'ok':False,'source':'Original project-owned public test PNG/JPEG; not a platform preview.'}
    try:run(args.commit,report);report['ok']=True
    except Exception:report['failure']=traceback.format_exc();print(report['failure'],file=sys.stderr)
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return 0 if report['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
