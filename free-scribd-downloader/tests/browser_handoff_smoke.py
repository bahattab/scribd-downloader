"""Replay observed public cards in Chromium; execute installed extension + real app.

Requires Playwright and `python -m playwright install chromium`. No external
Everand requests; the HTML is a fixture built from the separately recorded
live observation. Chromium toolbar activation is not Playwright page DOM; only the browser
API calls relying on that toolbar action are substituted in the popup test. Production
popup JS, projection JS, validation, extension-origin HTTP and engine are real.
"""
from __future__ import annotations
import argparse
import html
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler, Request
from urllib.parse import urlsplit, parse_qs

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OBSERVATION = ROOT / 'tests/evidence/everand-browser-handoff-observation.json'


def fixture(cards, pagination, has_next, *, heading='Search', title='Search | Everand', extra=''):
    rows = ''.join(f'<article data-e2e="cell"><a href="{html.escape(c["url"], quote=True)}">Public podcast</a>'
                   f'<div data-e2e="title">{html.escape(c["title"])}</div></article>' for c in cards)
    next_state = '' if has_next else ' disabled aria-disabled="true"'
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title></head>'
            f'<body><h1>{html.escape(heading)}</h1><p>{html.escape(pagination)}</p>{extra}{rows}'
            f'<nav aria-label="Pagination"><button aria-label="Next"{next_state}>Next</button></nav></body></html>')


def wait(fn, timeout=45):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            value=fn()
            if value:return value
        except (OSError, ValueError):pass
        time.sleep(.15)
    raise AssertionError('Timed out waiting for engine')


def run(args, root, report):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    origin=f'http://127.0.0.1:{port}'
    engine=([str(args.exe.resolve())] if args.exe else [sys.executable,str(ROOT/'app.py')])
    extension=(args.exe.resolve().parent if args.exe else ROOT)/'browser-extension'
    assert (extension/'manifest.json').is_file(), 'Packaged extension missing'
    manifest=json.loads((extension/'manifest.json').read_text(encoding='utf-8'))
    assert manifest['manifest_version']==3 and set(manifest['permissions'])=={'activeTab','scripting','clipboardWrite'}
    assert manifest.get('host_permissions')==['http://127.0.0.1/*']
    assert not manifest.get('content_scripts') and not manifest.get('optional_host_permissions')
    report['checks']['packaged_manifest_minimal_permissions']=True
    opener=build_opener(ProxyHandler({}))
    def get(path):
        with opener.open(origin+path,timeout=4) as response:return json.load(response)
    def post(path,body):
        req=Request(origin+path,data=json.dumps(body).encode(),headers={'Origin':origin,'X-FSD-Token':session,'Content-Type':'application/json'})
        with opener.open(req,timeout=4) as response:return json.load(response)
    with (root/'engine.log').open('wb') as logfile:
        proc=subprocess.Popen(engine+['--data-dir',str(root/'data'),'--port',str(port),'--no-browser'],cwd=ROOT,stdout=logfile,stderr=subprocess.STDOUT)
        session=''
        try:
            health=wait(lambda:get('/api/health'))
            report['version']=health['version']
            session=get('/api/session')['token']
            obs=json.loads(OBSERVATION.read_text(encoding='utf-8'))
            with sync_playwright() as pw:
                launch={'headless':True,'channel':'chromium','args':[f'--disable-extensions-except={extension}',f'--load-extension={extension}']}
                if args.chromium:launch.update(executable_path=str(args.chromium.resolve()));launch.pop('channel',None)
                context=pw.chromium.launch_persistent_context(str(root/'profile'),**launch)
                try:
                    # Discover the installed extension using Chromium's visible extension manager.
                    settings=context.new_page();settings.goto('chrome://extensions/')
                    item=settings.locator('extensions-item').filter(has_text=manifest['name'])
                    expect(item).to_have_count(1,timeout=15000)
                    ext_id=item.get_attribute('id')
                    assert ext_id and len(ext_id)==32 and all(c in 'abcdefghijklmnop' for c in ext_id)
                    settings.close()
                    popup=context.new_page();popup.goto(f'chrome-extension://{ext_id}/popup.html')
                    runtime=popup.evaluate('() => ({id:chrome.runtime.id,manifest:chrome.runtime.getManifest()})')
                    assert runtime['id']==ext_id and runtime['manifest']['name']==manifest['name']
                    report['checks']['installed_extension_popup']=True
                    # Read the *loaded extension module* and execute its exact production projection
                    # against a real rendered page. The network request for the fixture is intercepted,
                    # never sent to Everand. No browser/network security flags are disabled.
                    projection=popup.evaluate("async () => (await import('./projection.mjs')).collectVisiblePage.toString()")
                    public_projection=popup.evaluate("async () => (await import('./document-links.mjs')).collectVisiblePublicFiles.toString()")
                    doc_url='https://www.scribd.com/presentation/123/Test'
                    fixture_html="""<title>Original QA fixture</title><a download href="https://publisher.org/pages/first.png">Download page 1</a><a href="https://publisher.org/pages/second.jpg">Download page 2</a><a href="https://publisher.org/preview/third.jpg">Download preview</a><div hidden><a download href="https://publisher.org/hidden.png">Download hidden</a></div><a download href="https://img.scribdassets.com/locked.png">Download</a><a href="https://publisher.org/ordinary.png">View</a>"""
                    context.route(doc_url,lambda route:route.fulfill(status=200,content_type='text/html',body=fixture_html))
                    doc_site=context.new_page();doc_site.goto(doc_url)
                    public_snapshot=doc_site.evaluate('('+public_projection+')',doc_url)
                    assert public_snapshot=={'status':'ready','pageUrl':doc_url,'links':['https://publisher.org/pages/first.png','https://publisher.org/pages/second.jpg']},public_snapshot
                    doc_site.evaluate("document.title='Client Challenge'")
                    assert doc_site.evaluate('('+public_projection+')',doc_url)['status']=='challenge'
                    doc_site.close()
                    report['checks']['explicit_public_image_anchors_only']=True
                    context.route('https://www.everand.com/**',lambda route:route.abort())
                    app=context.new_page();app.goto(origin)
                    app.locator('#podcast').click()
                    expect(app.locator('#podcastDialog')).to_be_visible()
                    app.locator('#podcastSearchSource').select_option('browser')
                    app.locator('#podcastSearchQuery').fill(obs['query'])
                    status_responses=[]
                    app.on('response',lambda response:status_responses.append(response) if response.url==origin+'/api/browser-handoff-status' else None)
                    app.locator('#podcastSearchBtn').click()
                    expect(app.locator('#podcastHandoffPanel')).to_be_visible()
                    expect(app.locator('#podcastHandoffCode')).not_to_have_value('')
                    code=app.locator('#podcastHandoffCode').input_value()
                    assert Path(app.locator('#podcastHandoffFolder').input_value()).resolve()==extension.resolve()
                    public_url=app.locator('#podcastHandoffOpen').get_attribute('href')
                    expected_url=urlsplit(obs['pageUrl']);paired_url=urlsplit(public_url)
                    assert (paired_url.scheme,paired_url.netloc,paired_url.path)==(expected_url.scheme,expected_url.netloc,expected_url.path)
                    assert parse_qs(paired_url.query)==parse_qs(expected_url.query)
                    first={'pageUrl':public_url,'code':code,'token':code.rsplit(':',1)[1]}
                    initial_content=fixture(obs['cards'],obs['paginationText'],obs['hasNextPage'])
                    context.route(public_url,lambda route:route.fulfill(status=200,content_type='text/html; charset=utf-8',body=initial_content),times=1)
                    with app.expect_popup() as opened:app.locator('#podcastHandoffOpen').click()
                    site=opened.value;site.wait_for_load_state('load')
                    assert site.url==public_url
                    report['checks']['application_ui_pair_and_open']=True
                    def render(page_url, content):
                        site.route(page_url,lambda route:route.fulfill(status=200,content_type='text/html; charset=utf-8',body=content),times=1)
                        site.goto(page_url,wait_until='load')
                        return site.evaluate('('+projection+')',page_url)
                    def pair():
                        return post('/api/browser-handoff-start',{'query':obs['query'],'kind':'all','page':1})
                    def status(p):return post('/api/browser-handoff-status',{'token':p['token']})
                    def visit(p,snapshot):
                        # A real extension page cannot gain activeTab from a page-DOM click;
                        # substitute only the two privileged browser-action APIs. fetch,
                        # validation, runtime/extension origin, HTML projection and engine stay real.
                        popup.evaluate('''([url,snapshot]) => {
                            window.__toolbarCalls=[];
                            chrome.tabs.query=async (params)=>{window.__toolbarCalls.push(['query',params]);return [{id:1,url}]};
                            chrome.scripting.executeScript=async (params)=>{
                                if (params.args[0]!==url || params.func.name!=='collectVisiblePage' || params.target.tabId!==1) throw Error('Unexpected injection');
                                window.__toolbarCalls.push(['project']);return [{result:snapshot}];
                            };
                        }''',[p['pageUrl'],snapshot])
                        popup.locator('#pairing').fill(p['code']);popup.locator('#anonymous').check()
                        popup.locator('#send').click()
                    snapshot=site.evaluate('('+projection+')',public_url)
                    assert snapshot['status']=='ready' and snapshot['cards']==obs['cards']
                    assert snapshot['paginationText']==obs['paginationText'] and snapshot['hasNextPage'] is True
                    report['checks']['real_dom_projection_replayed_observation']=len(snapshot['cards'])==40
                    # Confirm anonymous checkbox consent is actually mandatory; no fetch before click.
                    popup.locator('#pairing').fill(first['code']);popup.locator('#send').click()
                    assert status(first)['status']=='pending'
                    report['checks']['no_implicit_upload']=True
                    popup.bring_to_front();visit(first,snapshot)
                    expect(popup.locator('#status')).to_have_attribute('data-kind','success',timeout=20000)
                    expect(app.locator('#podcastSearchList li')).to_have_count(40,timeout=20000)
                    expect(app.locator('#podcastHandoffPanel')).not_to_be_visible()
                    expect(app.locator('#podcastSearchNext')).to_be_enabled()
                    received=next((r.json()['result'] for r in status_responses if r.ok and r.json().get('status')=='ready'),None)
                    assert received is not None;assert received['cataloguePublicCards']==40 and received['hasNext'] is True
                    assert received['catalogueTotal']==obs['total'] and received['catalogueStatus']=='user-browser-observed'
                    assert all(x['everandVerified'] is False and x['everandListed'] is False for x in received['results'])
                    assert any(x['sourceUrl']==obs['cards'][0]['url'] for x in received['results'])
                    expect(popup.locator('#pairing')).to_have_value('')
                    assert popup.evaluate('window.__toolbarCalls.map(x=>x[0])')==['query','project']
                    report['checks']['real_extension_origin_http_received']=True
                    report['cards']=received['cataloguePublicCards']
                    # A reused pairing code is rejected, even through the genuine popup.
                    visit(first,snapshot)
                    expect(popup.locator('#status')).to_have_attribute('data-kind','error',timeout=20000)
                    report['checks']['one_use_token_replay_rejected']=True
                    # Challenge overlay with underlying cards must never send anything.
                    blocked=pair();s=render(blocked['pageUrl'],fixture(obs['cards'][:1],'1 - 1 of 1 results',False,title='Client Challenge'))
                    assert s['status']=='challenge' and not s['cards']
                    visit(blocked,s);expect(popup.locator('#status')).to_have_attribute('data-kind','error',timeout=20000)
                    assert status(blocked)['status']=='pending'
                    report['checks']['challenge_refused_without_transfer']=True
                    # Visible empty page differs from missing cards/loading.
                    pending=pair();s=render(pending['pageUrl'],fixture([], '',False,extra='<div role="progressbar">Loading</div>'))
                    assert s['status']=='pending';visit(pending,s)
                    expect(popup.locator('#status')).to_have_attribute('data-kind','error',timeout=20000)
                    assert status(pending)['status']=='pending'
                    report['checks']['loading_not_mislabeled_empty']=True
                    empty=pair();s=render(empty['pageUrl'],fixture([], '0 results',False,heading='No results found'))
                    assert s['status']=='empty';visit(empty,s)
                    expect(popup.locator('#status')).to_have_attribute('data-kind','success',timeout=20000)
                    empty_result=status(empty);assert empty_result['status']=='ready' and empty_result['result']['results']==[]
                    report['checks']['confirmed_empty_imported']=True
                    assert get('/api/state')['jobs']==[]
                    report['checks']['no_download_without_verified_publisher']=True
                finally:context.close()
        finally:
            if session:
                try:post('/api/shutdown',{})
                except OSError:pass
            try:proc.wait(timeout=15)
            except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=10)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--exe',type=Path);ap.add_argument('--chromium',type=Path);ap.add_argument('--report',type=Path,required=True);args=ap.parse_args()
    report={'ok':False,'mode':'fixture-replay; installed Chromium extension with real extension-origin HTTP; simulated toolbar activation/tab APIs; not live Everand','checks':{}}
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-browser-handoff-') as scratch:run(args,Path(scratch),report)
        report['ok']=len(report['checks'])==11 and all(report['checks'].values())
    except Exception as exc:
        # Do not persist exception payloads that could contain one-use tokens.
        report['errorType']=type(exc).__name__
        print(type(exc).__name__,str(exc).split('\n')[0][:200],file=sys.stderr)
    args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8');print(json.dumps(report,indent=2));return 0 if report['ok'] else 1


if __name__=='__main__':raise SystemExit(main())
