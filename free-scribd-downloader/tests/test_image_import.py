"""Real PNG/JPEG decoding and PDF generation, with malformed-input checks."""
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
from pypdf import PdfReader
import image_import


def make_image(fmt='PNG', size=(30, 20), color='red', exif=None, mode='RGB'):
    with Image.new(mode, size, color) as image:
        out = io.BytesIO()
        kwargs = {'exif': exif} if exif is not None else {}
        image.save(out, format=fmt, **kwargs)
        return out.getvalue()


class ImageImportTests(unittest.TestCase):
    def test_two_actual_images_in_order_and_orientation(self):
        png = make_image(size=(30, 20), color=(0, 0, 0, 0), mode='RGBA')
        exif = Image.Exif()
        exif[274] = 6  # rotate 90 degrees clockwise when displayed
        jpeg = make_image('JPEG', (40, 60), 'blue', exif=exif)
        payload = image_import.images_to_pdf([('first.png', png), ('next.JPEG', jpeg)])
        reader = PdfReader(io.BytesIO(payload))
        self.assertEqual(len(reader.pages), 2)
        self.assertEqual([page.extract_text() for page in reader.pages], ['', ''])
        first, second = (reader.pages[i].images[0].image for i in range(2))
        self.assertEqual(first.size, (30, 20))
        self.assertEqual(second.size, (60, 40))
        self.assertEqual(first.mode, 'RGB')
        self.assertEqual(second.mode, 'RGB')
        self.assertTrue(all(channel >= 250 for channel in first.getpixel((5, 5))))
        r, g, b = second.getpixel((5, 5))
        self.assertGreater(b, 240)
        self.assertLess(r, 20)
        self.assertLess(g, 20)

    def test_invalid_input_or_mislabeled_images(self):
        png = make_image()
        for images in ([], [('x.png', b'bad')], [('x.jpg', png)], [('x.gif', png)],
                       [('x.png', png[:20])], [('x.png', b'')], [('x.png', 'not bytes')]):
            with self.subTest(images=repr(images)[:60]), self.assertRaises(ValueError):
                image_import.images_to_pdf(images)

    def test_boundaries(self):
        png = make_image(size=(10, 10))
        one = [('x.png', png)]
        two = one * 2
        for field, value, inputs in (
            ('MAX_IMAGE_COUNT', 1, two),
            ('MAX_IMAGE_INPUT_BYTES', len(png) - 1, one),
            ('MAX_IMAGE_PIXELS', 99, one),
            ('MAX_IMAGE_DIMENSION', 9, one),
            ('MAX_TOTAL_PIXELS', 150, two),
            ('MAX_PDF_BYTES', 100, one),
        ):
            with self.subTest(field=field), patch.object(image_import, field, value), self.assertRaises(ValueError):
                image_import.images_to_pdf(inputs)

    def test_decompression_bomb_warning_rejected(self):
        png = make_image(size=(10, 10))
        with patch.object(Image, 'MAX_IMAGE_PIXELS', 80), self.assertRaises(ValueError):
            image_import.images_to_pdf([('x.png', png)])

    def test_apng_rejected(self):
        with Image.new('RGB', (10, 10), 'red') as first, Image.new('RGB', (10, 10), 'blue') as second:
            data = io.BytesIO()
            first.save(data, format='PNG', save_all=True, append_images=[second], duration=100)
            with self.assertRaises(ValueError):
                image_import.images_to_pdf([('animation.png', data.getvalue())])


if __name__ == '__main__':
    unittest.main()
