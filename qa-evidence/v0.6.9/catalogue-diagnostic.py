"""User-directed ordinary UI probe. Read public DOM only; no login, stealth or private API."""
import json,sys, time, re
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
sys.path.insert(0,str(Path.cwd()/'free-scribd-downloader'))
from catalogue_browser import _VISIBLE_SEARCH,_state,_url_parts
from podcast_search import everand_search_url
from playwright.sync_api import sync_playwright
TARGET=everand_search_url("Science Vs",1)
OUT=Path('qa-catalogue');OUT.mkdir(exist_ok=True)
def route_desc(url):
    p=urlsplit(url);q=parse_qs(p.query)
    return {'scheme':p.scheme,'host':p.hostname,'path':p.path if p.path in ('/search','/podcasts','/') else '[other path]',
            'queryMatches':q.get('query',[''])[0].casefold()=='science vs','podcastFilter':q.get('content_type')==['podcasts'],
            'page':q.get('page',[''])[0] if q.get('page',[''])[0].isdigit() else None,
            'allLanguages':q.get('ct_lang')==['0'] and q.get('filters')==['{"language":["0"]}'],
            'keys':sorted(k for k in q if k in {'query','content_type','page','ct_lang','filters'})}
def snapshot(page):
    d={'route':route_desc(page.url),'title':page.title()[:150]}
    try:
        raw=page.evaluate(_VISIBLE_SEARCH)
        d.update(rawCount=len(raw.get('cards',[])),visibleCards=raw.get('visibleCards'),renderedCount=page.locator('article[data-e2e="cell"]').count(),
                 ready=raw.get('ready'),pagination=raw.get('paginationText'),empty=raw.get('empty'),challenge=raw.get('challenge'),
                 state=_state(raw,_url_parts(TARGET))[0])
    except Exception as e:
        d.update(projectionError=type(e).__name__,renderedCount=page.locator('article[data-e2e="cell"]').count())
    return d
def observe(page,label,seconds=18):
    out=[];deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        try:
            d=snapshot(page);out.append(d)
            if d.get('rawCount',0)>0 or d.get('challenge') or d.get('empty'):break
        except Exception as e:out.append({'error':type(e).__name__})
        page.wait_for_timeout(1000)
    try:page.screenshot(path=str(OUT/(label+'.png')),timeout=5000)
    except Exception:pass
    return {'snapshots':out,'last':out[-1] if out else {}}
def main():
    report={}
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        ctx=browser.new_context();page=ctx.new_page()
        failures=Counter(); errs=Counter(); docs=[]
        page.on("requestfailed",lambda r:failures.update([r.resource_type]))
        page.on("pageerror",lambda e:errs.update([type(e).__name__]))
        def on_response(r):
            if r.request.resource_type=='document' and urlsplit(r.url).hostname in {'everand.com','www.everand.com'}:
                docs.append({'route':route_desc(r.url),'status':r.status})
        page.on('response',on_response)
        try:
            page.goto(TARGET,wait_until='domcontentloaded',timeout=30000)
            report['direct']=observe(page,'direct')
        except Exception as e:report['direct']={'error':type(e).__name__}
        # Ordinary interaction, not a challenge retry. Stop entirely on observed access denial.
        last=report['direct'].get('last',{})
        if not last.get('challenge') and not any(x['status'] in (401,403,429) for x in docs):
            try:
                page.goto('https://www.everand.com/podcasts',wait_until='domcontentloaded',timeout=30000)
                search=page.locator('input#header_search_input')
                search.wait_for(state='visible',timeout=15000)
                search.fill('Science Vs');search.press('Enter')
                podcasts=page.get_by_role('link',name='Podcasts',exact=True)
                podcasts.first.wait_for(state='visible',timeout=20000)
                podcasts.first.click()
                # Public language control may already be cleared from prior anonymous search.
                try:
                    english=page.get_by_role('button',name='English',exact=True)
                    english.wait_for(state='visible',timeout=8000);english.click()
                    page.get_by_role('menu',name='English').get_by_role('button',name='Clear all',exact=True).click(timeout=5000)
                except Exception: pass
                report['publicControls']=observe(page,'public-controls',24)
            except Exception as e:
                report['publicControls']={'error':type(e).__name__,'last':snapshot(page)}
        else:report['publicControls']={'notAttempted':'Access denial observed; stopped.'}
        report.update(requestFailureTypes=dict(failures),pageErrorTypes=dict(errs),publicDocumentResponses=docs,anonymous=True)
        ctx.close();browser.close()
    (OUT/'diagnostic.json').write_text(json.dumps(report,indent=2,ensure_ascii=True));print(json.dumps(report,ensure_ascii=True))
if __name__=='__main__':main()
