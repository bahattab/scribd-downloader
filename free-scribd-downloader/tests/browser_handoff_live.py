"""Replay independently observed public catalogue metadata; discover actual RSS
and download one public spoken-word enclosure, queue the remaining eligible
archive paused. Not a live browser or challenge bypass test."""
from __future__ import annotations
import argparse,json,re,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import manager
from browser_handoff import BrowserHandoffs
from manager import TransferManager
from podcast_search import resolve_search_result
from everand_live import observed, candidate, wait_jobs, verify_audio, ENTRIES, MUSIC, MAX_TEST_AUDIO
from podcasts import acquire_episode

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--report',type=Path,required=True);ap.add_argument('--har',type=Path,required=True);args=ap.parse_args()
    report={'ok':False,'mode':'recorded live browser metadata replay; current real publisher RSS and public MP3','transport':'current publisher HTTPS','checks':{}}
    manager.resolve_search_result=lambda record:resolve_search_result(record,transport=observed)
    def bounded_transport(url,check,progress,rate=0,**kw):
        kw['max_size']=min(kw.get('max_size',MAX_TEST_AUDIO),MAX_TEST_AUDIO)
        return observed(url,check,progress,rate,**kw)
    manager.acquire_episode=lambda spec,check,progress,rate=0:acquire_episode(spec,check,progress,rate,transport=bounded_transport)
    try:
        data=json.loads((Path(__file__).parent/'evidence/everand-browser-handoff-observation.json').read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory(prefix='fsd-handoff-live-') as temp:
            root=Path(temp);out=root/'out';m=TransferManager(root/'state',default_folder=out)
            try:
                m.update_settings({'retries':0,'workers':2})
                bridge=BrowserHandoffs(m._store_search_result)
                pair=bridge.start(data['query'],'all',1,58975,root)
                bridge.submit({ 'token':pair['token'],**{key:data[key] for key in ('pageUrl','cards','paginationText','hasNextPage')}})
                r=bridge.status(pair['token'])['result']
                assert len(r['results'])==40 and r['hasNext'] is True
                report['checks']['observed_cards_imported']=True
                hit=next(x for x in r['results'] if x['kind']=='show' and x['title']=='Science Vs')
                p=m.preview_search_podcast(r['ticket'],hit['index'])
                assert p['title']=='Science Vs' and p['publisher']=='Spotify Studios'
                assert p['identityConfirmationRequired'] is True and p['everandVerified'] is False
                report.update(title=p['title'],publisher=p['publisher'],feed=p['feed'],eligible=p['total'],source=hit['sourceUrl'],discoveryMethod=p.get('discoveryMethod'))
                try:m.add_podcasts(p['ticket'],None,str(out),True,True,all_episodes=True)
                except ValueError:assert not m.snapshot()['jobs']
                else:raise AssertionError('Missing identity confirmation was accepted')
                report['checks']['identity_confirmation_required']=True
                good=[ep for ep in p['episodes'] if candidate(ep)]
                unknown=[ep for ep in p['episodes'] if ep['length']==0 and not MUSIC.search(ep['title'])]
                # Some RSS publishers omit enclosure lengths. Select a clearly
                # named introductory spoken-word item, always enforce a test cap.
                intros=[ep for ep in unknown if re.search(r'\b(?:trailer|introducing|coming soon|mini|sneak peek)\b',ep['title'],re.I)]
                assert good or intros or unknown,'No spoken-word candidate'
                episode=min(good,key=lambda x:x['length']) if good else (intros or unknown)[-1]
                q=m.add_podcasts(p['ticket'],None,str(out),True,True,all_episodes=True,identity_confirmed=True)
                assert len(q['ids'])==p['bulkTotal'] and len(q['ids'])>100
                report['queued']=len(q['ids']);report['checks']['bulk_queued_paused']=all(x['status']=='Paused' for x in m.snapshot()['jobs'])
                matches=[j for j in m.snapshot()['jobs'] if j['podcast']['title']==episode['title'] and j['podcast']['date']==episode['date']]
                assert len(matches)==1
                ids=[matches[0]['id']];assert m.action('resume',ids)==1
                report['downloaded']=[verify_audio(j,out) for j in wait_jobs(m,ids)]
                report['checks']['real_public_mp3']=len(report['downloaded'])==1 and report['downloaded'][0]['verified'] is True
                report['ok']=all(report['checks'].values())
            finally:m.close()
    except Exception as error:
        report['error']=type(error).__name__+': '+str(error)[:250]
    args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    args.har.write_text(json.dumps({'log':{'version':'1.2','creator':{'name':'Free Scribd Downloader QA','version':'0.6.12'},'entries':ENTRIES}},indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2));return 0 if report['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
