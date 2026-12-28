"""Real Windows app UI search with the app's visible Chrome, never route mocks.

The Playwright browser only drives the local UI. The app starts its own ordinary
Chrome window for catalogue navigation; its native window evidence is checked.
A rendered result is metadata, not proof of downloadable content. An ordinary
viewer observation is likewise not a verified complete capture.
"""
from __future__ import annotations
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect,sync_playwright
from queue_edit_smoke import Engine, wait_until

QUERIES=(('scribd','Research Process'),('slideshare','Research Process'),('everand','TED Talks Daily'))
EXPECTED_IDS={'scribd':'scribd:493650750'}
HOSTS={'scribd':'scribd.com','slideshare':'slideshare.net','everand':'everand.com'}
DOC_PLATFORMS=('scribd','slideshare')
TERMINAL={'Completed','Unavailable','Failed','Partial','Cancelled','Canceled'}


def tokens(value: str) -> set[str]:
    return set(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',value).casefold(),re.UNICODE))


def relevant_record(record: dict,platform: str,query: str) -> bool:
    """Exact official domain and all query words in the visible title, or known ID."""
    try:
        url=urlsplit(record['url'])
        hostname=(url.hostname or '').lower()
        if (url.scheme!='https' or hostname not in (HOSTS[platform],'www.'+HOSTS[platform])
                or url.username or url.password or url.port not in (None,443)
                or record.get('platform')!=platform or record.get('provider')!='official'
                or record.get('availability')!='unverified'):
            return False
        exact_id=EXPECTED_IDS.get(platform)
        known_id=(exact_id is not None and record.get('id')==exact_id
                  and exact_id.split(':')[-1] in url.path.split('/'))
        return bool(known_id or tokens(query)<=tokens(record['title']))
    except (KeyError,ValueError,TypeError):
        return False


def visible_evidence_ok(row:dict) -> bool:
    evidence=row.get('browserEvidence') or {}
    return (row.get('browserMode')=='visible-chrome' and
            evidence.get('chrome') is True and evidence.get('headless') is False and
            evidence.get('visibleWindowObserved') is True and evidence.get('navigationStarted') is True)


def capture_check(page,engine,root,result,record):
    """Use actual queue UI only for authorized capture; never infer it from observation."""
    platform=result['platform']
    skipped={'platform':platform,'required':True,'captureVerified':False}
    if not result['officialPassed'] or not record:
        return {**skipped,'status':'not-attempted','reason':'Official visible Chrome search not verified; no alternate viewer navigation.'}
    url=record['url']
    capture={**skipped,'url':url,'status':'unavailable'}
    # This is a source-helper diagnostic, even when running installed app search.
    # It reveals only public viewer state/page counts. It does not print or
    # capture pages. Separate evidence below is required from the actual queue.
    try:
        from legacy_viewer import observe_public_viewer
        deadline=time.monotonic()+70
        def check():
            if time.monotonic()>deadline:
                raise TimeoutError('Viewer observation timed out.')
        observation=observe_public_viewer(url,check=check)
        capture['viewerObservationSource']='source helper (ordinary visible Chrome; not a capture)'
        capture['viewerObservation']=observation
        if (observation.get('status')!='ordinary-navigation-complete' or
                observation.get('blocked') is not False or
                observation.get('visibleWindowObserved') is not True):
            capture['reason']='Ordinary viewer access/visible window was not verified; no capture attempted.'
            return capture
    except Exception as exc:
        capture.update(reason='Ordinary viewer observation did not complete.',observationError=type(exc).__name__)
        return capture
    if platform!='scribd':
        capture['reason']='Visible SlideShare viewer observation is not proof of a complete authorized capture. No verified browser capture route.'
        return capture
    # The actual app queue independently checks a public same-document original,
    # exact page count and text order, then prints using visible Chrome.
    # No privileged endpoint, hidden preview capture, alternative path, or bypass.
    try:
        page.locator('#add').click()
        expect(page.locator('#addDialog')).to_be_visible()
        page.locator('#links').fill(url)
        page.locator('#jobFolder').fill(str(root/'capture'))
        (root/'capture').mkdir(exist_ok=True)
        for fmt in page.locator('#addForm input[name=fmt]').all():
            fmt.set_checked(fmt.get_attribute('value')=='pdf')
        page.locator('#legacyViewer').check()
        page.locator('#addPaused').uncheck()
        with page.expect_response(lambda r:r.url.endswith('/api/add') and r.request.method=='POST',timeout=30000) as response:
            page.locator('#submitAdd').click()
        assert response.value.ok,'Authorized viewer request did not queue'
        queued=response.value.json()
        assert len(queued['ids'])==1,queued
        job=engine.await_job(queued['ids'][0],lambda j:j.get('status') in TERMINAL,
                             'Actual authorized viewer queue',timeout=150)
        proof=job.get('viewerEvidence') or {}
        verified=(job.get('status')=='Completed' and
                  job.get('acquisitionMethod')=='legacy-authorized-viewer' and
                  proof.get('browserMode')=='visible-chrome' and
                  proof.get('visibleWindowObserved') is True and
                  proof.get('matchedTextOrder') is True and
                  type(proof.get('pages')) is int and proof['pages']>0 and
                  any(o.get('format')=='pdf' and Path(o['path']).is_file()
                      for o in job.get('outputs',[])))
        capture.update(status=job['status'],reason=job.get('message',''),
                       captureVerified=verified,viewerEvidence=proof,
                       actualAppQueue=True)
    except Exception as exc:
        capture.update(reason='Authorized app capture could not be verified.',captureError=type(exc).__name__)
    finally:
        if page.locator('#addDialog').is_visible():
            page.locator('#addDialog [data-close=addDialog]').first.click()
    return capture


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--exe',type=Path)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    report={'actualUI':True,'installedEXE':bool(args.exe),'os':sys.platform,'search':[],
            'requestedBrowserMode':'visible-chrome','independentIndexEnabled':False,
            'allSitesReturnedResults':False,'allOfficialCataloguesReturnedResults':False,
            'visibleChromePassed':False,'realPlatformCapturePassed':False,
            'browserErrors':[],'capture':[],'releaseApproval':False}
    try:
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);engine=Engine(args,root,root,1,preserve_profile=True)
            try:
                with sync_playwright() as w:
                    target=os.environ.get('FSD_TEST_CHROMIUM') or shutil.which('chromium')
                    # The UI controller is separate from the app's Chrome.
                    browser=w.chromium.launch(headless=True,**({'executable_path':target} if target else {}))
                    page=browser.new_page(viewport={'width':1280,'height':900})
                    errors=report['browserErrors'];page.on('pageerror',lambda exc:errors.append(str(exc)[:300]))
                    page.goto(engine.url)
                    expect(page.locator('#statusNav [data-key=all]')).to_be_visible()
                    if page.locator('html').get_attribute('lang')!='en':page.locator('#lang').click()
                    candidates={}
                    for platform,query in QUERIES:
                        started=time.monotonic()
                        row_summary={'query':query,'platform':platform,'count':0,'officialPassed':False}
                        report['search'].append(row_summary)
                        try:
                            page.locator('#contentSearch').click()
                            page.locator('#contentPlatform').select_option(platform)
                            page.locator('#contentQuery').fill(query)
                            page.locator('#contentVisibleChrome').check()
                            expect(page.locator('#contentVisibleChrome')).to_be_checked()
                            page.locator('#contentIndex').uncheck()
                            with page.expect_response(lambda r:r.url.endswith('/api/content-search') and r.request.method=='POST',timeout=180000) as response:
                                page.locator('#contentSearchSubmit').click()
                            actual=response.value
                            payload=actual.request.post_data_json
                            assert payload.get('query')==query and payload.get('platform')==platform
                            assert payload.get('visibleChrome') is True and payload.get('index') is False,payload
                            result=actual.json()
                            assert actual.ok and len(result['platforms'])==1,result
                            row=result['platforms'][0];records=row['results']
                            assert row['platform']==platform
                            row_summary.update(count=len(records),officialStatus=row['officialStatus'],
                                browserMode=row.get('browserMode'),browserStatus=row.get('browserStatus'),
                                browserEvidence=row.get('browserEvidence',{}),
                                indexStatus=row['indexStatus'],indexSource=row.get('indexSource'),
                                indexAttempts=row.get('indexAttempts',[]),warnings=row.get('warnings',[]),
                                sampleUrls=[r['url'] for r in records[:3]])
                            assert row['indexStatus']=='disabled' and not row.get('indexAttempts'),row
                            expect(page.locator('.content-site')).to_have_count(1,timeout=10000)
                            cards=page.locator('.content-result')
                            expect(cards).to_have_count(len(records),timeout=10000)
                            matches=[]
                            for i,record in enumerate(records):
                                card=cards.nth(i)
                                expect(card.locator('.content-result-body strong')).to_have_text(record['title'])
                                expect(card.locator('a[href]')).to_have_attribute('href',record['url'])
                                assert record['platform']==platform and record['availability']=='unverified' and record['provider']=='official'
                                if relevant_record(record,platform,query):
                                    matches.append(record)
                            expect(page.locator('#contentSearchSubmit')).to_be_enabled()
                            matched=next((r for r in matches if r.get('id')==EXPECTED_IDS.get(platform)),matches[0] if matches else None)
                            row_summary.update(renderedExactMetadata=True,
                                relevantCount=len(matches),relevantSamples=[{'title':r['title'],'url':r['url']} for r in matches[:3]],
                                officialPassed=bool(row['officialStatus']=='results' and matched and visible_evidence_ok(row)))
                            if matched:candidates[platform]=matched
                        except Exception as exc:
                            # Report all three attempts even when one fails.
                            row_summary.update(officialPassed=False,error=type(exc).__name__,detail=str(exc)[:400])
                        finally:
                            row_summary['elapsed']=round(time.monotonic()-started,3)
                            if page.locator('#contentSearchDialog').is_visible():
                                page.locator('#contentSearchDialog [data-close=contentSearchDialog]').first.click()
                    for result in report['search']:
                        if result['platform'] in DOC_PLATFORMS:
                            report['capture'].append(capture_check(page,engine,root,result,candidates.get(result['platform'])))
                    report.update(allSitesReturnedResults=len(report['search'])==3 and not errors and all(x['count']>0 for x in report['search']),
                        allOfficialCataloguesReturnedResults=len(report['search'])==3 and not errors and all(x['officialPassed'] for x in report['search']),
                        visibleChromePassed=sys.platform=='win32' and len(report['search'])==3 and not errors and all(x['officialPassed'] for x in report['search']),
                        realPlatformCapturePassed=len(report['capture'])==2 and not errors and all(x['captureVerified'] for x in report['capture']))
                    browser.close()
            finally:engine.close()
    finally:
        args.report.parent.mkdir(exist_ok=True,parents=True)
        args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=True))
if __name__=='__main__':main()
