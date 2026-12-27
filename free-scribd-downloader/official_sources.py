"""Curated, explicitly selected official editions of the same public-domain works.

The reviewed publisher PDFs are pinned, not the bytes of the Scribd upload.
Never infer a match from a slug alone or silently substitute a different edition.
"""
import copy
import hashlib
import re
from discovery import discover, scribd_parts
from documents import checked_url, scribd_host, SCRIBD_PAGE, urlsplit, fetch, identify, Unavailable

SOURCES = {
    '202897220': {
        'title': 'U.S. Constitution and Amendments',
        'publisher': 'Congress.gov — Constitution Annotated',
        'url': 'https://constitution.congress.gov/static/files/Literal_Print_of_Constitution_MCT_1.9.26.pdf',
        'scribdUrl': 'https://www.scribd.com/document/202897220/The-Constitution-of-the-United-States-With-Amendments',
        'originalPages': 17, 'pages': 20,
        'sha256': '4d85f1cbfcb9789f10bf306e379e97ff150ea235249190a188b0c05923fd6f19',
    },
    '310912574': {
        'title': 'Luther v. Borden, 48 U.S. (7 How.) 1 (1849)',
        'publisher': 'Library of Congress — U.S. Reports',
        'url': 'https://tile.loc.gov/storage-services/service/ll/usrep/usrep048/usrep048001/usrep048001.pdf',
        'scribdUrl': 'https://www.scribd.com/document/310912574/Luther-v-Borden-48-U-S-1-1849',
        'originalPages': 86, 'pages': 88,
        'sha256': '17097718d1ca3a36d0a520acf26eaacc211fa457b118de7b1f2023fe0135cc7c',
    },
}

def source_for(url):
    p = urlsplit(checked_url(url))
    if scribd_host(p.hostname) and SCRIBD_PAGE.fullmatch(p.path) and p.path.split('/')[1].lower() in {'doc','document'}:
        ident = p.path.split('/')[2]
        if ident in SOURCES:
            return dict(copy.deepcopy(SOURCES[ident]), id=ident,
                        matchScope='same_work_different_publisher_edition',
                        exactScribdFile=False)
    raise ValueError('No verified official edition for this Scribd document. No files queued.')

def request_for(url):
    try:return source_for(url)
    except ValueError:
        ident,slug=scribd_parts(url)
        return {'id':ident,'title':slug.replace('-',' ') or ident,'matchScope':'pending','exactScribdFile':False,'originalPages':None,'pages':None,'url':None,'publisher':None}

def catalog():
    return [source_for(s['scribdUrl']) for s in SOURCES.values()]

def acquire_official(original, check, progress, rate=0, transport=fetch, confirmation=None):
    try:spec = source_for(original)
    except ValueError:return discover(original,check,progress,rate,transport,confirmation)
    payload,mime,filename,final = transport(spec['url'],check,progress,rate)
    check()
    if (final != spec['url'] or mime != 'application/pdf' or
            identify(payload,mime,filename or final) != 'pdf' or
            hashlib.sha256(payload).hexdigest() != spec['sha256']):
        raise Unavailable('Official edition changed or could not be verified. No new files saved.')
    # SHA-256 is pinned to the full PDF whose page count and text markers
    # passed the independent live preflight; a different PDF is not accepted.
    return payload,'pdf',spec['title']+' - Official edition',spec
