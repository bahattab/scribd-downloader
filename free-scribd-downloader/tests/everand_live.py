"""Live, anonymous public podcast discovery and all-queue acceptance.

Test inputs are independently observed public Everand *page* URLs, not
feed overrides. Exercise real transport and the same manager used in the
application. Do not retrieve every file in a large public archive: queue it
paused, persist/reopen and resume a small spoken-word subset. A tiny
all-eligible archive can be downloaded in full under a fixed test budget.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import re
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import manager
from documents import fetch, Unavailable, TemporaryFailure
from podcasts import list_feed, acquire_episode, norm
from manager import TransferManager, TERMINAL
from mutagen.mp3 import MP3

# Expected identities are QA oracles only; the production resolver must find
# the feed itself. The cases file never supplies a feed URL to the resolver.
CASES = Path(__file__).with_name('everand_live_cases.json')
ENTRIES = []
LOCK = threading.Lock()
MAX_TEST_AUDIO = 30 * 1024 * 1024
MAX_FULL_ARCHIVE = 80 * 1024 * 1024
MUSIC = re.compile(r'\b(?:music|song|singer|singing|band|orchestra|concert|playlist|album|musical|musician|opera|soundtrack|composition|pianist|jazz|symphony|rapper|rap|hip-hop|choir|guitar|violin|piano|DJ|drummer)\b', re.I)

def observed(url, check, progress, rate=0, **kwargs):
    stamp = datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
    started = time.monotonic()
    data, mime, filename, final = fetch(url, check, progress, rate, **kwargs)
    # Observation only: documents.fetch returns only final HTTP 200 replies.
    # Drop queries/fragments from capture; no cookies, tokens, body, or audio.
    safe = urlsplit(final)._replace(query='', fragment='').geturl()
    with LOCK:
        ENTRIES.append({'startedDateTime': stamp, 'time': (time.monotonic()-started)*1000,
            'request': {'method':'GET','url':safe,'httpVersion':'','headers':[],
                'cookies':[],'queryString':[],'headersSize':-1,'bodySize':-1},
            'response': {'status':200,'statusText':'','httpVersion':'','headers':[],
                'cookies':[],'content':{'size':len(data),'mimeType':mime},'redirectURL':'',
                'headersSize':-1,'bodySize':len(data)},
            'cache':{},'timings':{'blocked':-1,'dns':-1,'connect':-1,'ssl':-1,
                'send':-1,'wait':-1,'receive':-1}})
    return data, mime, filename, final

def tracked_list(value):
    return list_feed(value, transport=observed)

def tracked_acquire(spec, check, progress, rate=0):
    return acquire_episode(spec, check, progress, rate, transport=observed)

def checked_preview(m, case):
    p = m.preview_podcasts(case['url'])
    assert norm(p['title']) == norm(case['show']), (p['title'],case['show'])
    assert p['total'] == len(p['episodes']) and p['total'] > 0
    assert urlsplit(p['feed']).scheme == 'https'
    if case.get('publishers'):
        assert norm(p['publisher']) in {norm(x) for x in case['publishers']}, p['publisher']
    if 'episode' in case:
        assert p['total'] == 1 and norm(p['episodes'][0]['title']) == norm(case['episode']), p
        assert parsedate_to_datetime(p['episodes'][0]['date']).date().isoformat()==case['date'], p
    return p

def preview_report(case, p):
    return {'source':case['url'],'show':p['title'],'publisher':p['publisher'],
            'feed':p['feed'],'total':p['total'],
            'bulkTotal':p.get('bulkTotal'), 'discoveryMethod':p.get('discoveryMethod',''),
            'mappingNote':p.get('mappingNote',''),
            **{k:p[k] for k in ('matchedEpisodeSamples','showSource','episodeSource','directoryPublisher','episodeDateVerified','excludedMusic','identityConfirmationRequired') if k in p}}

def wait_jobs(m, ids, timeout=200):
    end=time.monotonic()+timeout; wanted=set(ids)
    while time.monotonic()<end:
        jobs=[j for j in m.snapshot()['jobs'] if j['id'] in wanted]
        if len(jobs)==len(wanted) and all(j['status'] in TERMINAL for j in jobs):
            return jobs
        time.sleep(.5)
    m.action('cancel',ids)
    raise TimeoutError('Actual podcast acquisition did not complete on time.')

def verify_audio(job, folder):
    assert job['status']=='Completed', (job['title'],job['status'],job['message'])
    assert job['sourceType']=='podcast' and len(job['outputs'])==1
    out=job['outputs'][0]; path=Path(out['path']).resolve()
    assert out['format']=='mp3' and path.parent==folder.resolve()
    payload=path.read_bytes(); digest=hashlib.sha256(payload).hexdigest()
    info=MP3(io.BytesIO(payload)).info; spec=job['podcast']
    assert 0<len(payload)==out['bytes']==spec['bytes'] and digest==spec['sha256']
    assert info.length>0 and info.sample_rate>0
    assert abs(info.length-spec['duration'])<=max(2.0,info.length*.02)
    return {'title':spec['title'],'date':spec['date'],'feed':spec['feed'],'bytes':len(payload),
            'duration_seconds':round(info.length,2),'sha256':digest,'verified':True}

def candidate(ep):
    return (ep.get('bulkEligible',True) and 0<ep['length']<=MAX_TEST_AUDIO
            and not MUSIC.search(ep['title']))

def all_queue(m, preview, folder, confirmed=False):
    # Implemented API path, not a large manual list.
    return m.add_podcasts(preview['ticket'], None, str(folder), True, True, all_episodes=True,
                          identity_confirmed=confirmed)

def verify_confirmation_gate(m, p, folder, row):
    if p.get('identityConfirmationRequired'):
        try:
            all_queue(m,p,folder)
        except ValueError:
            assert not m.snapshot()['jobs']
        else:
            raise AssertionError('Unconfirmed directory candidate entered queue')
        # Independent QA oracles were read from the public Everand pages.
        # checked_preview already checked title, publisher and episode date.
        row['identityConfirmedInQA']=True
        row['numericEverandIdVerifiedByWindows']=False
        return True
    row['identityConfirmedInQA']=False
    row['numericEverandIdVerifiedByWindows']=p.get('discoveryMethod','').startswith('everand-public-metadata')
    return False

def show_case(root,case,download=False):
    path=root/'out'; m=TransferManager(root/'state',default_folder=path)
    m.update_settings({'workers':2,'retries':0})
    row={'source':case['url'],'ok':False}
    try:
        p=checked_preview(m,case);row.update(preview_report(case,p))
        eligible=[ep for ep in p['episodes'] if ep.get('bulkEligible',True)]
        assert eligible, 'No bulk-eligible public episodes'
        confirmed=verify_confirmation_gate(m,p,path,row)
        result=all_queue(m,p,path,confirmed)
        ids=result['ids'];assert len(ids)==len(eligible) and not result['duplicates']
        assert all(j['status']=='Paused' and not j['outputs'] and j['attempt']==0 for j in m.snapshot()['jobs'])
        duplicate=all_queue(m,p,path,confirmed)
        assert not duplicate['ids'] and duplicate['duplicates']==len(ids)
        # Verify full queue survives process restart, with no network acquisition.
        m.close();m=TransferManager(root/'state',default_folder=path)
        saved=m.snapshot()['jobs'];assert len(saved)==len(ids) and {j['id'] for j in saved}==set(ids)
        assert all(j['status']=='Paused' and j['attempt']==0 for j in saved)
        row.update(all_queued=len(ids),deduplicated=duplicate['duplicates'],persisted_paused=True,
                   downloaded=[],mode='queue-only (no mass transfer)')
        if download:
            suitable=[(i,ep) for i,ep in enumerate(eligible) if candidate(ep)]
            # Download an entire tiny explicitly spoken-word series only when the
            # publisher's declared sizes and every episode title meet test limits.
            if len(suitable)==len(ids)<=8 and sum(e['length'] for _,e in suitable)<=MAX_FULL_ARCHIVE:
                chosen=ids;row['mode']='complete eligible archive'
            else:
                assert suitable,'No short clearly spoken-word candidate for live audio'
                suitable.sort(key=lambda item:item[1]['length'])
                chosen=[ids[i] for i,_ in suitable[:2]];row['mode']='bounded real subset of full paused queue'
            assert m.action('resume',chosen)==len(chosen)
            row['downloaded']=[verify_audio(j,path) for j in wait_jobs(m,chosen)]
            assert len(row['downloaded'])==len(chosen)
        row['ok']=True
    except Exception as exc:
        row['error']=f'{type(exc).__name__}: {str(exc)[:500]}'
        traceback.print_exc()
    finally:
        m.close()
    return row

def episode_case(root,case):
    path=root/'out';m=TransferManager(root/'state',default_folder=path)
    m.update_settings({'workers':1,'retries':0})
    row={'source':case['url'],'ok':False}
    try:
        p=checked_preview(m,case);row.update(preview_report(case,p))
        ep=p['episodes'][0]
        assert candidate(ep), 'Exact episode is not eligible for bounded spoken-word test'
        confirmed=verify_confirmation_gate(m,p,path,row)
        ids=m.add_podcasts(p['ticket'],[ep['index']],str(path),True,identity_confirmed=confirmed)['ids']
        assert len(ids)==1
        row['downloaded']=[verify_audio(j,path) for j in wait_jobs(m,ids)]
        assert norm(row['downloaded'][0]['title'])==norm(case['episode'])
        row['ok']=True
    except Exception as exc:
        row['error']=f'{type(exc).__name__}: {str(exc)[:500]}'
        traceback.print_exc()
    finally:
        m.close()
    return row

def negative_case(root,url):
    m=TransferManager(root/'state',default_folder=root/'out')
    try:
        try:p=m.preview_podcasts(url)
        except (Unavailable,TemporaryFailure,ValueError) as exc:
            assert not m.snapshot()['jobs']
            return {'source':url,'ok':True,'reason':str(exc)[:300]}
        if p.get('identityConfirmationRequired'):
            try:
                all_queue(m,p,root/'out')
            except ValueError as exc:
                assert not m.snapshot()['jobs']
                return {'source':url,'ok':True,'reason':'Only an unverified title candidate; queue blocked without explicit confirmation', 'confirmationRequired':True}
        return {'source':url,'ok':False,'reason':'incorrectly resolved a non-existent or unrelated ID'}
    finally:m.close()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--report',type=Path,required=True);ap.add_argument('--har',type=Path,required=True)
    args=ap.parse_args();report={'ok':False}
    manager.list_feed=tracked_list;manager.acquire_episode=tracked_acquire
    try:
        cases=json.loads(CASES.read_text(encoding='utf-8'))
        with tempfile.TemporaryDirectory(prefix='fsd-everand-live-') as d:
            root=Path(d);rows=[]
            for n,case in enumerate(cases['shows']):
                rows.append(show_case(root/f'show-{n}',case,download=case.get('download',False)))
            report['shows']=rows
            report['episodes']=[episode_case(root/f'episode-{n}',case) for n,case in enumerate(cases['episodes'])]
            report['negative']=[negative_case(root/f'negative-{n}',url) for n,url in enumerate(cases['negative'])]
            good=[r for r in rows if r['ok']]
            report['dynamicShowsResolved']=len([r for r in good if '/414106971/' not in r['source']])
            report['dynamicEpisodesResolved']=sum(r['ok'] for r in report['episodes'])
            report['confirmedCandidates']=sum(bool(r.get('identityConfirmedInQA')) for r in good+report['episodes'] if r['ok'])
            report['catalogueMatches']=sum(bool(r.get('numericEverandIdVerifiedByWindows')) for r in good+report['episodes'] if r['ok'])
            report['ok']=(report['dynamicShowsResolved']>=2 and report['dynamicEpisodesResolved']>=1
                          and any(r['all_queued']>100 for r in good)
                          and any(r['mode']=='complete eligible archive' and len(r['downloaded'])==r['all_queued'] for r in good)
                          and all(r['ok'] for r in report['negative']))
    except Exception as exc:
        report['error']=str(exc);traceback.print_exc()
    for path,obj in ((args.report,report),(args.har,{'log':{'version':'1.2',
            'creator':{'name':'FSD public HTTP final response observations (redacted)','version':'1'},'entries':ENTRIES}})):
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,indent=2,ensure_ascii=True),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True),flush=True)
    return 0 if report['ok'] else 1

if __name__=='__main__':raise SystemExit(main())
