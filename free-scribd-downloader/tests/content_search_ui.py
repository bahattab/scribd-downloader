"""Real browser UI regression for unified search, bulk queue and legacy mode."""
import argparse, json, os, shutil, tempfile, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect, sync_playwright
from queue_edit_smoke import Engine, wait_until
from content_search import search_public_content
from test_content_search import CARDS

def data():
    def transport(url,*args,**kwargs):
        platform=next(p for p in CARDS if p in url)
        return CARDS[platform],'text/html','',url
    return search_public_content('Research Process',transport=transport)
def main():
    p=argparse.ArgumentParser();p.add_argument('--exe',type=Path);p.add_argument('--report',type=Path,required=True);args=p.parse_args()
    report={'ok':False}
    try:
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);engine=Engine(args,root,root,1)
            try:
                with sync_playwright() as w:
                    browser_path=os.environ.get('FSD_TEST_CHROMIUM') or shutil.which('chromium')
                    browser=w.chromium.launch(headless=True,**({'executable_path':browser_path} if browser_path else {}))
                    page=browser.new_page(viewport={'width':1280,'height':900});errors=[]
                    page.on('pageerror',lambda exc:errors.append(str(exc)))
                    page.route('**/api/content-search',lambda route:route.fulfill(json=data()))
                    page.goto(engine.url)
                    expect(page.locator('#statusNav [data-key=all]')).to_be_visible()
                    if page.locator('html').get_attribute('lang')!='en':page.locator('#lang').click()
                    page.locator('#contentSearch').click();expect(page.locator('#contentSearchDialog')).to_be_visible()
                    page.locator('#contentQuery').fill('Research Process');page.locator('#contentSearchSubmit').click()
                    expect(page.locator('.content-site')).to_have_count(3);expect(page.locator('.content-result')).to_have_count(6)
                    expect(page.locator('.content-result input[type=checkbox]')).to_have_count(2)
                    for item in page.locator('.content-result input[type=checkbox]').all():item.check()
                    page.locator('#contentAddSelected').click();expect(page.locator('#addDialog')).to_be_visible()
                    assert len(page.locator('#links').input_value().splitlines())==2
                    page.locator('#addPaused').check();page.locator('#submitAdd').click()
                    jobs=wait_until(lambda:engine.state()['jobs'] if len(engine.state()['jobs'])==2 else None,'bulk search links')
                    assert all(j['status']=='Paused' for j in jobs)
                    expect(page.locator('#addDialog')).not_to_be_visible()
                    page.locator('#add').click();page.locator('#links').fill('https://www.scribd.com/document/493650750/Research-Process')
                    for checkbox in ('#legacyViewer','#useOfficial','#autoImageOcr'):
                        page.locator(checkbox).check()
                    for checkbox in ('#legacyViewer','#useOfficial','#autoImageOcr'):
                        expect(page.locator(checkbox)).to_be_checked()
                    page.locator('#autoOcrLanguage').select_option('eng')
                    page.locator('#addPaused').check();page.locator('#submitAdd').click()
                    jobs=wait_until(lambda:engine.state()['jobs'] if len(engine.state()['jobs'])==3 else None,'multi-method job queued')
                    job=next(j for j in jobs if j['sourceType']=='multi')
                    assert job['acquisitionModes']==['legacy_viewer','image_auto','official']
                    assert job['requestedOcrLanguage']=='eng'
                    expect(page.locator('#addDialog')).not_to_be_visible()
                    row=page.locator('#rows tr[data-id="'+job['id']+'"]')
                    row.locator('.name-cell').dblclick()
                    expect(page.locator('#editDialog')).to_be_visible()
                    for checkbox in ('#editLegacyViewer','#editUseOfficial','#editAutoImageOcr'):
                        expect(page.locator(checkbox)).to_be_checked()
                    expect(page.locator('#editAutoOcrLanguage')).to_have_value('eng')
                    page.locator('#editLegacyViewer').uncheck()
                    page.locator('#editUseOfficial').uncheck()
                    page.locator('#editAutoOcrLanguage').select_option('ara')
                    page.locator('#editAuthorized').check()
                    page.locator('#editSubmit').click()
                    def edited():
                        j=next(j for j in engine.state()['jobs'] if j['id']==job['id'])
                        return j if j['sourceType']=='image_auto' else None
                    changed=wait_until(edited,'changed acquisition selection')
                    assert changed['acquisitionModes']==['image_auto']
                    assert changed['requestedOcrLanguage']=='ara' and changed['status']=='Paused'
                    expect(page.locator('#editDialog')).not_to_be_visible()
                    row.locator('.name-cell').dblclick()
                    expect(page.locator('#editDialog')).to_be_visible()
                    expect(page.locator('#editAutoImageOcr')).to_be_checked()
                    expect(page.locator('#editLegacyViewer')).not_to_be_checked()
                    expect(page.locator('#editUseOfficial')).not_to_be_checked()
                    expect(page.locator('#editAutoOcrLanguage')).to_have_value('ara')
                    page.locator('[data-close=editDialog]').first.click()
                    page.locator('#contentSearch').click()
                    expect(page.locator('.content-result')).to_have_count(6)
                    page.locator('.content-result button').first.click();expect(page.locator('#podcastDialog')).to_be_visible()
                    assert 'everand.com/podcast-show/' in page.locator('#podcastUrl').input_value()
                    page.locator('[data-close=podcastDialog]').first.click()
                    assert not errors,errors
                    report.update(ok=True,sites=3,results=6,bulkQueued=2,viewerMode=True,multiMode=True,editableModes=True,podcastAction=True,browserErrors=errors)
                    browser.close()
            finally:engine.close()
    finally:
        args.report.parent.mkdir(exist_ok=True,parents=True);args.report.write_text(json.dumps(report,indent=2),encoding='utf-8')
if __name__=='__main__':main()

