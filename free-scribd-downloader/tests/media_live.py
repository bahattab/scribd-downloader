"""Live media acceptance checks. No credentials, restriction bypass or scraping.

Only public publisher-declared spoken-word podcast RSS enclosures are retrieved.
The image inputs are generated locally. SlideShare/Scribd references must use the
regular document URLs and never retrieve reader or preview assets. An inaccessible
historical episode is reported separately, not replaced with a different one.
"""
import argparse
import hashlib
import io
import json
import re
import sys
import tempfile
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from documents import Unavailable, normalize_input_url
from image_import import images_to_pdf
from manager import TERMINAL, TransferManager
from podcasts import TED_FEED, TED_SUNDAY, norm
from mutagen.mp3 import MP3
from PIL import Image
from pypdf import PdfReader

TED_SHOW_URL = 'https://www.everand.com/podcast-show/414106971/TED-Talks-Daily'
HISTORICAL_URL = ('https://www.everand.com/podcast/731670963/'
                  'Sunday-Pick-How-to-care-for-the-people-who-take-care-of-us-w-Ai-jen-Poo')
SLIDESHARE_URL = 'https://www.slideshare.net/slideshow/everything-you-need-to-know-about-chatgpt-8ba3/266783915'
SCRIBD_EMBED = 'https://www.scribd.com/embeds/202897220/content'
SCRIBD_PAGE = 'https://www.scribd.com/document/202897220'
MAX_SELECTED_BYTES = 20 * 1024 * 1024
MAX_HISTORICAL_BYTES = 30 * 1024 * 1024
MUSIC_TERMS = re.compile(r'\b(?:music|song|singer|singing|band|orchestra|concert|playlist|album|musical|musician|opera|soundtrack|composition|composing|pianist|jazz|symphony|rapper|rap|hip-hop|choir|saxophone|guitar|DJ|violin|piano|drummer|dance|beats)\b', re.I)
# Prefer educational or interview titles over performances and other audio.
SPOKEN_TERMS = re.compile(r'\b(?:how|why|what|which|can|should|could|science|health|research|earth|climate|work|life|world|relationships|brain|AI|technology|future|learn|money|design|people|comedy|wildlife)\b', re.I)


def error_message(exc):
    return type(exc).__name__ + ': ' + str(exc)[:400]


def wait_jobs(manager, ids, timeout=150):
    deadline = time.monotonic() + timeout
    while True:
        jobs = {job['id']: job for job in manager.snapshot()['jobs']}
        selected = [jobs[i] for i in ids]
        if all(job['status'] in TERMINAL for job in selected):
            return selected
        if time.monotonic() >= deadline:
            manager.action('cancel', ids)
            raise TimeoutError('Live media queue did not finish within the time limit.')
        time.sleep(.5)


def check_submission(added, count):
    if len(added['ids']) != count or added.get('duplicates'):
        raise AssertionError('The queue did not accept every distinct selected item.')
    return added['ids']


def inspect_mp3(job, folder, expected, limit=MAX_SELECTED_BYTES):
    result = {'status': job['status'], 'message': job['message'],
              'sourceType': job.get('sourceType'), 'title': expected['title'],
              'rss_date': expected['date'], 'rss_length': expected['length'],
              'verified': False}
    if job['status'] != 'Completed':
        return result
    try:
        assert job['sourceType'] == 'podcast' and job['formats'] == ['mp3']
        assert len(job['outputs']) == 1 and job['outputs'][0]['format'] == 'mp3'
        output = job['outputs'][0]
        path = Path(output['path']).resolve()
        assert path.parent == folder.resolve() and path.suffix.lower() == '.mp3'
        payload = path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        info = MP3(io.BytesIO(payload)).info
        spec = job['podcast']
        assert spec['title'] == expected['title'] and spec['date'] == expected['date']
        assert norm(spec['show']) == norm('TED Talks Daily')
        assert urlsplit(spec['feed']).scheme == 'https'
        assert urlsplit(spec['mediaUrl']).scheme == 'https'
        assert info.length > 0 and info.sample_rate > 0
        assert abs(info.length - spec['duration']) <= max(2.0, info.length * .02)
        result['app_duration_seconds']=spec['duration']
        assert len(payload) == output['bytes'] == spec['bytes']
        assert digest == spec['sha256']
        assert 0 < len(payload) <= limit
        result.update(verified=True, bytes=len(payload), sha256=digest,
                      duration_seconds=round(info.length, 2),
                      sample_rate=info.sample_rate, publisher=spec['publisher'],
                      feed=spec['feed'], media_host=urlsplit(spec['mediaUrl']).hostname,
                      mappingNote=spec.get('mappingNote', ''))
    except Exception as exc:
        result['error'] = error_message(exc)
    return result


def checked_preview(manager, source_url):
    result = manager.preview_podcasts(source_url)
    assert norm(result['title']) == norm('TED Talks Daily'), 'Unexpected publisher show title'
    assert norm(result['publisher']) in {'ted', 'ted talks', 'ted talks daily'}
    assert result['feed'].startswith('https://') and result['total'] == len(result['episodes'])
    assert result['total'] > 0
    return result


def select_spoken_episodes(preview):
    # Limit unambiguously spoken titles to small publicly declared enclosures.
    # A length=0 item is not chosen because its transfer size is unknown.
    candidates = [episode for episode in preview['episodes']
                  if 0 < episode['length'] <= MAX_SELECTED_BYTES
                  and SPOKEN_TERMS.search(episode['title'])
                  and not MUSIC_TERMS.search(episode['title'])]
    candidates.sort(key=lambda episode: episode['length'])
    selected = []
    seen_titles = set()
    for candidate in candidates:
        key = norm(candidate['title'])
        if key not in seen_titles:
            selected.append(candidate)
            seen_titles.add(key)
        if len(selected) == 3:
            break
    if len(selected) < 3:
        raise AssertionError('Fewer than three small, plausibly spoken-word episodes with known lengths.')
    return selected


def run_podcasts(manager, folder, report, historical):
    # The Everand show link must map to a live publisher feed. All selections
    # are based on the RSS preview returned by the actual manager, not fixtures.
    preview = checked_preview(manager, TED_SHOW_URL)
    report['preview'] = {key: preview[key] for key in ('title', 'publisher', 'feed', 'total', 'mappingNote')}
    report['preview']['source'] = TED_SHOW_URL
    selected = select_spoken_episodes(preview)
    ticket = preview['ticket']
    if historical.get('verified'):
        report['single'] = {'requested': 1, 'jobs': [historical], 'ok': True,
                            'selection': 'Exact historical Sunday Pick via mapped public RSS'}
        groups = [('bulk', selected[:2])]
    else:
        groups = [('single', selected[:1]), ('bulk', selected[1:])]
    for group, episodes in groups:
        group_report = {'requested': len(episodes), 'jobs': [], 'ok': False}
        report[group] = group_report
        try:
            ids = check_submission(manager.add_podcasts(ticket, [ep['index'] for ep in episodes],
                                                        str(folder), True), len(episodes))
            jobs = wait_jobs(manager, ids)
            group_report['jobs'] = [inspect_mp3(job, folder, ep) for job, ep in zip(jobs, episodes)]
            group_report['ok'] = all(job['verified'] for job in group_report['jobs'])
        except Exception as exc:
            group_report['error'] = error_message(exc)
    # Distinct enclosures must actually result in distinct downloaded content.
    jobs = report['single']['jobs'] + report['bulk']['jobs']
    report['distinct_files'] = len(jobs) == 3 and len({j.get('sha256') for j in jobs if j.get('verified')}) == 3
    report['ok'] = report['single']['ok'] and report['bulk']['ok'] and report['distinct_files']


def run_historical(manager, folder):
    report = {'source': HISTORICAL_URL, 'required_title': TED_SUNDAY,
              'required_date': '2024-05-12', 'verified': False}
    # The exact Everand numeric episode ID is not independently corroborated.
    # The manager is allowed to match only the exact episode title and date.
    try:
        preview = checked_preview(manager, HISTORICAL_URL)
        report['mappingNote'] = preview.get('mappingNote', '')
        episodes = preview['episodes']
        assert len(episodes) == 1
        ep = episodes[0]
        assert norm(ep['title']) == norm(TED_SUNDAY)
        assert parsedate_to_datetime(ep['date']).date().isoformat() == '2024-05-12'
        report['status'] = 'Exact title/date found in official show RSS'
        if not 0 < ep['length'] <= MAX_HISTORICAL_BYTES:
            report['download_note'] = 'Not downloaded: unknown or larger-than-test-limit declared size.'
            return report
        ids = check_submission(manager.add_podcasts(preview['ticket'], [ep['index']], str(folder), True), 1)
        job = wait_jobs(manager, ids)[0]
        report.update(inspect_mp3(job, folder, ep, limit=MAX_HISTORICAL_BYTES))
    except Unavailable as exc:
        report.update(status='Unavailable', message=str(exc), no_substitution=True)
    except Exception as exc:
        report.update(status='Not verified', error=error_message(exc))
    return report


def run_images(manager, folder):
    report = {'ok': False, 'outputs': []}
    entries = []
    specifications = [('first.png', 'PNG', (180, 120), (240, 25, 25)),
                      ('second.JPEG', 'JPEG', (120, 180), (25, 25, 240))]
    for filename, fmt, dims, color in specifications:
        with Image.new('RGB', dims, color) as im:
            stream = io.BytesIO()
            im.save(stream, fmt)
            entries.append((filename, stream.getvalue()))
    pdf = images_to_pdf(entries)
    ids = check_submission(manager.add([], ['pdf'], 'Images', str(folder), True,
                                       local=('generated-local-images.pdf', pdf)), 1)
    job = wait_jobs(manager, ids, timeout=45)[0]
    report.update(status=job['status'], message=job['message'])
    assert job['sourceType'] == 'local'
    assert job['status'] == 'Completed' and len(job['outputs']) == 1
    output = job['outputs'][0]
    path = Path(output['path']).resolve()
    assert path.parent == folder.resolve()
    assert output['format'] == 'pdf' and path.suffix.lower() == '.pdf'
    saved = path.read_bytes()
    assert saved == pdf and len(saved) == output['bytes']
    reader = PdfReader(io.BytesIO(saved))
    assert len(reader.pages) == len(specifications)
    pages = []
    for page, (filename, _, dims, rgb) in zip(reader.pages, specifications):
        assert len(page.images) == 1
        image = page.images[0].image
        assert image.size == dims
        pixel = image.convert('RGB').getpixel((dims[0] // 2, dims[1] // 2))
        assert all(abs(a - b) < 15 for a, b in zip(pixel, rgb))
        assert not (page.extract_text() or '').strip()
        pages.append({'input': filename, 'width': dims[0], 'height': dims[1],
                      'color_verified': True})
    report.update(ok=True, page_count=len(reader.pages), pages=pages,
                  outputs=[{'format': 'pdf', 'bytes': len(saved),
                            'sha256': hashlib.sha256(saved).hexdigest()}])
    return report


def run_document_references(manager, folder):
    expected = [SLIDESHARE_URL, SCRIBD_PAGE]
    assert normalize_input_url(SLIDESHARE_URL) == expected[0]
    assert normalize_input_url(SCRIBD_EMBED) == expected[1]
    inputs = [SLIDESHARE_URL, SCRIBD_EMBED]
    ids = check_submission(manager.add(inputs, ['pdf'], 'Public reference check', str(folder), True), 2)
    report = {'ok': False, 'jobs': []}
    jobs = wait_jobs(manager, ids)
    for job, provided, canonical in zip(jobs, inputs, expected):
        result = {'input': provided, 'canonical': job['source'], 'status': job['status'],
                  'message': job['message'], 'recognized': job['source'] == canonical,
                  'outputs': len(job['outputs'])}
        # Unavailable/restricted/network-denied is not a successful document
        # download. In those cases, fail closed with no fabricated files.
        result['safe_error'] = job['status'] in {'Unavailable', 'Failed'} and not job['outputs']
        if job['status'] == 'Completed' and len(job['outputs']) == 1:
            try:
                path = Path(job['outputs'][0]['path']).resolve()
                assert path.parent == folder.resolve() and path.suffix.lower() == '.pdf'
                result['opened_pdf'] = bool(PdfReader(path).pages)
            except Exception as exc:
                result['error'] = error_message(exc)
        report['jobs'].append(result)
    report['ok'] = all(job['recognized'] and (job['safe_error'] or job.get('opened_pdf')) for job in report['jobs'])
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    result = {'ok': False, 'podcasts': {'ok': False}, 'historical': {},
              'images': {'ok': False}, 'document_references': {'ok': False},
              'public_feed_reference': TED_FEED}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'outputs'
            folder.mkdir()
            manager = TransferManager(root / 'state', default_folder=folder)
            try:
                manager.update_settings({'workers': 2, 'retries': 0})
                for key, run in (('images', run_images),
                                 ('document_references', run_document_references),
                                 ('historical', run_historical)):
                    try:
                        result[key] = run(manager, folder)
                    except Exception as exc:
                        result[key]['error'] = error_message(exc)
                # Historical is deliberately independent from live recent TED
                # single/bulk success: an absent episode is never substituted.
                try:
                    run_podcasts(manager, folder, result['podcasts'], result['historical'])
                except Exception as exc:
                    result['podcasts']['error'] = error_message(exc)
                result['ok'] = bool(result['images']['ok'] and
                                    result['document_references']['ok'] and
                                    result['podcasts']['ok'])
            finally:
                manager.close()
    except Exception as exc:
        result['error'] = error_message(exc)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
