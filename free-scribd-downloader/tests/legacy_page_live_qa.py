"""Live HTTPS acceptance of automatic v0.5-style fallback on our own public data.

The immutable QA fixture is authored by the project, not a document hosted by
Scribd/SlideShare. This deliberately cannot pass the platform release gate.
"""
import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from manager import TransferManager
from media_live import wait_jobs
from pypdf import PdfReader
from docx import Document

URL='https://raw.githubusercontent.com/bahattab/scribd-downloader/19f95912c1ef9e13f6cf43150de8c779e15d3867/free-scribd-downloader/tests/fixtures/ocr-index.html'

def run(report):
    result={'ok':False,'source':URL,'scope':'original publicly posted project fixture over HTTPS, not a platform original','releaseGatePassed':False}
    with tempfile.TemporaryDirectory(prefix='fsd-legacy-live-') as directory:
        root=Path(directory);folder=root/'out';folder.mkdir()
        manager=TransferManager(root/'queue',default_folder=folder)
        try:
            ids=manager.add([URL],['pdf','docx','txt'],'Legacy live QA',str(folder),True)['ids']
            job=wait_jobs(manager,ids,90)[0]
            result.update(status=job['status'],reason=job['message'],method=job.get('acquisitionMethod'),pages=job.get('expectedPages'))
            if job['status']=='Completed':
                outputs={x['format']:Path(x['path']) for x in job['outputs']}
                pdf=PdfReader(outputs['pdf'])
                txt=outputs['txt'].read_text(encoding='utf-8-sig')
                docx='\n'.join(p.text for p in Document(outputs['docx']).paragraphs)
                result['checks']={
                    'legacyAutomatic':job.get('acquisitionMethod')=='legacy-public-pages',
                    'declaredPagesVerified':job.get('imageCountVerified') is True and job.get('expectedPages')==2,
                    'pdfPageOrder':len(pdf.pages)==2 and 'PUBLIC PAGE ONE 8427' in pdf.pages[0].extract_text() and 'PUBLIC PAGE TWO 9513' in pdf.pages[1].extract_text(),
                    'textOutputs':all(term in txt and term in docx for term in ('PUBLIC PAGE ONE 8427','PUBLIC PAGE TWO 9513','جامعة الملك عبد العزيز')),
                    'recognizedTwoPages':job.get('ocrEvidence',{}).get('recognizedPages')==2}
                result['ok']=all(result['checks'].values())
        finally:manager.close()
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
    return 0 if result['ok'] else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--report',required=True,type=Path)
    raise SystemExit(run(parser.parse_args().report))
