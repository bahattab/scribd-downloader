"""Combine user-provided still images into an image-only PDF in input order."""
from __future__ import annotations

import io
import warnings
from pathlib import Path

from PIL import Image, ImageOps

MAX_IMAGE_COUNT = 50
MAX_IMAGE_INPUT_BYTES = 50 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_IMAGE_DIMENSION = 16_384
MAX_TOTAL_PIXELS = 40_000_000
MAX_PDF_BYTES = 50 * 1024 * 1024
DPI = 150

FORMATS = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG'}


def _inspect(image, expected, remaining):
    if image.format != expected or getattr(image, 'n_frames', 1) != 1:
        raise ValueError('Only still PNG and JPEG images matching their extension are supported.')
    width, height = image.size
    pixels = width * height
    if (not 1 <= width <= MAX_IMAGE_DIMENSION or
            not 1 <= height <= MAX_IMAGE_DIMENSION or
            pixels > MAX_IMAGE_PIXELS or pixels > remaining):
        raise ValueError('Image pixel limit exceeded.')
    return pixels


def images_to_pdf(images: list[tuple[str, bytes]]) -> bytes:
    """Convert a bounded collection of local user images; never fetch a URL.

    Image order is the exact order of the input list. Every image becomes one
    RGB/white PDF page. There is no text extraction, OCR or remote interaction.
    All input must pass before a PDF is returned, otherwise raise ValueError.
    """
    if not isinstance(images, (list, tuple)) or not 1 <= len(images) <= MAX_IMAGE_COUNT:
        raise ValueError(f'Choose 1–{MAX_IMAGE_COUNT} images.')
    total_bytes = 0
    entries = []
    for item in images:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ValueError('Each image must contain a filename and its bytes.')
        filename, payload = item
        if not isinstance(filename, str) or not isinstance(payload, bytes) or not payload:
            raise ValueError('Invalid image filename or bytes.')
        expected = FORMATS.get(Path(filename).suffix.lower())
        if expected is None:
            raise ValueError('Only PNG, JPG and JPEG images are supported.')
        total_bytes += len(payload)
        if total_bytes > MAX_IMAGE_INPUT_BYTES:
            raise ValueError('Combined image input exceeds 50 MB.')
        entries.append((expected, payload))

    pages = []
    total_pixels = 0
    try:
        # Convert Pillow's process-configured bomb warning into a local error.
        # Our stricter per-image and aggregate bounds apply independently.
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            for expected, payload in entries:
                with Image.open(io.BytesIO(payload), formats=('PNG', 'JPEG')) as image:
                    pixels = _inspect(image, expected, MAX_TOTAL_PIXELS - total_pixels)
                    image.verify()
                with Image.open(io.BytesIO(payload), formats=('PNG', 'JPEG')) as image:
                    _inspect(image, expected, MAX_TOTAL_PIXELS - total_pixels)
                    image.load()
                    oriented = ImageOps.exif_transpose(image)
                    try:
                        # Composite transparency against white, rather than
                        # dropping the alpha channel onto opaque black.
                        if 'A' in oriented.getbands() or 'transparency' in oriented.info:
                            with oriented.convert('RGBA') as rgba:
                                background = Image.new('RGB', rgba.size, 'white')
                                try:
                                    with rgba.getchannel('A') as alpha:
                                        background.paste(rgba, mask=alpha)
                                except BaseException:
                                    background.close()
                                    raise
                                pages.append(background)
                        else:
                            pages.append(oriented.convert('RGB'))
                    finally:
                        oriented.close()
                total_pixels += pixels

        result = io.BytesIO()
        pages[0].save(result, format='PDF', save_all=True,
                      append_images=pages[1:], resolution=DPI)
        if result.tell() > MAX_PDF_BYTES:
            raise ValueError('Generated PDF exceeds 50 MB.')
        return result.getvalue()
    except (Image.DecompressionBombWarning, Image.DecompressionBombError,
            OSError, SyntaxError, OverflowError, EOFError) as exc:
        raise ValueError('Invalid, damaged or excessively large image.') from exc
    finally:
        for page in pages:
            page.close()
