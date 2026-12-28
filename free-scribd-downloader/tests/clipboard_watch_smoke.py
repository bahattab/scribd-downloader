"""Installed Windows UI + real OS clipboard, without mocked endpoints.
Writes only synthetic fixtures; never fetches any copied URL.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback
from playwright.sync_api import expect, sync_playwright
from queue_edit_smoke import Engine, backup_native_clipboard, restore_native_clipboard, set_native_clipboard

BASELINE='https://example.org/old-before-window.pdf'
DOC='https://www.scribd.com/document/111111111/Clipboard-QA'
SLIDE='https://www.slideshare.net/slideshow/clipboard-qa/222222222'
DIRECT='https://example.org/clipboard-qa.docx'
POD='https://www.everand.com/listen/podcast/333333333'
MANUAL='https://example.org/manual-draft.pdf'
DEFERRED='https://example.org/deferred.pdf'
DISABLED='https://example.org/disabled.pdf'
AFTER='https://example.org/after-enable.pdf'

def run(args, scratch, screens, report):
    set_native_clipboard(BASELINE)
    calls=[]
    errors=report['browser_errors']
    def record(value):
        report['steps'].append(value)
        print('PASS:',value,flush=True)

    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        engine=None
        context=None
        def open_engine(number):
            nonlocal engine,context
            engine=Engine(args,scratch,screens,number)
            context=browser.new_context(viewport={'width':1440,'height':1000})
            page=context.new_page()
            page.set_default_timeout(20000)
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.on('dialog',lambda dialog:dialog.accept())
            page.on('request',lambda req:calls.append(req.url.split('/api/')[-1].split('?')[0]) if req.method=='POST' and '/api/' in req.url else None)
            return page
        def close_engine(page):
            page.locator('#menuExit').click()
            assert engine.proc.wait(timeout=30)==0
            context.close()
            engine.close()
        def baseline(page,trigger):
            with page.expect_response(lambda r:r.url==engine.url+'/api/clipboard-watch' and r.request.post_data_json.get('cursor') is None,timeout=20000) as captured:
                trigger()
            result=captured.value.json()
            assert result['supported'] and type(result['cursor']) is int and result['entries']==[],result
        def close(page,name):
            page.locator(f'[data-close={name}]').last.click()
            expect(page.locator('#'+name)).not_to_be_visible()
        def idle(page):
            page.wait_for_timeout(1300)
            assert page.locator('dialog[open]').count()==0
        try:
            page=open_engine(1)
            baseline(page,lambda:page.goto(engine.url,wait_until='domcontentloaded'))
            idle(page)
            assert engine.state()['settings']['clipboardMonitor'] is True
            record('Default-on native monitor establishes a baseline; a previously copied URL does not open a dialog')

            set_native_clipboard(f'Clipboard QA\n{DOC}\n{SLIDE}\n{DOC}\n{DIRECT}\nhttps://example.org/account')
            expect(page.locator('#addDialog')).to_be_visible()
            expect(page.locator('#links')).to_have_value('\n'.join((DOC,SLIDE,DIRECT)))
            expect(page.locator('#authorized')).to_have_count(0)
            assert 'clipboard-links' not in calls and 'add' not in calls
            assert not engine.state()['jobs']
            page.screenshot(path=str(screens/'01-auto-document-dialog.png'))
            record('Actual OS multi-link copy opens Add without clicking Add or Paste, classifies three document links, deduplicates and excludes an unrelated address')
            close(page,'addDialog')
            set_native_clipboard(f'Clipboard QA\n{DOC}\n{SLIDE}\n{DOC}\n{DIRECT}\nhttps://example.org/account')
            idle(page)
            record('Closing an automatic dialog and recopying identical clipboard content does not reopen it')
            set_native_clipboard('QA unrelated text https://example.org/settings')
            idle(page)
            record('Unrelated clipboard contents do not open a dialog')

            set_native_clipboard(POD)
            expect(page.locator('#podcastDialog')).to_be_visible()
            expect(page.locator('#podcastUrl')).to_have_value(POD)
            assert 'podcast-preview' not in calls and 'podcast-add' not in calls
            page.screenshot(path=str(screens/'02-auto-podcast-dialog.png'))
            close(page,'podcastDialog')
            record('Actual copied Everand episode opens podcast review with the URL prefilled; no automatic preview or download')

            # A manually edited dialog cannot be overwritten by a new copy.
            page.locator('#add').click()
            expect(page.locator('#addDialog')).to_be_visible()
            page.locator('#links').fill(MANUAL)
            set_native_clipboard(DEFERRED)
            page.wait_for_timeout(1300)
            expect(page.locator('#links')).to_have_value(MANUAL)
            page.locator('[data-close=addDialog]').last.click()
            expect(page.locator('#addDialog')).to_be_visible()
            expect(page.locator('#links')).to_have_value(MANUAL+'\n'+DEFERRED)
            page.screenshot(path=str(screens/'03-deferred-draft-preserved.png'))
            close(page,'addDialog')
            record('New clipboard copy waits for existing dialog to close; manual draft is preserved and merged for review')

            page.locator('#settings').click()
            expect(page.locator('#clipboardMonitor')).to_be_checked()
            page.locator('#clipboardMonitor').uncheck()
            page.locator('#settingsForm button[type="submit"]').click()
            expect(page.locator('#settingsDialog')).not_to_be_visible()
            assert engine.state()['settings']['clipboardMonitor'] is False
            set_native_clipboard(DISABLED)
            idle(page)
            assert not engine.state()['jobs']
            close_engine(page)
            record('Disable in Settings stops auto-open; engine shuts down with preference saved')

            page=open_engine(2)
            page.goto(engine.url,wait_until='domcontentloaded')
            idle(page)
            assert engine.state()['settings']['clipboardMonitor'] is False
            page.locator('#settings').click()
            expect(page.locator('#clipboardMonitor')).not_to_be_checked()
            page.locator('#clipboardMonitor').check()
            baseline(page,lambda:page.locator('#settingsForm button[type="submit"]').click())
            idle(page)
            assert engine.state()['settings']['clipboardMonitor'] is True
            set_native_clipboard(AFTER)
            expect(page.locator('#addDialog')).to_be_visible()
            expect(page.locator('#links')).to_have_value(AFTER)
            close(page,'addDialog')
            assert not engine.state()['jobs']
            assert 'add' not in calls and 'podcast-add' not in calls and 'podcast-preview' not in calls
            assert not errors,errors
            close_engine(page)
            engine=None
            record('Disabled preference survives actual process restart; re-enable baselines old clipboard and detects the next real copy')
            report['nativeClipboard']=True
            report['noAutomaticAcquisition']=True
            report['cleanRestarts']=2
        except BaseException:
            if context and context.pages:
                try:context.pages[0].screenshot(path=str(screens/'failure.png'),timeout=4000)
                except Exception:pass
            raise
        finally:
            if engine is not None:engine.close()
            browser.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe',type=Path,required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    report_path=args.report.resolve()
    screens=report_path.parent/(report_path.stem+'-screenshots')
    screens.mkdir(parents=True,exist_ok=True)
    report={'ok':False,'platform':sys.platform,'steps':[],'browser_errors':[],'nativeClipboard':False}
    preserved=False
    try:
        if os.name!='nt':raise RuntimeError('Requires an actual Windows clipboard session.')
        original=backup_native_clipboard();preserved=True
        with tempfile.TemporaryDirectory(prefix='fsd-clipboard-watch-') as temp:
            run(args,Path(temp).resolve(),screens,report)
        report['ok']=True
    except BaseException:
        report['failure']=traceback.format_exc()
        print(report['failure'],file=sys.stderr)
    finally:
        if preserved:
            try:restore_native_clipboard(original);report['originalClipboardRestored']=True
            except Exception as e:report['ok']=False;report['clipboardRestoreError']=type(e).__name__
        report_path.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    return 0 if report['ok'] else 1

if __name__=='__main__':raise SystemExit(main())
