"""Installed EXE UI: input one explicit public index, download and OCR all pages."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from auto_image_ocr_live import urls_for, verify_job
from queue_edit_smoke import Engine, wait_until


def runtime_check(executable):
    """A release must contain its own OCR runtime, not require system Tesseract."""
    runtime = executable.resolve().parent / 'ocr' / 'tesseract.exe'
    data = runtime.parent / 'tessdata'
    assert runtime.is_file(), f'Installed bundled OCR executable not found: {runtime}'
    for model in ('eng.traineddata', 'ara.traineddata'):
        assert (data / model).is_file(), f'Bundled model absent: {model}'
    process = subprocess.run([str(runtime), '--list-langs', '--tessdata-dir', str(data)],
                             cwd=runtime.parent, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                             errors='replace', timeout=20, check=True)
    languages = set(process.stdout.splitlines())
    assert {'eng', 'ara'} <= languages, process.stdout
    return {'bundledExecutable': 'ocr/tesseract.exe',
            'models': ['eng', 'ara'], 'languagesVerified': True}


def strip_system_ocr_path():
    """Only modify this test process during app launch; restore subsequently."""
    old = {name: os.environ.get(name) for name in ('PATH', 'TESSDATA_PREFIX')}
    clean = []
    for value in (old['PATH'] or '').split(os.pathsep):
        if not value:
            continue
        location = Path(os.path.expandvars(value.strip('"')))
        try:
            has_tesseract = (location / 'tesseract.exe').is_file() or (location / 'tesseract').is_file()
        except OSError:
            has_tesseract = False
        if not has_tesseract and 'tesseract' not in value.lower() and 'ocr-runtime' not in value.lower():
            clean.append(value)
    os.environ['PATH'] = os.pathsep.join(clean)
    os.environ.pop('TESSDATA_PREFIX', None)
    return old


def restore_env(old):
    for name, value in old.items():
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value


def run(args, root, report):
    screens = args.report.resolve().parent / (args.report.stem + '-screenshots')
    screens.mkdir(parents=True, exist_ok=True)
    folder = root / 'ocr-out'
    folder.mkdir()
    urls = urls_for(args.commit)
    errors = []
    env = strip_system_ocr_path()
    engine = None
    try:
        report['runtime'] = runtime_check(args.exe)
        engine = Engine(args, root, screens, 1)
        report['runtime']['systemOcrPathRemoved'] = True
    finally:
        restore_env(env)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.on('dialog', lambda dlg: dlg.accept())
            page.goto(engine.url, wait_until='domcontentloaded')
            expect(page.locator('#statusNav [data-key=all]')).to_be_visible()
            if page.locator('html').get_attribute('lang') != 'en':
                page.locator('#lang').click()
            page.locator('#settings').click()
            page.locator('#clipboardMonitor').uncheck()
            page.locator('#settingsForm button[type=submit]').click()
            expect(page.locator('#settingsDialog')).not_to_be_visible()
            page.locator('#add').click()
            expect(page.locator('#addDialog')).to_be_visible()
            page.locator('#links').fill(urls['ocr-index.html'])
            page.locator('#jobFolder').fill(str(folder))
            page.locator('#autoImageOcr').check()
            expect(page.locator('#autoOcrLanguage')).to_be_visible()
            page.locator('#autoOcrLanguage').select_option('eng+ara')
            for fmt in ('pdf', 'docx', 'txt'):
                page.locator(f'input[name=fmt][value={fmt}]').check()
            expect(page.locator('#authorized')).to_have_count(0)
            expect(page.locator('#links')).to_have_value(urls['ocr-index.html'])
            page.screenshot(path=str(screens / '01-auto-ocr-input.png'))
            with page.expect_response(lambda r: r.url == engine.url + '/api/add'
                                      and r.request.method == 'POST', timeout=20_000) as response:
                page.locator('#submitAdd').click()
            assert response.value.status == 200, response.value.text()
            body = response.value.request.post_data_json
            assert body.get('urls') == [urls['ocr-index.html']]
            assert body.get('imageOcr') == 'eng+ara'
            assert set(body.get('formats', [])) == {'pdf', 'docx', 'txt'}
            ids = response.value.json()['ids']
            assert len(ids) == 1
            expect(page.locator('#addDialog')).not_to_be_visible()

            def done():
                job = engine.job(ids[0])
                return job if job and job['status'] in ('Completed', 'Partial', 'Failed', 'Unavailable', 'Cancelled') else None

            job = wait_until(done, 'automatic page-image OCR terminal state', 180)
            report['success'] = verify_job(job, urls, folder)
            assert not errors, errors
            page.screenshot(path=str(screens / '02-auto-ocr-completed.png'))
            page.locator('#menuExit').click()
            assert engine.proc.wait(timeout=30) == 0
            browser.close()
    finally:
        report['browserErrors'] = errors
        if engine is not None:
            engine.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    report = {'ok': False, 'installedExecutable': True, 'singleIndexUrlOnly': True}
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-auto-ocr-ui-') as tmp:
            run(args, Path(tmp).resolve(), report)
        report['ok'] = True
    except BaseException:
        report['failure'] = traceback.format_exc()
        print(report['failure'], file=sys.stderr)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
