"""Live observations, not release acceptance. Discard document/media bytes."""
import sys,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from media_live import checked_preview,select_spoken_episodes,inspect_mp3,wait_jobs,TED_SHOW_URL,SLIDESHARE_URL
from manager import TransferManager
from content_search import search_public_content
from pypdf import PdfReader
report={}
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    m=TransferManager(root/'state',default_folder=root)
    try:
        for site,url in [('scribd','https://www.scribd.com/document/493650750/Research-Process'),('slideshare',SLIDESHARE_URL),('everand',TED_SHOW_URL)]:
            r=report[site]={}
            try:
                hit=search_public_content('TED Talks Daily' if site=='everand' else 'Research Process',site,True,visible_chrome=True)['platforms'][0]
                r.update(search=hit['officialStatus'],index=hit['indexStatus'],indexSource=hit['indexSource'],indexAttempts=hit['indexAttempts'],count=len(hit['results']),warnings=hit['warnings'],records=[{'title':x['title'],'url':x['url']} for x in hit['results'][:3]])
            except Exception as exc:r['searchError']=str(exc)[:220]
            try:
                if site=='everand':
                    preview=checked_preview(m,url)
                    episode=select_spoken_episodes(preview)[0]
                    ids=m.add_podcasts(preview['ticket'],[episode['index']],str(root),True)['ids']
                    r['source']='publisher RSS via Everand link'
                else:
                    ids=m.add([url],['pdf'],'QA direct',str(root),True)['ids']
                    direct=wait_jobs(m,ids,120)[0]
                    r['direct']={'status':direct['status'],'message':direct['message'],'saved':len(direct['outputs'])}
                    ids=m.add([url],['pdf'],'QA',str(root),True,legacy_viewer=True)['ids']
                j=wait_jobs(m,ids,180)[0]
                r.update(status=j['status'],message=j['message'],saved=len(j['outputs']))
                if j['outputs']:
                    if site=='everand':r['verifiedAudio']=inspect_mp3(j,root,episode)['verified']
                    else:r['printedPages']=len(PdfReader(j['outputs'][0]['path']).pages)
            except Exception as exc:r['downloadError']=str(exc)[:240]
            print(site,json.dumps(r),flush=True)
        # A separate, real SlideShare result found by the public web index.
        url='https://www.slideshare.net/slideshow/research-processpptx-251965707/251965707'
        r=report['slideshareResearch']={'source':url}
        try:
            ids=m.add([url],['pdf'],'QA research',str(root),True,legacy_viewer=True)['ids']
            j=wait_jobs(m,ids,120)[0]
            r.update(status=j['status'],message=j['message'],saved=len(j['outputs']))
            if j['outputs']:r['printedPages']=len(PdfReader(j['outputs'][0]['path']).pages)
        except Exception as exc:r['downloadError']=str(exc)[:240]
        print('slideshareResearch',json.dumps(r),flush=True)
    finally:m.close()
Path(sys.argv[1]).write_text(json.dumps(report,indent=2),encoding='utf8')
with open(__import__('os').environ.get('GITHUB_STEP_SUMMARY','summary.txt'),'a',encoding='utf8') as out:
    out.write('### Live QA observations (no acceptance implied)\n```json\n'+json.dumps(report,indent=2)+'\n```\n')
