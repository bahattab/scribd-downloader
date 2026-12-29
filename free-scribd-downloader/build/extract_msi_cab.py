"""Build-only extraction of the exact cabinet stream in a hash-pinned MSI.

MSI uses OLE compound storage. Some versions of 7-Zip transparently open
the embedded cabinet instead of the outer compound document, so an outer
archive filename filter is unreliable. Read the compound stream directly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import tempfile

import olefile

ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz._'


def msi_stream_name(name: str) -> str:
    """Decode MSI packed stream names (two six-bit symbols per character)."""
    result = []
    for char in name:
        code = ord(char)
        if 0x3800 <= code < 0x4800:
            value = code - 0x3800
            result.extend((ALPHABET[value & 63], ALPHABET[value >> 6]))
        elif 0x4800 <= code < 0x4840:
            result.append(ALPHABET[code - 0x4800])
        else:
            result.append(char)
    return ''.join(result)


def extract(msi: Path, output: Path, pin_path: Path) -> dict:
    pin = json.loads(pin_path.read_text(encoding='utf-8'))
    # Do not extract an arbitrary container. Independently authenticate the
    # same bytes previously checked by prepare_office.ps1.
    expected_size = pin['size']
    if msi.stat().st_size != expected_size:
        raise ValueError('Pinned MSI size mismatch.')
    with msi.open('rb') as source:
        actual = hashlib.file_digest(source, 'sha256').hexdigest()
    if actual != pin['sha256']:
        raise ValueError('Pinned MSI SHA-256 mismatch.')
    if output.name != pin['cabinet'] or output.exists():
        raise ValueError('Expected a fresh output path for the pinned cabinet.')

    with olefile.OleFileIO(str(msi)) as compound:
        entries = [name for name in compound.listdir(streams=True, storages=False)
                   if len(name) == 1 and msi_stream_name(name[0]) == pin['cabinet']]
        if len(entries) != 1 or [ord(c) for c in entries[0][0]] != pin['cabinetStream']:
            raise ValueError('Pinned root-level cabinet stream missing or ambiguous.')
        stream_name = entries[0]
        length = compound.get_size(stream_name)
        if not 36 <= length <= expected_size or length != pin['cabinetSize']:
            raise ValueError('Invalid cabinet stream length.')
        digest = hashlib.sha256()
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=output.parent,prefix='.msi-cab-',
                                             delete=False) as target:
                temporary = Path(target.name)
                with compound.openstream(stream_name) as cabinet:
                    header = cabinet.read(4)
                    if header != b'MSCF':
                        raise ValueError('Pinned stream is not a Microsoft cabinet.')
                    target.write(header);digest.update(header)
                    total = len(header)
                    while block := cabinet.read(1024 * 1024):
                        total += len(block)
                        if total > length:
                            raise ValueError('Cabinet stream exceeds the declared size.')
                        target.write(block);digest.update(block)
                    if total != length:
                        raise ValueError('Incomplete cabinet stream.')
                if digest.hexdigest() != pin['cabinetSha256']:
                    raise ValueError('Pinned cabinet SHA-256 mismatch.')
            temporary.replace(output)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return {'cabinet':output.name,'size':length,'sha256':digest.hexdigest()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--msi', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--pin', type=Path, default=Path(__file__).with_name('office-pin.json'))
    args = parser.parse_args()
    print(json.dumps(extract(args.msi, args.out, args.pin)), flush=True)
