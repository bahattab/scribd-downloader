"""HTTPS acceptance: discover original public numbered pages and locally OCR.

The project-owned publisher index is the positive network fixture. Ordinary
Scribd/SlideShare public references are probed separately, with no image
acquisition or attempt to bypass absent download controls or challenges.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import tempfile
import time
import traceback
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from docx import Document
from pypdf import PdfReader
from documents import Unavailable, TemporaryFailure
from image_discovery import discover_image_pages
from manager import TransferManager
from media_live import wait_jobs
from ocr_pipeline import ocr_available

FIRST = 'PUBLIC PAGE ONE 8427'
SECOND = 'PUBLIC PAGE TWO 9513'
ARABIC = 'جامعة الملك عبد العزيز'
PLATFORM_REFERENCES = (
    ('Scribd', 'https://www.scribd.com/document/202897220'),
    ('SlideShare', 'https://www.slideshare.net/slideshow/everything-you-need-to-know-about-chatgpt-8ba3/266783915'),
)


def urls_for(commit):
    if not re.fullmatch(r'[a-f0-9]{40}', commit):
        raise ValueError('A full Git commit SHA is required for immutable fixtures.')
    base = f'https://raw.githubusercontent.com/bahattab/scribd-downloader/{commit}/free-scribd-downloader/tests/fixtures/'
    return {name: base + name for name in ('ocr-index.html', 'ocr-page-001.png',
                                         'ocr-page-002.png', 'ocr-missing.html', 'ocr-incomplete.html')}


def normalized(text):
    # Strip combining marks, formatting controls and harmless RTL marks;
    # collapse all whitespace. Do not remove actual alphabetic characters.
    text = unicodedata.normalize('NFKC', text)
    text = ''.join(c for c in text if not unicodedata.category(c).startswith('M')
                   and unicodedata.category(c) != 'Cf' and c != '\u0640')
    return ' '.join(text.split())


def verify_text(text):
    text = normalized(text)
    assert FIRST in text, f'First English phrase missing: {text[:200]!r}'
    assert SECOND in text, f'Second English phrase missing: {text[:200]!r}'
    assert text.index(FIRST) < text.index(SECOND), 'OCR text page order was reversed.'
    # Arabic text is logically ordered in the OCR sidecar and Word output.
    assert ARABIC in text, f'Expected Arabic phrase missing: {text[:200]!r}'
    return {'englishPage1': True, 'englishPage2': True, 'arabicPhrase': True}


def verify_job(job, urls, folder):
    assert job['status'] == 'Completed', job.get('message')
    assert job['sourceType'] == 'image_auto'
    assert job['source'] == urls['ocr-index.html']
    assert job.get('imageSource') == urls['ocr-index.html']
    assert job.get('imageCountVerified') is True and job.get('expectedPages') == 2
    assert job['imageUrls'] == [urls['ocr-page-001.png'], urls['ocr-page-002.png']]
    assert job.get('ocrLanguage') == 'eng+ara'
    evidence = job.get('ocrEvidence', {})
    assert evidence.get('pages') == 2 and evidence.get('recognizedPages') == 2
    assert re.fullmatch('[a-f0-9]{64}', evidence.get('imageSha256', ''))
    outputs = {entry['format']: entry for entry in job['outputs']}
    assert set(outputs) == {'pdf', 'docx', 'txt'}
    payloads, files = {}, {}
    for ext, entry in outputs.items():
        path = Path(entry['path']).resolve()
        assert path.parent == folder.resolve() and path.suffix.lower() == '.' + ext
        payload = path.read_bytes()
        assert len(payload) == entry['bytes'] > 0
        payloads[ext] = payload
        files[ext] = {'bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}
    reader = PdfReader(io.BytesIO(payloads['pdf']))
    assert len(reader.pages) == 2
    first, second = (normalized(p.extract_text() or '') for p in reader.pages)
    assert FIRST in first and SECOND not in first
    assert SECOND in second and FIRST not in second
    # Searchable PDF must retain the actual raster page images.
    for p in reader.pages:
        refs = p['/Resources'].get('/XObject', {})
        refs = refs.get_object() if hasattr(refs, 'get_object') else refs
        assert any(ref.get_object().get('/Subtype') == '/Image' for ref in refs.values())
    txt = verify_text(payloads['txt'].decode('utf-8-sig'))
    docx = verify_text('\n'.join(p.text for p in Document(io.BytesIO(payloads['docx'])).paragraphs))
    return {'status': job['status'], 'source': job['source'], 'pageCount': 2,
            'orderedPageUrls': job['imageUrls'], 'countVerified': True,
            'ocrLanguage': job['ocrLanguage'], 'ocrEvidence': evidence,
            'searchablePdfEnglishBothPages': True, 'pdfRasterPreserved': True,
            'txt': txt, 'docx': docx, 'outputs': files}


def probe_platforms():
    probes = []
    for platform, source in PLATFORM_REFERENCES:
        start = time.monotonic()

        def check():
            if time.monotonic() - start > 35:
                raise TimeoutError('Bounded public discovery probe timed out.')

        result = {'platform': platform, 'source': source,
                  'mode': 'ordinary anonymous HTML, explicit download anchors only',
                  'imagesDownloaded': 0}
        try:
            found = discover_image_pages(source, check)
            result.update(status='declared_public_index_found',
                          pageCount=found['pageCount'], countVerified=found['countVerified'],
                          resolvedSource=found['source'])
        except Unavailable as exc:
            result.update(status='unavailable', reason=str(exc))
        except (TemporaryFailure, TimeoutError) as exc:
            result.update(status='network_unavailable', reason=str(exc))
        except Exception as exc:
            # Probe is diagnostic, not the controlled positive acceptance fixture.
            result.update(status='probe_error', reason=f'{type(exc).__name__}: {exc}'[:400])
        result['elapsedSeconds'] = round(time.monotonic() - start, 2)
        probes.append(result)
    return probes


def run(commit, report):
    urls = urls_for(commit)
    assert ocr_available('eng+ara'), 'English and Arabic local OCR language data are required.'
    with tempfile.TemporaryDirectory(prefix='fsd-auto-ocr-live-') as tmp:
        root = Path(tmp)
        folder = root / 'out'
        folder.mkdir()
        manager = TransferManager(root / 'state', default_folder=folder)
        try:
            result = manager.add([urls['ocr-index.html']], ['pdf', 'docx', 'txt'],
                                 'OCR QA', str(folder), True, image_ocr='eng+ara')
            assert len(result['ids']) == 1 and not result['duplicates']
            success = wait_jobs(manager, result['ids'], 180)[0]
            report['success'] = verify_job(success, urls, folder)
            before = {path.name for path in folder.iterdir()}
            for label, fixture in [('missingPage', 'ocr-missing.html'),
                                   ('incompleteIndex', 'ocr-incomplete.html')]:
                bad = manager.add([urls[fixture]], ['pdf', 'docx', 'txt'],
                                  'OCR QA', str(folder), True, image_ocr='eng+ara')
                assert len(bad['ids']) == 1
                failure = wait_jobs(manager, bad['ids'], 180)[0]
                assert failure['status'] == 'Unavailable', failure.get('message')
                assert not failure['outputs'] and {p.name for p in folder.iterdir()} == before
                report[label] = {'status': failure['status'], 'message': failure['message'],
                                 'partialOutput': False}
        finally:
            manager.close()
    report['platformProbes'] = probe_platforms()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    report = {'ok': False, 'fixture': 'Original project-owned public HTML index and raster pages',
              'platformProbesAreObservationsOnly': True}
    try:
        run(args.commit, report)
        report['ok'] = True
    except BaseException:
        report['failure'] = traceback.format_exc()
        print(report['failure'], file=sys.stderr)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
