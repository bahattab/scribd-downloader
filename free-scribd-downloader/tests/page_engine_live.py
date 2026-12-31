"""Live acceptance: real search and complete download from Scribd and SlideShare.

Uses the real application window (source or --exe): search by words, select a
result, add it to the queue, wait, then check every saved file. The page count
that the site's search reported must equal the pages in the PDF. Downloaded
documents are deleted afterwards; the report holds counts and hashes only.
A site is "blocked" when an access check explains every part that failed
(search, download or both). --allow-blocked exits 0 then; any other failure
still exits 1.
"""
import argparse, hashlib, json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from docx import Document
from pptx import Presentation
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader
from queue_edit_smoke import Engine

QUERY='Research Process'
# v0.5 comparison document, and a short slideshow. Both appear for QUERY.
WANTED={'scribd':'/document/493650750/','slideshare':'/72966554'}
# Used only when search returns nothing, to show whether downloading works on
# its own. The site still counts as failed.
KNOWN={'scribd':{'url':'https://www.scribd.com/document/493650750/Research-Process','pages':11},
       'slideshare':{'url':'https://www.slideshare.net/slideshow/research-process-72966554/72966554','pages':18}}
FINAL={'Completed','Partial','Failed','Unavailable','Cancelled'}


def check_files(job,expected):
    paths={o['format']:Path(o['path']) for o in job['outputs']}
    pdf=PdfReader(paths['pdf'])
    text=paths['txt'].read_text(encoding='utf-8-sig')
    words=' '.join(p.text for p in Document(paths['docx']).paragraphs)
    contents=[len((p.extract_text() or '').strip())+sum(1 for _ in p.images) for p in pdf.pages]
    result={'pdfPages':len(pdf.pages),'expectedPages':expected,'pagesWithContent':sum(bool(n) for n in contents),
            'txtCharacters':len(text),'docxCharacters':len(words),'pdfBytes':paths['pdf'].stat().st_size,
            'pdfSha256':hashlib.sha256(paths['pdf'].read_bytes()).hexdigest()}
    slides=[any(s.shape_type==13 or s.has_text_frame and s.text_frame.text.strip() for s in slide.shapes) for slide in Presentation(paths['pptx']).slides]
    result['pptxSlides']=len(slides)
    result['ok']=(len(pdf.pages)==expected==result['pagesWithContent'] and len(slides)>=expected and all(slides) and 'research' in text.lower() and 'research' in words.lower())
    return result


def is_blocked(entry):
    search=(entry.get('search')=='unavailable' and entry.get('results')==0
            and 'challenge or access restriction' in ' '.join(entry.get('warnings',[])))
    download=entry.get('status')=='Unavailable' and 'requires access verification' in entry.get('message','')
    return not entry.get('ok') and ('error' not in entry or search) and (entry.get('downloadOk') is True or download)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--exe',type=Path);parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--allow-blocked',action='store_true')
    args=parser.parse_args();args.report.parent.mkdir(parents=True,exist_ok=True)
    report={'ok':False,'blocked':False,'installedExe':bool(args.exe),'os':sys.platform,'query':QUERY,'sites':{}}
    shots=args.report.parent/'page-engine-screenshots';shots.mkdir(exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            root=Path(folder);out=root/'out';out.mkdir()
            engine=Engine(args,root,root,1,preserve_profile=True)
            try:
                with sync_playwright() as play:
                    binary=os.environ.get('FSD_TEST_CHROMIUM')
                    browser=play.chromium.launch(**({'executable_path':binary} if binary else {}))
                    page=browser.new_page(viewport={'width':1280,'height':900});errors=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.goto(engine.url);expect(page.locator('#statusNav [data-key=all]')).to_be_visible()
                    for site,wanted in WANTED.items():
                        entry=report['sites'][site]={'ok':False}
                        page.locator('#contentSearch').click()
                        page.locator('#contentQuery').fill(QUERY);page.locator('#contentPlatform').select_option(site)
                        with page.expect_response('**/api/content-search',timeout=90000) as answer:page.locator('#contentSearchSubmit').click()
                        found=answer.value.json()['platforms'][0]
                        entry.update(search=found['officialStatus'],results=len(found['results']),warnings=found['warnings'])
                        record=next((r for r in found['results'] if wanted in r['url']),None)
                        if record is None:
                            entry['error']='Expected result not returned.'
                            page.screenshot(path=shots/f'{site}-1-search.png')
                            page.locator('[data-close=contentSearchDialog]').first.click()
                            record=KNOWN[site];page.locator('#add').click();page.locator('#links').fill(record['url'])
                        else:
                            row=page.locator('.content-result').filter(has=page.locator(f'a[href="{record["url"]}"]')).first
                            row.locator('input').check();page.screenshot(path=shots/f'{site}-1-search.png')
                            page.locator('#contentAddSelected').click();expect(page.locator('#links')).to_have_value(record['url'])
                        page.locator('#jobFolder').fill(str(out))
                        for box in page.locator('input[name=fmt]').all():box.check()
                        page.locator('#submitAdd').click();expect(page.locator('#addDialog')).not_to_be_visible()
                        started=time.monotonic();job=None
                        while time.monotonic()-started<180:
                            job=next((j for j in engine.state()['jobs'] if j['source']==record['url']),None)
                            if job and job['status'] in FINAL:break
                            time.sleep(.5)
                        entry.update(source=record['url'],status=job['status'],message=job['message'],method=job.get('acquisitionMethod'),
                                     formatErrors=job.get('formatErrors'),seconds=round(time.monotonic()-started,1))
                        page.wait_for_timeout(1500);page.screenshot(path=shots/f'{site}-2-queue.png')
                        if job['status']=='Completed':entry.update(check_files(job,record['pages']))
                        entry['downloadOk']=entry['ok'];entry['ok']=entry['ok'] and 'error' not in entry
                    report['browserErrors']=errors
                    report['ok']=not errors and all(s['ok'] for s in report['sites'].values())
                    for site in report['sites'].values():site['blocked']=is_blocked(site)
                    report['blocked']=(not errors and not report['ok'] and set(report['sites'])==set(WANTED)
                                       and all(site['ok'] or site['blocked'] for site in report['sites'].values()))
                    browser.close()
            finally:engine.close()
    except Exception as exc:
        report['error']=f'{type(exc).__name__}: {exc}'[:500]
    args.report.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))
    return 0 if report['ok'] or (args.allow_blocked and report['blocked']) else 1


if __name__=='__main__':raise SystemExit(main())
