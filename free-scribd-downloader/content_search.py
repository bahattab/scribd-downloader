"""Anonymous, bounded search of public catalogue metadata across three sites.

A result is a reference, not evidence of permission or free availability.
The independent public web index is optional and never retrieves document bytes.
"""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, urlencode, parse_qs
from xml.etree import ElementTree as ET
import re, time, unicodedata
from documents import fetch, PublicLinks, Unavailable, TemporaryFailure, Interrupted

SITES={'scribd':'www.scribd.com','slideshare':'www.slideshare.net','everand':'www.everand.com'}
LIMIT=30
MAX_RESPONSE=5*1024*1024
CHALLENGE=re.compile(r'client challenge|access denied|just a moment|verify (?:that )?you are human|captcha',re.I)

def search_query(value):
    if not isinstance(value,str) or any(ord(c)<32 for c in value):raise ValueError('Enter a search phrase.')
    value=' '.join(value.split())
    if not 2<=len(value)<=150:raise ValueError('Enter 2–150 search characters.')
    return value

def official_url(platform,query):
    return 'https://'+SITES[platform]+'/search?'+urlencode({'q':query,'searchfrom':'header'} if platform=='slideshare' else {'query':query})

def _safe_https(value):
    if not isinstance(value,str) or len(value)>2048 or re.search(r'[\x00-\x20\\]',value):raise ValueError('Invalid search URL.')
    p=urlsplit(value)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.port not in (None,443):raise ValueError('Invalid search URL.')
    return p

def _official_validator(value,platform,query):
    p=_safe_https(value);params=parse_qs(p.query)
    keys=('q',) if platform=='slideshare' else ('query',)
    if p.hostname not in {SITES[platform],SITES[platform][4:]} or p.path.rstrip('/') not in ({'/search','/search/slideshow'} if platform=='slideshare' else {'/search'}) or not any(params.get(k)==[query] for k in keys):
        raise ValueError('Search redirected outside the official catalogue.')
    return p._replace(fragment='').geturl()

def _record(value,title,platform,provider):
    try:p=_safe_https(value)
    except (ValueError,TypeError):return None
    if p.hostname not in {SITES[platform],SITES[platform][4:]}:return None
    path=p.path.rstrip('/')
    if platform=='scribd':
        m=re.fullmatch(r'/(doc|document|presentation)/([0-9]+)(?:/[^/]+)?',path,re.I)
        if not m:return None
        kind='presentation' if m[1].lower()=='presentation' else 'document';identity=m[2]
    elif platform=='slideshare':
        m=re.fullmatch(r'/slideshow/[^/]+/([0-9]+)',path,re.I)
        if not m:return None
        kind='presentation';identity=m[1]
    else:
        m=re.fullmatch(r'/(book|audiobook|podcast-show|podcast|listen/podcast)/([0-9]+)(?:/[^/]+)?',path,re.I)
        if not m:return None
        kind={'book':'ebook','audiobook':'audiobook','podcast-show':'show','podcast':'episode','listen/podcast':'episode'}[m[1].lower()];identity=m[2]
    title=' '.join(str(title).split())[:300]
    if not title or title.casefold() in {'read more','view','download','open','learn more','listen','read','view more'}:return None
    return {'id':platform+':'+(kind+':' if platform=='everand' else '')+identity,
            'platform':platform,'kind':kind,'title':title,'url':'https://'+SITES[platform]+path,
            'provider':provider,'availability':'unverified','action':'podcast' if kind in {'show','episode'} else 'document' if platform!='everand' else 'open'}

class _Cards(HTMLParser):
    def __init__(self,base,platform):
        super().__init__(convert_charrefs=True);self.base=base;self.platform=platform;self.stack=[];self.anchor=None;self.rows=[];self.in_title=False;self.title='';self.heading=False;self.heading_text=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);style=a.get('style') or ''
        hidden=bool(self.stack and self.stack[-1][1]) or tag in PublicLinks.HIDDEN or 'hidden' in a or 'inert' in a or a.get('aria-hidden')=='true' or bool(re.search(r'display\s*:\s*none|visibility\s*:\s*hidden',style,re.I)) or bool(re.search(r'(?:^|[\s_-])hidden(?:$|[\s_-])',a.get('class') or '',re.I))
        if tag=='title':self.in_title=True
        if tag in {'h1','h2'} and not hidden:self.heading=True
        if tag not in PublicLinks.VOID:self.stack.append((tag,hidden))
        if tag=='a' and not hidden:self.anchor=[a.get('href') or '',[],a.get('aria-label') or a.get('title') or '']
        if tag=='img' and self.anchor and not hidden and a.get('alt'):self.anchor[1].append(a['alt'])
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in PublicLinks.VOID:self.handle_endtag(tag)
    def handle_data(self,data):
        if self.in_title:self.title+=data
        if self.heading:self.heading_text.append(data)
        if self.anchor and not (self.stack and self.stack[-1][1]):self.anchor[1].append(data)
    def handle_endtag(self,tag):
        if tag=='title':self.in_title=False
        if tag in {'h1','h2'}:self.heading=False
        if tag=='a' and self.anchor:
            href,parts,label=self.anchor;self.anchor=None
            row=_record(urljoin(self.base,href),label or ' '.join(parts),self.platform,'official')
            if row:self.rows.append(row)
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:del self.stack[i:];break

def parse_official(payload,base,platform):
    parser=_Cards(base,platform);parser.feed(payload.decode('utf-8','replace'));parser.close()
    if CHALLENGE.search(parser.title) or CHALLENGE.search(' '.join(parser.heading_text)):raise Unavailable('Official catalogue returned a security challenge.')
    return parser.rows

def _index_url(platform,query):
    # Only public, site-scoped metadata search. No proxying of platform files.
    return 'https://www.bing.com/search?'+urlencode({'format':'rss','q':'site:'+SITES[platform][4:]+' '+query})

def _index_validator(value,expected):
    p=_safe_https(value);want=urlsplit(expected)
    if p.hostname!='www.bing.com' or p.path!='/search' or parse_qs(p.query)!=parse_qs(want.query):raise ValueError('Public index redirected to an unexpected destination.')
    return p._replace(fragment='').geturl()

def parse_index(payload,platform):
    if re.search(rb'<!DOCTYPE|<!ENTITY',payload,re.I):raise Unavailable('Unexpected public index XML.')
    root=ET.fromstring(payload);rows=[]
    if root.tag!='rss':raise Unavailable('Public index did not return RSS search results.')
    for item in root.findall('./channel/item')[:100]:
        row=_record(item.findtext('link',''),item.findtext('title',''),platform,'web-index')
        if row:rows.append(row)
    return rows

def _terms(value):
    return set(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',value).casefold(),re.UNICODE))

def _rank(rows,query):
    terms=_terms(query);unique={}
    for row in rows:
        match=len(_terms(row['title'])&terms)
        if not match:continue
        score=(match,query.casefold() in row['title'].casefold(),row['provider']=='official')
        if row['id'] not in unique or score>unique[row['id']][0]:unique[row['id']]=(score,row)
    return [r for _,r in sorted(unique.values(),key=lambda v:v[0],reverse=True)[:LIMIT]]

def _one(platform,query,index,transport,renderer):
    official=official_url(platform,query);notes=[];rows=[];official_status='unavailable';index_status='disabled'
    deadline=time.monotonic()+25
    def check():
        if time.monotonic()>deadline:raise Interrupted()
    try:
        # The official sites render search results client-side. Use normal
        # browser navigation first, and use simple HTML only if no browser
        # could be started. Never switch methods after an access challenge.
        rendered=None
        if renderer is not None:
            def project(links):
                return _rank([r for link in links[:450] if isinstance(link,dict)
                    and (r:=_record(link.get('url'),link.get('title',''),platform,'official'))],query)
            rendered=renderer(official,lambda u:_official_validator(u,platform,query),project)
        if rendered is None:
            data,mime,_,final=transport(official,check,lambda *_:None,max_size=MAX_RESPONSE,accept='text/html,application/xhtml+xml',url_validator=lambda u:_official_validator(u,platform,query))
            final=_official_validator(final,platform,query)
            rows=_rank(parse_official(data,final,platform),query)
        else:rows=rendered
        official_status='results' if rows else 'no-public-cards'
    except (Unavailable,TemporaryFailure,Interrupted,ValueError,OSError) as exc:
        notes.append('Official catalogue did not return usable public results: '+(str(exc)[:200] or type(exc).__name__))
    if not rows and index:
        deadline=time.monotonic()+25
        expected=_index_url(platform,query)
        try:
            data,_,_,final=transport(expected,check,lambda *_:None,max_size=MAX_RESPONSE,accept='application/rss+xml,application/xml,text/xml',url_validator=lambda u:_index_validator(u,expected))
            _index_validator(final,expected)
            rows=_rank(parse_index(data,platform),query)
            index_status='results' if rows else 'no-results'
        except (Unavailable,TemporaryFailure,Interrupted,ValueError,OSError,ET.ParseError):index_status='unavailable';notes.append('Public web index did not return usable results.')
    return {'platform':platform,'officialUrl':official,'officialStatus':official_status,'indexStatus':index_status,'warnings':notes,'results':rows}

def search_public_content(query,platform='all',index=True,*,transport=fetch,renderer=None):
    query=search_query(query)
    if platform not in ('all',*SITES) or type(index) is not bool:raise ValueError('Choose a valid catalogue and index option.')
    if renderer is None and transport is fetch:
        from catalogue_cards import render_cards
        renderer=render_cards
    platforms=list(SITES) if platform=='all' else [platform]
    with ThreadPoolExecutor(max_workers=len(platforms)) as workers:
        reports=list(workers.map(lambda site:_one(site,query,index,transport,renderer),platforms))
    return {'query':query,'platforms':reports,'total':sum(len(r['results']) for r in reports),'partial':any(r['officialStatus']!='results' for r in reports),'availability':'unverified'}
