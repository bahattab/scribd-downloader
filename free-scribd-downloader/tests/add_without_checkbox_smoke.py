"""Real UI regression for document add/import without an extra permission checkbox.

Uses only synthetic paused URLs and a local original text file. The backend
still rejects unauthorized API requests and specialist media controls remain.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.error import HTTPError
from urllib.request import Request

from playwright.sync_api import expect, sync_playwright
from queue_edit_smoke import Engine, OPENER, wait_until

def run(args, root, report):
    output = root / 'output'
    output.mkdir()
    source = root / 'author-owned.txt'
    source.write_text('Original local document 0616.\n', encoding='utf-8')
    engine = Engine(args, root, root, 1)
    try:
        with sync_playwright() as p:
            browser_path = os.environ.get('FSD_TEST_CHROMIUM') or shutil.which('chromium')
            browser = p.chromium.launch(headless=True, **({'executable_path':browser_path} if browser_path else {}))
            page = browser.new_page(viewport={'width':1280,'height':900})
            errors = []
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.on('dialog', lambda dlg: dlg.accept())
            page.goto(engine.url, wait_until='domcontentloaded')
            expect(page.locator('#statusNav [data-key=all]')).to_be_visible()
            if page.locator('html').get_attribute('lang') != 'en':
                page.locator('#lang').click()
            page.locator('#add').click()
            expect(page.locator('#addDialog')).to_be_visible()
            expect(page.locator('#authorized')).to_have_count(0)
            expect(page.locator('[data-t=addConsentHint]')).to_be_visible()
            assert not engine.state()['jobs']
            page.locator('#links').fill('https://example.org/first.pdf\nhttps://example.org/second.pdf')
            page.locator('#jobFolder').fill(str(output))
            page.locator('#addPaused').check()
            with page.expect_response(lambda r:r.url==engine.url+'/api/add' and r.request.method=='POST') as response:
                page.locator('#submitAdd').click()
            added=response.value
            assert added.status==200 and added.request.post_data_json['authorized'] is True
            queued=wait_until(lambda:engine.state()['jobs'] if len(engine.state()['jobs'])==2 else None,'bulk queue')
            assert len(queued)==2 and all(j['status']=='Paused' for j in queued)
            ids=[j['id'] for j in queued]
            expect(page.locator('#addDialog')).not_to_be_visible()
            report['bulkPaused']=len(ids)
            page.locator('#import').click()
            expect(page.locator('#addDialog')).to_be_visible()
            expect(page.locator('#authorized')).to_have_count(0)
            page.locator('#importFile').set_input_files(str(source))
            page.locator('#jobFolder').fill(str(output))
            page.locator('input[name=fmt][value=pdf]').uncheck()
            page.locator('input[name=fmt][value=docx]').check()
            page.locator('input[name=fmt][value=txt]').check()
            with page.expect_response(lambda r:r.url.startswith(engine.url+'/api/import?') and r.request.method=='POST') as response:
                page.locator('#submitAdd').click()
            imported=response.value
            assert imported.status==200 and 'authorized=true' in imported.request.url
            job=wait_until(lambda:next((j for j in engine.state()['jobs'] if j['id'] not in ids and j['sourceType']=='local' and j['status']=='Completed'),None),'local import converted')
            assert {x['format'] for x in job['outputs']}=={'docx','txt'}
            report['localFormats']=sorted(x['format'] for x in job['outputs'])
            expect(page.locator('#addDialog')).not_to_be_visible()
            assert page.locator('#imageAuthorized').count()==1 and page.locator('#podcastAuthorized').count()==1
            report['separateMediaPermissionControlsPreserved']=True
            token=engine.api('/api/session')['token']
            data={'urls':['https://example.org/rejected.pdf'],'formats':['pdf'],'category':'','folder':str(output),'authorized':False,'paused':True}
            request=Request(engine.url+'/api/add',data=json.dumps(data).encode(),headers={'Origin':engine.url,'X-FSD-Token':token,'Content-Type':'application/json'})
            try:
                OPENER.open(request,timeout=5)
                raise AssertionError('Unauthorized API call was accepted')
            except HTTPError as exc:
                assert exc.code==400,exc.code
            assert len(engine.state()['jobs'])==3
            report['backendUnauthorizedRejected']=True
            page.locator('#menuExit').click()
            assert engine.proc.wait(timeout=30)==0
            assert not errors,errors
            report['browserErrors']=errors
            browser.close()
    finally:
        engine.close()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe',type=Path)
    p.add_argument('--report',type=Path,required=True)
    args=p.parse_args()
    report={'ok':False}
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-0616-add-qa-') as name:
            run(args,Path(name),report)
        report['ok']=True
    finally:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report))
    return 0 if report['ok'] else 1

if __name__=='__main__':
    raise SystemExit(main())
