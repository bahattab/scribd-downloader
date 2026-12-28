"""Windows actual app catalogue search. No fixtures, routes or captured content."""
import argparse,json,os,shutil,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect,sync_playwright
from queue_edit_smoke import Engine

QUERIES=(('scribd','Research Process'),('slideshare','Research Process'),('everand','TED Talks Daily'))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--exe',type=Path)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    report={'actualUI':True,'installedEXE':bool(args.exe),'os':sys.platform,'search':[],
            'allSitesReturnedResults':False,'allOfficialCataloguesReturnedResults':False,'releaseApproval':False}
    engine=None
    try:
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);engine=Engine(args,root,root,1)
            try:
                with sync_playwright() as w:
                    target=os.environ.get('FSD_TEST_CHROMIUM') or shutil.which('chromium')
                    browser=w.chromium.launch(headless=True,**({'executable_path':target} if target else {}))
                    page=browser.new_page(viewport={'width':1280,'height':900})
                    errors=[];page.on('pageerror',lambda exc:errors.append(str(exc)[:300]))
                    page.goto(engine.url)
                    expect(page.locator('#statusNav [data-key=all]')).to_be_visible()
                    if page.locator('html').get_attribute('lang')!='en':page.locator('#lang').click()
                    page.locator('#contentSearch').click()
                    for platform,query in QUERIES:
                        started=time.monotonic()
                        page.locator('#contentPlatform').select_option(platform)
                        page.locator('#contentQuery').fill(query)
                        page.locator('#contentIndex').check()
                        with page.expect_response(lambda r:r.url.endswith('/api/content-search') and r.request.method=='POST',timeout=180000) as response:
                            page.locator('#contentSearchSubmit').click()
                        result=response.value.json()
                        # UI display must exactly reflect real API output.
                        assert response.value.ok and len(result['platforms'])==1,result
                        row=result['platforms'][0]
                        assert row['platform']==platform
                        expect(page.locator('.content-site')).to_have_count(1,timeout=10000)
                        expect(page.locator('.content-result')).to_have_count(len(row['results']),timeout=10000)
                        expect(page.locator('#contentSearchSubmit')).to_be_enabled()
                        assert all(r['platform']==platform and r['availability']=='unverified' for r in row['results'])
                        report['search'].append({'query':query,'platform':platform,'count':len(row['results']),
                            'officialStatus':row['officialStatus'],'browserStatus':row.get('browserStatus'),
                            'indexStatus':row['indexStatus'],'indexSource':row.get('indexSource'),
                            'indexAttempts':row.get('indexAttempts',[]),'warnings':row['warnings'],
                            'sampleUrls':[r['url'] for r in row['results'][:3]],'elapsed':round(time.monotonic()-started,3)})
                    report.update(allSitesReturnedResults=all(x['count']>0 for x in report['search']),
                        allOfficialCataloguesReturnedResults=all(x['officialStatus']=='results' for x in report['search']),
                        browserErrors=errors)
                    assert not errors,errors
                    browser.close()
            finally:engine.close()
    finally:
        args.report.parent.mkdir(exist_ok=True,parents=True)
        args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
        print(json.dumps(report,ensure_ascii=True))
if __name__=='__main__':main()
