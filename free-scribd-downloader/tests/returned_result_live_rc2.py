"""Test the actual public search result via normal routes; do not retain content."""
import sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from manager import TransferManager
from media_live import wait_jobs
from pypdf import PdfReader
url='https://www.slideshare.net/slideshow/research-process-14719283/14719283'
report={'source':url,'availability':'unverified'}
with tempfile.TemporaryDirectory() as d:
 root=Path(d);m=TransferManager(root/'state',default_folder=root)
 try:
  for mode,kwargs in [('direct',{}),('ordinaryViewer',{'legacy_viewer':True})]:
   try:
    ids=m.add([url],['pdf'],mode,str(root),True,**kwargs)['ids']
    j=wait_jobs(m,ids,150)[0]
    report[mode]={'status':j['status'],'message':j['message'],'saved':len(j['outputs'])}
    if j['outputs']:report[mode]['pages']=len(PdfReader(j['outputs'][0]['path']).pages)
   except Exception as exc:report[mode]={'error':str(exc)[:220]}
 finally:m.close()
Path('returned-result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report),flush=True)
