"""Installed GUI submits real project-owned HTTPS image pages and verifies its PDF."""
import argparse,hashlib,json,sys,tempfile,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from queue_edit_smoke import Engine,wait_until
from remote_images_live import urls_for
from test_remote_images import verify_order

def run(args,root,report):
    screens=args.report.resolve().parent/(args.report.stem+'-screenshots');screens.mkdir(parents=True,exist_ok=True)
    engine=Engine(args,root,screens,1)
    errors=[]
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            page=browser.new_page(viewport={'width':1440,'height':1000})
            page.on('pageerror',lambda err:errors.append(str(err)))
            page.on('dialog',lambda dialog:dialog.accept())
            page.goto(engine.url)
            expect(page.locator('#statusNav [data-key=all]')).to_be_visible()
            if page.locator('html').get_attribute('lang')!='en':page.locator('#lang').click()
            page.locator('#settings').click();page.locator('#clipboardMonitor').uncheck()
            page.locator('#settingsForm button[type=submit]').click()
            expect(page.locator('#settingsDialog')).not_to_be_visible()
            page.locator('#images').click();page.locator('#imageMode').select_option('remote')
            expect(page.locator('#remoteImageArea')).to_be_visible()
            expect(page.locator('#localImageArea')).not_to_be_visible()
            urls=urls_for(args.commit)
            page.locator('#remoteImageLinks').fill('\n'.join(urls))
            page.locator('#remoteExpected').fill('3');expect(page.locator('#imageSubmit')).to_be_disabled()
            page.locator('#remoteExpected').fill('2');expect(page.locator('#imageSubmit')).to_be_enabled()
            page.locator('#imageTitle').fill('Public image UI QA')
            page.locator('#imageAuthorized').check()
            page.screenshot(path=str(screens/'01-ordered-images.png'))
            page.locator('#imageSubmit').click();expect(page.locator('#imageDialog')).not_to_be_visible()
            def completed():
                jobs=engine.state()['jobs']
                if jobs and jobs[0]['status'] in ('Completed','Unavailable','Failed','Cancelled'):return jobs[0]
            job=wait_until(completed,'remote image job terminal',120)
            assert job['status']=='Completed',job['message']
            data=Path(job['outputs'][0]['path']).read_bytes()
            report.update(pages=verify_order(data),sha256=hashlib.sha256(data).hexdigest(),status=job['status'],browser_errors=errors,expectedMismatchBlocked=True)
            assert not errors
            page.screenshot(path=str(screens/'02-completed.png'))
            page.locator('#menuExit').click();assert engine.proc.wait(timeout=30)==0
            browser.close()
    finally:engine.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',type=Path)
    parser.add_argument('--commit',required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args();report={'ok':False}
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-image-ui-') as tmp:run(args,Path(tmp).resolve(),report)
        report['ok']=True
    except BaseException:report['failure']=traceback.format_exc();print(report['failure'],file=sys.stderr)
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return 0 if report['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
