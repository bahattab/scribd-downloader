"""Build-only inventory for the relocated and checksum-pinned Office runtime."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

PIN = json.loads(Path(__file__).with_name('office-pin.json').read_text(encoding='utf-8'))
MANIFEST = 'OFFICE-FILES.json'


def digest(path: Path) -> str:
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inventory(root: Path):
    """Never inventory reparse/symbolic links or paths outside the payload."""
    result = {}
    root = root.resolve(strict=True)
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
            raise ValueError('Office runtime may not contain symbolic links or junctions.')
        if path.is_file() and path.relative_to(root).as_posix() != MANIFEST:
            rel = path.relative_to(root).as_posix()
            result[rel] = {'sha256': digest(path), 'size': path.stat().st_size}
    return result


def check_requirements(root: Path, files):
    required = ('program/soffice.com', 'program/soffice.exe', 'program/soffice.bin',
                'program/bootstrap.ini', 'program/fundamental.ini',
                'OFFICE-PROVENANCE.txt', 'OFFICE-PIN.json')
    if any(name not in files for name in required) or not any(name.startswith('share/') for name in files):
        raise ValueError('Prepared LibreOffice is incomplete.')
    if json.loads((root/'OFFICE-PIN.json').read_text(encoding='utf-8-sig')) != PIN:
        raise ValueError('Prepared LibreOffice pin differs from source control.')
    if not any(Path(name).name.lower() in ('license.txt','license.html') and f['size'] > 100000
               for name,f in files.items()):
        raise ValueError('Original LibreOffice license notice is missing.')
    for name, wanted in PIN['crtSha256'].items():
        if files.get('program/'+name, {}).get('sha256') != wanted:
            raise ValueError(f'Prepared LibreOffice CRT SHA-256 mismatch: {name}')


def write_manifest(root: Path):
    files = inventory(root)
    check_requirements(root, files)
    (root/MANIFEST).write_text(json.dumps({'pin':PIN, 'files':files}, indent=2)+'\n',encoding='utf-8')


def verify_manifest(root: Path):
    reference = json.loads((root/MANIFEST).read_text(encoding='utf-8'))
    files = inventory(root)
    if reference.get('pin') != PIN or reference.get('files') != files:
        raise ValueError('Prepared LibreOffice file inventory was changed; rerun preparation.')
    check_requirements(root, files)
    return {'version':PIN['version'], 'files':len(files), 'installerSha256':PIN['sha256']}


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--write', type=Path, required=True)
    args=parser.parse_args()
    write_manifest(args.write)
    print(f'Prepared LibreOffice manifest: {args.write/MANIFEST}')
