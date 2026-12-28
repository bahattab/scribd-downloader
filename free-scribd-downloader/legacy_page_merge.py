"""Verified disk-spooled PDF merge, adapted from the v0.5.0-build.1 exporter.

The earlier save_pdf_pages_individually() merged each disk-spooled PDF in page
order and closed the writer in finally. Port that local operation only. It
does not navigate, capture, unlock, alter or print a remote viewer.

Historical source: b643a60177f6265d70677f8f177e063d17ba3ed7
free-scribd-downloader/upstream/scribd-downloader.py
"""
import io, tempfile
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from documents import Unavailable
from image_import import MAX_PDF_BYTES


def merge_spooled_pages(page_files,expected,check):
    """Require precisely one valid unencrypted PDF page per ordered spool file."""
    if not 1<=expected<=500 or len(page_files)!=expected:
        raise Unavailable('Page spool is incomplete; no PDF saved.')
    writer=PdfWriter()
    try:
        for index,page_path in enumerate(page_files,1):
            check()
            try:
                path=Path(page_path)
                if path.stat().st_size>MAX_PDF_BYTES:
                    raise Unavailable('An exported page exceeds the output limit.')
                reader=PdfReader(path)
                if reader.is_encrypted or len(reader.pages)!=1:
                    raise Unavailable('Each exported page must contain exactly one unencrypted PDF page.')
                writer.append(reader,import_outline=False)
            except (OSError,ValueError,Unavailable) as exc:
                raise Unavailable(f'Exported page {index} of {expected} is invalid; no incomplete PDF saved.') from exc
            except Exception as exc:
                raise Unavailable(f'Exported page {index} of {expected} could not be read.') from exc
        check()
        output_handle=io.BytesIO()
        writer.write(output_handle)
        if output_handle.tell()>MAX_PDF_BYTES:
            raise Unavailable('Generated PDF exceeded its output limit.')
        result=output_handle.getvalue()
        if len(PdfReader(io.BytesIO(result)).pages)!=expected:
            raise Unavailable('Generated PDF page count did not match.')
        check()
        return result
    finally:
        writer.close()



def reassemble_printed_pages(data,check):
    """Reassemble the browser's already exported PDF; never acquire hidden pages."""
    reader=PdfReader(io.BytesIO(data))
    count=len(reader.pages)
    if reader.is_encrypted or not 1<=count<=500:
        raise Unavailable('Invalid browser PDF page count.')
    if count==1:return data
    with tempfile.TemporaryDirectory(prefix='fsd-print-spool-') as folder:
        files=[];total=0
        for index,page in enumerate(reader.pages,1):
            check()
            path=Path(folder)/f'{index:04d}.pdf'
            with PdfWriter() as writer:
                writer.add_page(page)
                writer.write(path)
            total+=path.stat().st_size
            if total>MAX_PDF_BYTES:
                raise Unavailable('Page spool exceeded its output limit.')
            files.append(path)
        return merge_spooled_pages(files,count,check)
