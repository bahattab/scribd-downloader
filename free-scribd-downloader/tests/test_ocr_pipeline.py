from __future__ import annotations

import io
import os
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader

from ocr_pipeline import OCR_LANGUAGES, _run, ocr_available, ocr_page


def font():
    candidates = [
        Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / 'arial.ttf',
        Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
        Path('/System/Library/Fonts/Supplemental/Arial.ttf'),
    ]
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), 72, layout_engine=ImageFont.Layout.BASIC)
    raise unittest.SkipTest('No suitable test rendering font installed.')


def page_bytes(line):
    with Image.new('RGB', (2100, 500), 'white') as image:
        ImageDraw.Draw(image).text((80, 120), line, fill='black', font=font())
        result = io.BytesIO()
        image.save(result, format='PNG')
        return result.getvalue()


class OcrPipelineTests(unittest.TestCase):
    def test_language_validation_is_strict(self):
        self.assertEqual(OCR_LANGUAGES, {'eng', 'ara', 'eng+ara'})
        for invalid in (None, '', 'eng --help', 'fra', ['eng']):
            self.assertFalse(ocr_available(invalid))
            with self.assertRaisesRegex(ValueError, 'Unsupported OCR language'):
                ocr_page('valid.png', b'x', invalid, lambda: None)

    def test_check_before_runtime(self):
        class StopCheck(Exception):
            pass
        def stop():
            raise StopCheck()
        with self.assertRaises(StopCheck):
            ocr_page('page.png', b'x', 'eng', stop)

    def test_running_child_cancellation(self):
        class StopCheck(Exception):
            pass
        seen = 0
        def check():
            nonlocal seen
            seen += 1
            if seen >= 3:
                raise StopCheck()
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(StopCheck):
                _run([sys.executable, '-c', 'import time; time.sleep(30)'],
                     {}, Path(directory), check, 60)
        self.assertGreaterEqual(seen, 3)

    def test_running_child_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'time limit'):
                _run([sys.executable, '-c', 'import time; time.sleep(30)'],
                     {}, Path(directory), lambda: None, .1)

    @unittest.skipUnless(ocr_available('eng'), 'Local Tesseract English model unavailable')
    def test_actual_english_ocr_search_layer(self):
        expected = 'The quick brown fox jumps over the lazy dog.'
        pdf, text = ocr_page('page.png', page_bytes(expected), 'eng', lambda: None)
        document = PdfReader(io.BytesIO(pdf))
        self.assertEqual(len(document.pages), 1)
        self.assertIn(expected, text)
        self.assertIn(expected, document.pages[0].extract_text())
        self.assertGreater(len(document.pages[0].images), 0)

    @unittest.skipUnless(ocr_available('eng'), 'Local Tesseract English model unavailable')
    def test_actual_jpeg_exif_orientation(self):
        expected = 'Orientation is preserved.'
        with Image.open(io.BytesIO(page_bytes(expected))) as image:
            with image.transpose(Image.Transpose.ROTATE_90) as rotated:
                result = io.BytesIO()
                exif = Image.Exif()
                exif[274] = 6
                rotated.save(result, format='JPEG', exif=exif, quality=95)
        pdf, text = ocr_page('rotated.jpg', result.getvalue(), 'eng', lambda: None)
        reader = PdfReader(io.BytesIO(pdf))
        self.assertIn(expected.casefold(), text.casefold())
        self.assertGreater(reader.pages[0].mediabox.width, reader.pages[0].mediabox.height)

    @unittest.skipUnless(ocr_available('ara'), 'Local Tesseract Arabic model unavailable')
    def test_actual_arabic_ocr_sidecar(self):
        # Fixed original test pixels avoid differing Windows/Unix font
        # coverage and RTL shaping. Crop the Arabic line from the public
        # bilingual project fixture without changing any glyph pixels.
        fixture = Path(__file__).parent / 'fixtures' / 'ocr-page-002.png'
        with Image.open(fixture) as source:
            with source.crop((0, 160, 1500, 500)) as arabic_line:
                buffer = io.BytesIO()
                arabic_line.save(buffer, format='PNG')
                payload = buffer.getvalue()
        expected = 'جامعة الملك عبد العزيز'
        for language in ('ara', 'eng+ara') if ocr_available('eng+ara') else ('ara',):
            with self.subTest(language=language):
                pdf, text = ocr_page('arabic.png', payload, language, lambda: None)
                self.assertEqual(text, expected)
                document = PdfReader(io.BytesIO(pdf))
                self.assertEqual(len(document.pages), 1)
                self.assertGreater(len(document.pages[0].images), 0)
                # PDF extraction direction differs by extractor; sidecar above
                # is the authoritative logical-order text for TXT / DOCX.
                self.assertTrue(document.pages[0].extract_text().strip())

    @unittest.skipUnless(ocr_available('eng'), 'Local Tesseract English model unavailable')
    def test_bad_image_and_mismatched_extension(self):
        for name, payload in [('page.png', b'malformed'),
                              ('page.jpg', page_bytes('Text')),
                              ('page.gif', page_bytes('Text'))]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                ocr_page(name, payload, 'eng', lambda: None)


if __name__ == '__main__':
    unittest.main()
