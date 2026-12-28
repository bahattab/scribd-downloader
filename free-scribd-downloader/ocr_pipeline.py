"""Bounded, offline OCR of explicitly authorized PNG/JPEG page bytes.

A supported Tesseract installation is invoked directly, without a shell. Frozen
Windows applications use their adjacent, build-verified OCR runtime rather than
executables in a user's PATH. No page data or recognition text leaves the machine.
"""
from __future__ import annotations

import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import warnings

from PIL import Image, ImageOps
from pypdf import PdfReader

from image_import import (DPI, FORMATS, MAX_IMAGE_INPUT_BYTES, MAX_IMAGE_PIXELS,
                          MAX_PDF_BYTES, _inspect)

OCR_LANGUAGES = frozenset({'eng', 'ara', 'eng+ara'})
OCR_TIMEOUT = 120
MAX_OCR_TEXT_BYTES = 2 * 1024 * 1024


def _runtime():
    if sys.platform == 'win32':
        directory = (Path(sys.executable).resolve().parent / 'ocr' if getattr(sys, 'frozen', False)
                     else Path(__file__).resolve().parent / 'build' / 'ocr-runtime')
        candidates = [(directory / 'tesseract.exe', directory / 'tessdata')]
        if not getattr(sys, 'frozen', False):
            for variable in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
                root = os.environ.get(variable)
                if root:
                    install = Path(root) / 'Tesseract-OCR'
                    candidates.append((install / 'tesseract.exe', install / 'tessdata'))
        for exe, data in candidates:
            if exe.is_file() and data.is_dir():
                return exe, data
        raise ValueError('Local Tesseract OCR runtime is not installed.')
    exe = shutil.which('tesseract')
    if exe:
        return Path(exe).resolve(), None
    raise ValueError('Local Tesseract OCR runtime is not installed.')


def _options(exe, data):
    env = os.environ.copy()
    # The packaged runtime must not use ambient language data. A normal
    # source installation on Unix may intentionally set TESSDATA_PREFIX.
    args = [str(exe)]
    if data is not None:
        env.pop('TESSDATA_PREFIX', None)
    if getattr(sys, 'frozen', False) and sys.platform != 'win32':
        original = env.get('LD_LIBRARY_PATH_ORIG')
        if original is None:
            env.pop('LD_LIBRARY_PATH', None)
        else:
            env['LD_LIBRARY_PATH'] = original
    # Prevent a second console window when the frozen GUI starts OCR.
    options = {'env': env, 'creationflags': subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0}
    return args, options


def _run(command, options, directory, check, timeout):
    check()
    with (directory / 'ocr.log').open('wb') as log:
        proc = subprocess.Popen(command, cwd=directory, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, **options)
        try:
            deadline = time.monotonic() + timeout
            while proc.poll() is None:
                check()
                if time.monotonic() >= deadline:
                    raise ValueError('Local OCR exceeded the page time limit.')
                time.sleep(.05)
            check()
            if proc.returncode:
                raise ValueError('Local OCR failed. Check that the selected language data is installed.')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)
    log_path = directory / 'ocr.log'
    # The caller may inspect bounded output e.g. --list-langs; never log text
    # or a user filename back to the service.
    with log_path.open('rb') as stream:
        return stream.read(16_384).decode('utf-8', errors='replace')


def _languages(exe, data, directory, check):
    command, options = _options(exe, data)
    command += ['--list-langs']
    if data is not None:
        command += ['--tessdata-dir', str(data)]
    return {line.strip() for line in _run(command, options, directory, check, 15).splitlines()}


def ocr_available(language='eng+ara'):
    if not isinstance(language, str) or language not in OCR_LANGUAGES:
        return False
    try:
        exe, data = _runtime()
        with tempfile.TemporaryDirectory(prefix='fsd-ocr-probe-') as name:
            available = _languages(exe, data, Path(name), lambda: None)
        return set(language.split('+')) <= available
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def _normalized_png(name, payload, target):
    if not isinstance(name, str) or not isinstance(payload, bytes) or not payload:
        raise ValueError('Invalid image filename or bytes.')
    if len(payload) > MAX_IMAGE_INPUT_BYTES:
        raise ValueError('Combined image input exceeds 50 MB.')
    expected = FORMATS.get(Path(name).suffix.lower())
    if expected is None:
        raise ValueError('Only PNG, JPG and JPEG images are supported.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(payload), formats=('PNG', 'JPEG')) as image:
                _inspect(image, expected, MAX_IMAGE_PIXELS)
                image.verify()
            with Image.open(io.BytesIO(payload), formats=('PNG', 'JPEG')) as image:
                _inspect(image, expected, MAX_IMAGE_PIXELS)
                image.load()
                with ImageOps.exif_transpose(image) as oriented:
                    if 'A' in oriented.getbands() or 'transparency' in oriented.info:
                        with oriented.convert('RGBA') as rgba, Image.new('RGB', rgba.size, 'white') as background:
                            with rgba.getchannel('A') as alpha:
                                background.paste(rgba, mask=alpha)
                            background.save(target, format='PNG', dpi=(DPI, DPI))
                    else:
                        with oriented.convert('RGB') as rgb:
                            rgb.save(target, format='PNG', dpi=(DPI, DPI))
    except (Image.DecompressionBombWarning, Image.DecompressionBombError,
            OSError, SyntaxError, OverflowError, EOFError) as exc:
        raise ValueError('Invalid, damaged or excessively large image.') from exc


def ocr_page(name, payload, language, check):
    """Return one image-preserving searchable PDF page and Tesseract UTF-8 text.

    The PNG/JPEG extension, payload and pixel budget are independently validated;
    EXIF rotation and alpha are normalized before recognition. All temporary files
    are removed on success, failure, timeout or transfer interruption.
    """
    if not isinstance(language, str) or language not in OCR_LANGUAGES:
        raise ValueError('Unsupported OCR language. Choose English, Arabic or both.')
    check()
    exe, data = _runtime()
    with tempfile.TemporaryDirectory(prefix='fsd-ocr-page-') as directory:
        root = Path(directory)
        image = root / 'image.png'
        output = root / 'result'
        _normalized_png(name, payload, image)
        check()
        command, options = _options(exe, data)
        command += [str(image), str(output), '-l', language, '--oem', '1', '--dpi', str(DPI)]
        if data is not None:
            command += ['--tessdata-dir', str(data)]
        command += ['pdf', 'txt']
        _run(command, options, root, check, OCR_TIMEOUT)
        pdf_path = output.with_suffix('.pdf')
        text_path = output.with_suffix('.txt')
        if (not pdf_path.is_file() or not text_path.is_file() or
                not 0 < pdf_path.stat().st_size <= MAX_PDF_BYTES or
                text_path.stat().st_size > MAX_OCR_TEXT_BYTES):
            raise ValueError('Local OCR yielded invalid or excessively large output.')
        pdf = pdf_path.read_bytes()
        text = text_path.read_text(encoding='utf-8').replace('\x0c', '').strip()
        if len(PdfReader(io.BytesIO(pdf)).pages) != 1:
            raise ValueError('Local OCR did not return exactly one PDF page.')
        check()
        return pdf, text
