"""Download user-confirmed, directly offered image files and merge in order.

No reader/preview endpoints, DOM page capture, URL guessing, cookies, or
protected source assets. A complete output is committed only if every requested
page is acquired and validated. Per-page conversion avoids retaining all raw
decoded pixels at once.
"""
from __future__ import annotations
import io
import hashlib
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from pypdf import PdfWriter, PdfReader
from documents import fetch, public_image_url, Unavailable
from image_import import images_to_pdf, MAX_PDF_BYTES, MAX_IMAGE_INPUT_BYTES

MAX_REMOTE_IMAGES=500
MAX_REMOTE_INPUT_BYTES=200*1024*1024

def normalize_image_urls(values,expected=None):
    if not isinstance(values,list) or not 1<=len(values)<=MAX_REMOTE_IMAGES:
        raise ValueError('Choose 1–500 public image links.')
    if any(not isinstance(value,str) for value in values):
        raise ValueError('Invalid public image link.')
    urls=[public_image_url(value) for value in values]
    # Duplicates might be intentional blank pages, but the user should review
    # unique page links before submitting to avoid an accidental duplicate.
    if len(set(urls))!=len(urls):raise ValueError('Remove duplicate image links.')
    if expected is not None and (type(expected) is not int or expected!=len(urls)):
        raise ValueError('The expected page count must match the number of image links.')
    return urls

def acquire_image_pdf(urls,check,progress,rate=0,transport=fetch):
    return _acquire_pages(urls,check,progress,rate,transport)[0]

def acquire_image_ocr(urls,check,progress,rate=0,language='eng+ara',transport=fetch):
    """All requested pages must validate and OCR successfully before any output."""
    from ocr_pipeline import OCR_LANGUAGES
    if language not in OCR_LANGUAGES:raise ValueError('Choose English, Arabic, or both for OCR.')
    return _acquire_pages(urls,check,progress,rate,transport,language)

def _acquire_pages(urls,check,progress,rate,transport,language=None):
    urls=normalize_image_urls(urls)
    writer=PdfWriter()
    received=spooled=text_length=0
    text_pages=[];digest=hashlib.sha256()
    try:
        with tempfile.TemporaryDirectory(prefix='fsd-image-pages-') as temp:
            for i,url in enumerate(urls):
                check()
                def current_progress(n,total,speed):
                    # Progress is page-oriented; never claim more complete pages
                    # than were validated, and avoid resetting per-page totals.
                    progress(i,len(urls),speed)
                remaining=MAX_REMOTE_INPUT_BYTES-received
                if remaining<=0:raise Unavailable('Combined remote image input exceeds 200 MB.')
                try:
                    payload,mime,_,final=transport(url,check,current_progress,rate,
                        max_size=min(MAX_IMAGE_INPUT_BYTES,remaining),accept='image/png,image/jpeg,application/octet-stream',
                        url_validator=public_image_url)
                    final=public_image_url(final)
                    if mime not in {'image/png','image/jpeg','application/octet-stream'}:
                        raise Unavailable('The source did not return a downloadable PNG or JPEG image.')
                    if len(payload)>min(MAX_IMAGE_INPUT_BYTES,remaining):raise Unavailable('Image input exceeds size limit.')
                    if language:
                        from ocr_pipeline import ocr_page
                        page,text=ocr_page(urlsplit(final).path,payload,language,check)
                        text_length+=len(text)
                        if text_length>5_000_000:raise Unavailable('OCR text exceeds limit.')
                        text_pages.append(text)
                    else:page=images_to_pdf([(urlsplit(final).path,payload)])
                    digest.update(hashlib.sha256(payload).digest())
                except (Unavailable,ValueError) as exc:
                    raise Unavailable(f'Image page {i+1} of {len(urls)} unavailable or invalid; no incomplete PDF saved.') from exc
                received+=len(payload);spooled+=len(page)
                if spooled>MAX_PDF_BYTES:raise Unavailable('Generated PDF exceeds 50 MB; no incomplete PDF saved.')
                path=Path(temp)/f'{i+1:04d}.pdf';path.write_bytes(page)
                writer.append(str(path))
                progress(i+1,len(urls),0)
                del payload,page
            check()
            result=io.BytesIO();writer.write(result);result=result.getvalue()
            if len(result)>MAX_PDF_BYTES or len(PdfReader(io.BytesIO(result)).pages)!=len(urls):
                raise Unavailable('Generated PDF exceeded its limit or page count did not match.')
            return result,'\n\n'.join(text_pages),{'pages':len(urls),'recognizedPages':sum(bool(t.strip()) for t in text_pages),'imageSha256':digest.hexdigest()}
    finally:writer.close()
