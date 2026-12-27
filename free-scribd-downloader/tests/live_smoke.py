"""Live acceptance tests of the ordinary HTTPS download scheduler.

No account, credentials, browser cookies, guessed endpoints, or access-control
bypass. Independent queue(s) ensure that single and bulk each really fetch
their own files rather than reusing a previous job. Scribd availability is
reported separately and never inferred from the two public-file controls.
"""
import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from manager import TransferManager, TERMINAL, fixture_pdf
from pypdf import PdfReader
from docx import Document

FORMATS = ['pdf', 'docx', 'txt']
W3C_DUMMY = 'https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf'
SCRIBD_PUBLIC_DOMAIN = [
    # Public-domain U.S. government texts; public-domain status alone does
    # not mean Scribd makes the uploaded file downloadable without a login.
    ('U.S. Constitution', 'https://www.scribd.com/document/202897220/The-Constitution-of-the-United-States-With-Amendments'),
    ('U.S. Supreme Court, Luther v. Borden (1849)', 'https://www.scribd.com/document/310912574/Luther-v-Borden-48-U-S-1-1849'),
]


def inspect_outputs(job, marker=None, exact_pdf=None):
    """Inspect actual output bytes and open each claimed file using its reader."""
    verified = {}
    details = {}
    for output in job['outputs']:
        fmt = output['format']
        try:
            path = Path(output['path'])
            data = path.read_bytes()
            if fmt == 'pdf':
                reader = PdfReader(path)
                text = '\n'.join(page.extract_text() or '' for page in reader.pages)
                valid = bool(reader.pages) and (exact_pdf is None or data == exact_pdf)
            elif fmt == 'docx':
                doc = Document(path)
                text = ' '.join(p.text for p in doc.paragraphs)
                valid = bool(text.strip())
            elif fmt == 'txt':
                text = data.decode('utf-8-sig')
                valid = bool(text.strip())
            else:
                continue
            verified[fmt] = bool(valid and (marker is None or marker in text))
            details[fmt] = {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(), 'verified': verified[fmt]}
        except Exception as error:
            verified[fmt] = False
            details[fmt] = {'verified': False, 'error': type(error).__name__}
    return verified, details


def run_batch(root, name, specs, retries):
    """Submit exactly one add() call, then wait for real network activity."""
    out = root / name / 'outputs'
    out.mkdir(parents=True)
    manager = TransferManager(root / name / 'state', default_folder=out)
    report = {'requested': len(specs), 'submitted': 0, 'ok': False, 'jobs': []}
    try:
        manager.update_settings({'retries': retries, 'workers': min(2, len(specs))})
        added = manager.add([spec['url'] for spec in specs], FORMATS, name, str(out), True)
        ids = added['ids']
        report['submitted'] = len(ids)
        report['duplicates'] = added['duplicates']
        if len(ids) != len(specs) or added['duplicates']:
            report['error'] = 'The fresh queue did not accept every requested job.'
            return report
        deadline = time.monotonic() + 120
        while True:
            jobs = {j['id']: j for j in manager.snapshot()['jobs']}
            if all(jobs[i]['status'] in TERMINAL for i in ids) or time.monotonic() >= deadline:
                break
            time.sleep(.5)
        for ident, spec in zip(ids, specs):
            j = jobs[ident]
            verified, files = inspect_outputs(j, spec.get('marker'), spec.get('exact_pdf'))
            success = (j['status'] == 'Completed' and set(verified) == set(FORMATS)
                       and all(verified.values()))
            report['jobs'].append({
                'source': spec['source'], 'url': spec['url'], 'status': j['status'],
                'message': j['message'], 'attempts': j['attempt'],
                'formats': sorted(verified), 'verified': success,
                'download_succeeded': bool(verified.get('pdf')),
                'output_files': files, 'format_errors': j['formatErrors'],
            })
        report['ok'] = (len(report['jobs']) == len(specs)
                        and all(j['verified'] for j in report['jobs']))
        return report
    finally:
        manager.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--commit', required=True)
    ap.add_argument('--report', type=Path, required=True)
    args = ap.parse_args()
    if len(args.commit) != 40 or any(c not in '0123456789abcdef' for c in args.commit):
        ap.error('Expected a Git commit SHA')

    direct = (f'https://raw.githubusercontent.com/bahattab/scribd-downloader/{args.commit}'
              '/free-scribd-downloader/tests/fixtures/public-sample.pdf')
    fixture = {'source': 'repository fixture', 'url': direct,
               'marker': 'Original sample content', 'exact_pdf': fixture_pdf()}
    w3c = {'source': 'W3C dummy PDF', 'url': W3C_DUMMY, 'marker': 'Dummy PDF file'}
    scribd_specs = [{'source': source, 'url': url} for source, url in SCRIBD_PUBLIC_DOMAIN]
    result = {'ok': False, 'public_direct': {}, 'direct_attempts': [],
              'single': {}, 'bulk': {},
              'scribd_public_domain': {'status': 'Not tested', 'download_succeeded': False}}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Separate queues: neither bulk job can be satisfied by the
            # single test's result or duplicate suppression.
            result['single'] = run_batch(root, 'single', [fixture], retries=2)
            result['bulk'] = run_batch(root, 'bulk', [fixture, w3c], retries=2)
            result['direct_attempts'] = result['single']['jobs'] + result['bulk']['jobs']
            result['ok'] = result['single']['ok'] and result['bulk']['ok']
            result['public_direct'] = {'status': 'Completed' if result['ok'] else 'Not verified',
                                       'single_ok': result['single']['ok'], 'bulk_ok': result['bulk']['ok']}
            # Use normal public document URLs and stop on the same access
            # restrictions as the ordinary application. No Scribd retries.
            single_scribd = run_batch(root, 'scribd-single', scribd_specs[:1], retries=0)
            bulk_scribd = run_batch(root, 'scribd-bulk', scribd_specs, retries=0)
            tested = single_scribd['jobs'] + bulk_scribd['jobs']
            passed = single_scribd['ok'] and bulk_scribd['ok']
            statuses = {job['status'] for job in tested}
            summary = 'Completed' if passed else 'Unavailable' if statuses == {'Unavailable'} else 'Not fully verified'
            result['scribd_public_domain'] = {
                'status': summary, 'message': ('Single and bulk confirmed' if passed else
                            'One or more Scribd tests did not return every requested, verified format.'),
                'download_succeeded': bool(tested) and all(job['download_succeeded'] for job in tested),
                'single': single_scribd, 'bulk': bulk_scribd,
            }
    except Exception as error:
        result['ok'] = False
        result['error'] = type(error).__name__ + ': ' + str(error)[:300]
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False), flush=True)
    # Passing direct-file controls is not a claim that Scribd succeeded.
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
