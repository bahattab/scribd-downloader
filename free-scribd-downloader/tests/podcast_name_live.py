"""Real name-only podcast directory -> publisher RSS -> MP3 acquisition.

Known public Everand catalogue identities are test oracles, not inputs.
Only names are passed to the production search API; no RSS overrides or
private endpoints. Redacted successful transport observations parsed by REA.
"""
import argparse
import json
import sys
import tempfile
import traceback
from pathlib import Path
from email.utils import parsedate_to_datetime
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from everand_live import observed, ENTRIES, wait_jobs, verify_audio, candidate, MAX_FULL_ARCHIVE
import manager
from manager import TransferManager
from podcasts import norm, acquire_episode
from podcast_search import search_podcasts, resolve_search_result, render_everand_search

TESTS=[
    {'query':'Kids of Rutherford County','kind':'show','title':'The Kids of Rutherford County',
     'show':'The Kids of Rutherford County','publisher':'Serial Productions & The New York Times','download':'all',
     'everandCatalogueOracle':'https://www.everand.com/podcast-show/679038712/The-Kids-of-Rutherford-County'},
    {'query':'Planet Money','kind':'all','title':'Planet Money','show':'Planet Money',
     'publisher':'NPR','download':'queue',
     'everandCatalogueOracle':'https://www.everand.com/podcast-show/414107545/Planet-Money'},
    {'query':'The Santa Suit update','kind':'episode','title':'The Santa Suit (update)',
     'show':'Planet Money','publisher':'NPR','date':'2026-12-23','download':'single',
     'everandCatalogueOracle':'https://www.everand.com/podcast/1109980220/The-Santa-Suit-update'},
]

def tracked_search(query,kind='all',**kwargs):
    return search_podcasts(query,kind,transport=observed,catalogue_renderer=render_everand_search,**kwargs)
def tracked_preview(record):
    return resolve_search_result(record,transport=observed)
def tracked_acquire(spec,check,progress,rate=0):
    return acquire_episode(spec,check,progress,rate,transport=observed)

def run_case(root,case):
    folder=root/'out';m=TransferManager(root/'state',default_folder=folder)
    m.update_settings({'workers':2,'retries':0})
    row={**case,'ok':False}
    try:
        search=m.search_podcasts(case['query'],case['kind'],source='directory')
        assert 'https://' not in search['query']
        expected_kind='episode' if case.get('date') else 'show'
        matches=[r for r in search['results'] if
                 r['kind']==expected_kind and norm(r['title'])==norm(case['title']) and
                 (not r.get('show') or norm(r['show'])==norm(case['show'])) and
                 (not r.get('publisher') or norm(r['publisher'])==norm(case['publisher'])) and
                 (not case.get('date') or not r.get('date') or r['date']==case['date'])]
        # Directory duplicates of the same publication are collapsed by the engine.
        assert matches,'Expected name result not returned'
        row['resultCount']=len(search['results'])
        row['searchPartial']=search.get('partial',False)
        row['everandSearchStatus']=search.get('everandSearchStatus','not reported')
        row['publicEverandListings']=sum(r.get('everandVerified') is True for r in search['results'])
        p=None;errors=[]
        # Different editions/providers may share names. Require RSS corroboration.
        for hit in matches:
            try:
                trial=m.preview_search_podcast(search['ticket'],hit['index'])
                assert norm(trial['title'])==norm(case['show']) and norm(trial['publisher'])==norm(case['publisher'])
                if case.get('date'):
                    assert trial['total']==1 and norm(trial['episodes'][0]['title'])==norm(case['title'])
                    assert parsedate_to_datetime(trial['episodes'][0]['date']).date().isoformat()==case['date']
                p=trial;row['selected']=hit;break
            except Exception as exc:errors.append(str(exc)[:250])
        assert p,errors
        assert p['total']>0 and p['total']==len(p['episodes'])
        row.update(feed=p['feed'],publisher=p['publisher'],eligible=p['total'],
                   identityConfirmationRequired=p.get('identityConfirmationRequired',False),
                   everandVerified=p.get('everandVerified',False),discoveryMethod=p.get('discoveryMethod',''))
        confirm=p.get('identityConfirmationRequired') is True
        if confirm:
            try:m.add_podcasts(p['ticket'],None,str(folder),True,True,all_episodes=True)
            except ValueError:assert not m.snapshot()['jobs']
            else:raise AssertionError('Candidate queued without confirmation')
        row['confirmationGatePassed']=True
        q=m.add_podcasts(p['ticket'],None,str(folder),True,True,all_episodes=True,identity_confirmed=confirm)
        ids=q['ids'];assert len(ids)==p['total'] and not q['duplicates']
        dupe=m.add_podcasts(p['ticket'],None,str(folder),True,True,all_episodes=True,identity_confirmed=confirm)
        assert not dupe['ids'] and dupe['duplicates']==len(ids)
        row.update(queued=len(ids),duplicateBlocked=dupe['duplicates'],downloaded=[])
        if case['download']!='queue':
            assert len(ids)<=8 and all(candidate(e) for e in p['episodes'])
            assert sum(e['length'] for e in p['episodes'])<=MAX_FULL_ARCHIVE
            assert m.action('resume',ids)==len(ids)
            row['downloaded']=[verify_audio(j,folder) for j in wait_jobs(m,ids)]
            assert len(row['downloaded'])==len(ids)
        else:
            assert len(ids)>100 and all(j['status']=='Paused' and j['attempt']==0 for j in m.snapshot()['jobs'])
        row['ok']=True
    except Exception as exc:
        row['error']=type(exc).__name__+': '+str(exc)[:500];traceback.print_exc()
    finally:m.close()
    return row

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--report',type=Path,required=True);ap.add_argument('--har',type=Path,required=True);args=ap.parse_args()
    manager.search_podcasts=tracked_search
    manager.resolve_search_result=tracked_preview
    manager.acquire_episode=tracked_acquire
    report={'ok':False,'queryInput':'name only','cases':[]}
    with tempfile.TemporaryDirectory(prefix='fsd-podcast-name-') as d:
        root=Path(d)
        report['cases']=[run_case(root/f'case-{i}',case) for i,case in enumerate(TESTS)]
        m=TransferManager(root/'negative-state',default_folder=root/'negative-out')
        try:
            negative=[]
            for query,kind in [('', 'all'),('https://www.everand.com/podcast-show/123','all'),('Planet Money','unsupported')]:
                try:m.search_podcasts(query,kind)
                except (ValueError,TypeError):negative.append(True)
                else:negative.append(False)
            assert all(negative) and not m.snapshot()['jobs']
            report['invalidInputRejected']=True
        except Exception:report['invalidInputRejected']=False;traceback.print_exc()
        finally:m.close()
    report['ok']=all(x['ok'] for x in report['cases']) and report.get('invalidInputRejected',False)
    report['downloadedFiles']=sum(len(x.get('downloaded',[])) for x in report['cases'])
    report['queuedEpisodes']=sum(x.get('queued',0) for x in report['cases'])
    har={'log':{'version':'1.2','creator':{'name':'FSD actual name-search response observations (redacted)','version':'1'},'entries':ENTRIES}}
    for path,data in [(args.report,report),(args.har,har)]:
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,indent=2,ensure_ascii=True),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True),flush=True);return 0 if report['ok'] else 1

if __name__=='__main__':raise SystemExit(main())
