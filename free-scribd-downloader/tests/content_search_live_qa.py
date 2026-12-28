"""Actual anonymous public metadata search and v0.5 viewer gate; no content retained."""
import argparse, json, sys, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from content_search import search_public_content
from legacy_viewer import acquire_viewer_export
from documents import Unavailable, TemporaryFailure, Interrupted

URL='https://www.scribd.com/document/493650750/Research-Process'
def probe_viewer():
    result={'source':URL,'viewerExport':'unavailable','completed':False,'releaseApproval':False}
    deadline=time.monotonic()+60
    def check():
        if time.monotonic()>deadline:raise Interrupted()
    try:
        data,kind,title,evidence=acquire_viewer_export(URL,check,lambda *_:None)
        result.update(viewerExport='verified generated PDF',completed=True,bytes=len(data),evidence=evidence)
    except (Unavailable,TemporaryFailure,Interrupted,ValueError) as exc:
        result.update(reason=str(exc)[:400],error=type(exc).__name__)
    return result

def probe_search(item):
    platform,query=item
    report=search_public_content(query,platform,True)
    return {'query':query,**report['platforms'][0]}

def main():
    p=argparse.ArgumentParser();p.add_argument('--report',type=Path,required=True);args=p.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        viewer=pool.submit(probe_viewer)
        reports=list(pool.map(probe_search,[('scribd','Research Process'),('slideshare','Research Process'),('everand','TED Talks Daily')]))
        view=viewer.result()
    result={'viewer':view,'search':reports,'allSitesReturnedResults':all(r['results'] for r in reports),'releaseApproval':False}
    args.report.parent.mkdir(exist_ok=True,parents=True);args.report.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'viewer':view,'search':[{'platform':r['platform'],'officialStatus':r['officialStatus'],'indexStatus':r['indexStatus'],'count':len(r['results'])} for r in reports]},ensure_ascii=True))
if __name__=='__main__':main()
