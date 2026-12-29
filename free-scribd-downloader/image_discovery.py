"""Discover explicitly offered, numbered public publisher image downloads.

A regular public document page (or a standalone publisher HTML index) is only
an index, not permission to retrieve rendering assets. No image elements,
script state, browser sessions, preview endpoints or guessed URL patterns are
used. The entire index must declare one consistent total and enumerate every
page exactly once before any image can be acquired.
"""
from __future__ import annotations
import re
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit
from documents import (BLOCKED_ROUTE, DOWNLOAD_LABEL, AUTH_LABEL, SCRIBD_PAGE,
                       Unavailable, PublicMethodNotOffered, checked_url, fetch, html_type, name_for_url,
                       public_image_url, safe_name, scribd_host, slideshare_host)
from remote_images import MAX_REMOTE_IMAGES, normalize_image_urls

_MAX_HTML = 5 * 1024 * 1024
_NONPUBLIC_HOST = re.compile(r'\.(?:local|localhost|localdomain|internal|intranet|lan|onion|invalid|test|example)$',re.I)
_PLATFORM_MARKERS = ('slideshare','scribd','sscdn','everand')
_PAGE_LABEL = re.compile(r'(?:(?:\b(?:page|slide)\b)|(?:الصفحة|صفحة|الشريحة|شريحة))\s*[:#]?\s*([0-9]+)(?:\s*(?:of|/|من)\s*([0-9]+))?(?![0-9])',re.I)
_PAGE_WORD = re.compile(r'\b(?:page|slide)\b|الصفحة|صفحة|الشريحة|شريحة',re.I)
_NUMBER_KEYS = ('data-page','data-page-number','data-slide-number')
_COUNT_KEYS = ('data-page-count','data-total-pages','data-slide-count','data-total-slides')
_LOCK_LABEL = re.compile(r'\b(?:locked|members?[ -]only|paywall|restricted|subscriber[ -]only|paid[ -]only)\b|مقفل|للمشتركين',re.I)
_HIDDEN_CLASS = re.compile(r'(?:^|[\s_-])(?:hidden|disabled|locked|premium|paywall|preview|blurred|offscreen|restricted)(?:$|[\s_-])|(?:^|\s)(?:sr-only|d-none)(?:$|\s)',re.I)
_HIDE_STYLE = re.compile(r'(?:display\s*:\s*none\b|visibility\s*:\s*(?:hidden|collapse)\b|opacity\s*:\s*0(?:\.0*)?\s*(?:!important\s*)?(?:;|$))',re.I)
_CHALLENGE = re.compile(r'\b(?:client challenge|just a moment|access denied|attention required|verify (?:that )?you are human|captcha|security check|checking your browser|cloudflare challenge)\b|^\s*(?:sign\s*in|log\s*in)\b',re.I)
# Specific download gates, rather than generic account/navigation labels.
_DOWNLOAD_GATE = re.compile(r'\b(?:upload (?:a document )?to download|start (?:a |your )?(?:[0-9]+[- ]day )?free trial|(?:sign|log)[ -]?in to download|subscribe to download|download requires (?:a )?(?:membership|subscription)|download this document.*requires (?:a )?(?:membership|subscription))\b|تسجيل الدخول للتنزيل|اشترك للتنزيل',re.I)
_CHALLENGE_ATTR = re.compile(r'(?:^|[\s_-])(?:cf-challenge|challenge-form|challenge-running|captcha-container|human-verification)(?:$|[\s_-])',re.I)
_VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
_HIDDEN_TAGS = {'script','style','template','noscript','head','iframe','svg','object','embed','picture','video','audio'}


def _safe_paths(path):
    # Don't turn encoded reader/preview or traversing paths into requests.
    decoded=unquote(path)
    if (any(char in decoded for char in ('%','?','#')) or re.search(r'\\|[\x00-\x1f\x7f]',decoded) or
            any(segment in ('.','..') for segment in decoded.split('/')) or
            BLOCKED_ROUTE.search(decoded)):
        raise ValueError('Use a public document or standalone publisher HTML index.')
    return decoded


def image_source_url(value):
    """Validate an anonymous normal document/HTML index, never a viewer URL."""
    result=checked_url(value)
    p=urlsplit(result)
    if p.query or _NONPUBLIC_HOST.search(p.hostname or ''):
        raise ValueError('Use an anonymous public document URL without a query string.')
    path=_safe_paths(p.path)
    if scribd_host(p.hostname) and SCRIBD_PAGE.fullmatch(p.path):
        return result
    if slideshare_host(p.hostname):
        # checked_url already validates the ordinary slideshow/legacy URL.
        return result
    if (any(part in (p.hostname or '') for part in _PLATFORM_MARKERS)
            or not path.lower().endswith(('.html','.htm'))):
        raise ValueError('Use a regular Scribd/SlideShare document or a public publisher HTML image index.')
    return result


def _source_identity(url):
    p=urlsplit(url)
    pieces=p.path.rstrip('/').split('/')
    if scribd_host(p.hostname):
        return ('scribd',pieces[2])
    if slideshare_host(p.hostname):
        if len(pieces)==4 and pieces[1].lower()=='slideshow':
            return ('slideshare',pieces[3])
        return ('slideshare-legacy',pieces[1],pieces[2])
    # Never silently switch to a different external document/image index.
    return ('index',p.hostname,p.path)


def _integer(value):
    if not isinstance(value,str) or not re.fullmatch('[0-9]{1,4}',value.strip()):
        raise Unavailable('The public image index has an invalid page number or total.')
    parsed=int(value.strip())
    if not 1<=parsed<=MAX_REMOTE_IMAGES:
        raise Unavailable('The public image index exceeds 500 pages or has an invalid number.')
    return parsed


def _declared(attributes,keys):
    return [_integer(attributes[k]) for k in keys if k in attributes]


def _explicit_access_disabled(a):
    if a.get('aria-hidden','').lower()=='true' or a.get('aria-disabled','').lower()=='true':
        return True
    if any(k in a for k in ('hidden','inert','disabled')):
        return True
    if a.get('data-public','').lower() in ('false','0','no'):
        return True
    if a.get('data-access','').lower() in ('private','locked','restricted','premium','paid','preview'):
        return True
    for key in ('data-locked','data-preview','data-premium','data-restricted','data-paywall'):
        if key in a and a[key].lower() not in ('false','0','no'):
            return True
    return bool(_HIDDEN_CLASS.search(a.get('class','')) or _HIDE_STYLE.search(a.get('style','')))


class _PageIndex(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]
        self.anchor=None
        self.anchors=[]
        self.heading=None
        self.title=''
        self.title_open=False
        self.access_blocked=False
        self.base_href=False
        self.malformed=False
        self.visible_tail=''

    def handle_starttag(self,tag,attrs):
        a={k:(v if v is not None else '') for k,v in attrs}
        inherited=bool(self.stack and self.stack[-1][1])
        blocked=(inherited or tag in _HIDDEN_TAGS or _explicit_access_disabled(a) or
                 (tag in ('details','dialog') and 'open' not in a))
        if tag=='title':
            self.title_open=True
        if tag=='base' and a.get('href','').strip():
            self.base_href=True
        if tag=='meta':
            marker=(a.get('itemprop') or a.get('name') or a.get('property') or '').lower()
            if marker in ('isaccessibleforfree','is_accessible_for_free') and a.get('content','').lower() in ('false','0','no'):
                self.access_blocked=True
        if tag not in _HIDDEN_TAGS and _CHALLENGE_ATTR.search(a.get('id','')+' '+a.get('class','')):
            self.access_blocked=True
        if tag not in _VOID:
            if len(self.stack)>=128:
                raise Unavailable('The public HTML index is nested too deeply.')
            self.stack.append((tag,blocked,a))
        if tag in ('h1','h2','h3') and not blocked:
            self.heading=(tag,[])
        if tag=='a' and self.anchor is not None:
            self.malformed=True
        if tag=='a' and not blocked:
            if self.anchor is not None:
                return
            totals=[frame[2] for frame in self.stack if not frame[1]]
            self.anchor=(a,[],totals)

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_data(self,data):
        if self.title_open:
            self.title=(self.title+data)[:500]
        if self.stack and self.stack[-1][1]:
            return
        # Also detect a gate whose label is split across inline elements.
        visible=' '.join((self.visible_tail+' '+data).split())
        if _DOWNLOAD_GATE.search(visible):
            self.access_blocked=True
        self.visible_tail=visible[-160:]
        if self.anchor is not None:
            # A huge label cannot be a meaningful explicit numbered download.
            if sum(map(len,self.anchor[1]))<1000:
                self.anchor[1].append(data[:1000])
        if self.heading is not None and sum(map(len,self.heading[1]))<1000:
            self.heading[1].append(data[:1000])

    def handle_endtag(self,tag):
        if tag=='title':
            self.title_open=False
        if self.heading is not None and tag==self.heading[0]:
            if _CHALLENGE.search(' '.join(self.heading[1]).strip()):
                self.access_blocked=True
            self.heading=None
        if tag=='a' and self.anchor is not None:
            if len(self.anchors)>=10000:
                raise Unavailable('The public HTML index contains too many links.')
            self.anchors.append(self.anchor)
            self.anchor=None
        for index in range(len(self.stack)-1,-1,-1):
            if self.stack[index][0]==tag:
                del self.stack[index:]
                break


def _ordered_pages(parser,source):
    if parser.access_blocked or _CHALLENGE.search(parser.title):
        raise Unavailable('The source requires access verification or membership; no page images acquired.')
    if parser.malformed or parser.anchor is not None:
        raise Unavailable('The public image index contains an ambiguous download anchor.')
    numbered={}
    identities=set()
    counts=set()
    declared_scopes=[]
    for a,text,ancestors in parser.anchors:
        label=' '.join([*text,a.get('aria-label',''),a.get('title','')]).strip()
        href=a.get('href','').strip()
        if not href or ('download' not in a and not DOWNLOAD_LABEL.search(label)):
            continue
        # Ordinary image or thumbnail elements are deliberately ignored.
        try:
            is_image=bool(re.search(r'\.(?:png|jpe?g)$',urlsplit(href).path,re.I))
        except ValueError:
            continue
        if not is_image:
            continue
        matched=list(_PAGE_LABEL.finditer(label))
        numbered_evidence=bool(matched or any(key in a for key in _NUMBER_KEYS) or _PAGE_WORD.search(label))
        total_evidence=any(any(key in frame for key in _COUNT_KEYS) for frame in ancestors)
        if not numbered_evidence and not total_evidence:
            # Generic logo/illustration download, not part of a page index.
            continue
        if AUTH_LABEL.search(label) or _LOCK_LABEL.search(label):
            raise Unavailable('At least one image page requires restricted access; no complete index verified.')
        numbers=set(_declared(a,_NUMBER_KEYS))
        numbers.update(_integer(m.group(1)) for m in matched)
        if len(numbers)!=1:
            raise Unavailable('An explicitly offered image page has no unique number.')
        number=numbers.pop()
        page_totals=set(_integer(m.group(2)) for m in matched if m.group(2))
        scoped_totals=[]
        for frame in ancestors:
            declared=_declared(frame,_COUNT_KEYS)
            page_totals.update(declared)
            if declared and frame is not a:
                scoped_totals.append(id(frame))
        if len(page_totals)!=1:
            raise Unavailable('An explicitly offered image page has no unique total page count.')
        counts.update(page_totals)
        if scoped_totals:
            declared_scopes.append(set(scoped_totals))
        try:
            if parser.base_href and not urlsplit(href).scheme:
                raise ValueError('Relative image link uses a separate base URL.')
            resolved=public_image_url(urljoin(source,href))
            resolved_parts=urlsplit(resolved)
            link_identity=(resolved_parts.hostname,_safe_paths(resolved_parts.path))
        except ValueError as exc:
            raise Unavailable('An image page is not an anonymous external publisher download.') from exc
        if number in numbered or link_identity in identities:
            raise Unavailable('The public image index has duplicate page numbers or links.')
        numbered[number]=resolved
        identities.add(link_identity)
        if len(numbered)>MAX_REMOTE_IMAGES:
            raise Unavailable('Public image indexes may contain at most 500 pages.')
    if not numbered:
        error=PublicMethodNotOffered if parser.title.strip() else Unavailable
        raise error('No explicitly downloadable, numbered public publisher image pages were found.')
    if declared_scopes and not set.intersection(*declared_scopes):
        raise Unavailable('The public image downloads belong to separate index sections.')
    if len(counts)!=1:
        raise Unavailable('No unique total page count is declared by the public image index.')
    expected=counts.pop()
    if set(numbered)!=set(range(1,expected+1)):
        raise Unavailable('The public image index is incomplete; no PDF or OCR output was saved.')
    try:
        return normalize_image_urls([numbered[i] for i in range(1,expected+1)],expected)
    except ValueError as exc:
        raise Unavailable('The public image index is not a complete, unique list.') from exc


def discover_image_pages(source,check,transport=fetch):
    """Return a count-verified manifest from one ordinary public HTML response.

    Count verification means only that the explicitly published image sequence
    agrees with its declared total; it does not establish the original
    document's content, legal status, or edition.
    """
    canonical=image_source_url(source)
    identity=_source_identity(canonical)
    def same_document_url(value):
        parsed=image_source_url(value)
        if _source_identity(parsed)!=identity:
            raise ValueError('The source redirected to a different document or publisher index.')
        return parsed
    check()
    payload,mime,_,final=transport(canonical,check,lambda *_:None,0,max_size=_MAX_HTML,
            accept='text/html,application/xhtml+xml,text/plain',url_validator=same_document_url)
    return image_manifest_from_response(canonical,final,payload,mime,check)


def parse_public_page(payload,mime,check):
    if len(payload)>_MAX_HTML or not html_type(mime,payload):
        raise Unavailable('The source is not a public HTML page image index.')
    parser=_PageIndex()
    parser.feed(payload.decode('utf-8-sig','replace'))
    parser.close()
    check()
    if parser.access_blocked or _CHALLENGE.search(parser.title):
        raise Unavailable('The source requires access verification or membership; no page images acquired.')
    return parser

def image_manifest_from_response(source,final,payload,mime,check):
    """Inspect the same ordinary public HTML response; do not re-fetch it.

    This is shared by explicit image mode and the 0.5-style queue fallback.
    It validates identity and count before retrieving even one page.
    """
    check()
    try:
        canonical=image_source_url(source)
        final=image_source_url(final)
        if _source_identity(final)!=_source_identity(canonical):
            raise ValueError('The source redirected to a different document.')
    except ValueError as exc:
        raise Unavailable('The source redirected to a different or restricted document.') from exc
    parser=parse_public_page(payload,mime,check)
    urls=_ordered_pages(parser,final)
    return {'urls':urls,'source':final,'pageCount':len(urls),
            'title':safe_name(parser.title or name_for_url(final)),'countVerified':True}

