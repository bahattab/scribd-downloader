"""Anonymous, bounded search of public catalogue metadata across three sites.

Scribd and SlideShare are asked through the same public JSON requests that
their own search pages send. The browser reads Everand, and is the fallback.

A result is a reference, not evidence of permission or free availability.
The independent public web index is optional and never retrieves document bytes.
"""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, urlencode, parse_qs, unquote
from xml.etree import ElementTree as ET
import json, re, time, unicodedata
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
    if title.casefold() in {'','read more','view','download','open','learn more','listen','read','view more'}:
        slug=path.split('/')[-2 if platform=='slideshare' else -1]
        if not slug.isdecimal() and '-' in slug:
            title=' '.join(unquote(slug).replace('-',' ').split())[:300]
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
        if row:row['indexSource']='Bing';rows.append(row)
    return rows

def _ddg_url(platform,query):
    return 'https://html.duckduckgo.com/html/?'+urlencode({'q':'site:'+SITES[platform][4:]+' '+query})

def _ddg_validator(value,expected):
    p=_safe_https(value);want=urlsplit(expected)
    if p.hostname!='html.duckduckgo.com' or p.path.rstrip('/')!='/html' or parse_qs(p.query)!=parse_qs(want.query):
        raise ValueError('Public index redirected to an unexpected destination.')
    return p._replace(fragment='').geturl()

class _PublicIndexCards(HTMLParser):
    """Project only visible search-result anchors from DDG's public HTML UI."""
    def __init__(self,base,platform):
        super().__init__(convert_charrefs=True);self.base=base;self.platform=platform;self.active=None;self.rows=[];self.title=False;self.page_title=[];self.challenge=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='title':self.title=True
        if (tag=='form' and ('anomaly' in (a.get('action') or '').lower() or 'challenge' in (a.get('id') or '').lower())):self.challenge=True
        if tag=='a' and 'result__a' in (a.get('class') or '').split() and 'hidden' not in a and a.get('aria-hidden')!='true':
            self.active=[a.get('href') or '',[]]
    def handle_data(self,data):
        if self.title:self.page_title.append(data)
        if self.active:self.active[1].append(data)
    def handle_endtag(self,tag):
        if tag=='title':self.title=False
        if tag=='a' and self.active:
            href,parts=self.active;self.active=None
            try:
                p=_safe_https(urljoin(self.base,href))
                if p.hostname in ('duckduckgo.com','www.duckduckgo.com','html.duckduckgo.com') and p.path.rstrip('/')=='/l':
                    # Public link parameter provided by the result anchor.
                    # Do not follow the tracking redirect or decode opaque tokens.
                    target=parse_qs(p.query).get('uddg',[])
                    if len(target)!=1:return
                    dest=target[0]
                else:dest=p.geturl()
                row=_record(dest,' '.join(parts),self.platform,'web-index')
                if row:row['indexSource']='DuckDuckGo';self.rows.append(row)
            except (ValueError,TypeError):pass

def parse_ddg_index(payload,base,platform):
    parser=_PublicIndexCards(base,platform);parser.feed(payload.decode('utf-8','replace'));parser.close()
    if parser.challenge or CHALLENGE.search(' '.join(parser.page_title)):
        raise Unavailable('Independent public index returned a security challenge.')
    return parser.rows

SLIDESHARE_API='https://api.slidesharecdn.com/graphql'
SLIDESHARE_QUERY=("query ($query: String!, $period: Period, $sort: Sort, $first: Int) { search { slideshows(query: $query "
    "period: $period sort: $sort first: $first) { edges { node { ... on Slideshow { type id title canonicalUrl totalSlides user { name } } } } } } }")

def search_site_api(platform,query,check,transport=fetch):
    """Results in the site's own order, from its public search request."""
    post=None
    if platform=='scribd':
        url='https://www.scribd.com/search/query?'+urlencode({'query':query})
        def validator(value):
            p=_safe_https(value)
            if not re.fullmatch(r'(?:[a-z]{2,3}\.|www\.)?scribd\.com',p.hostname) or p.path!='/search/query':raise ValueError('Search redirected.')
            return value
    else:
        url=SLIDESHARE_API
        post=json.dumps({'query':SLIDESHARE_QUERY,'variables':{'query':query,'period':'ANYTIME','sort':'RELEVANT','first':LIMIT}}).encode()
        def validator(value):
            if value!=url:raise ValueError('Search redirected.')
            return value
    payload=transport(url,check,lambda *_:None,max_size=MAX_RESPONSE,accept='application/json',url_validator=validator,post=post)[0]
    try:
        data=json.loads(payload)
        if platform=='scribd':
            found=[(d.get('reader_url'),d.get('title'),d.get('pageCount'),(d.get('author') or {}).get('name') if isinstance(d.get('author'),dict) else None)
                   for d in data['results']['documents']['content']['documents']]
        else:
            nodes=[e['node'] for e in data['data']['search']['slideshows']['edges']]
            found=[(n.get('canonicalUrl'),n.get('title'),n.get('totalSlides'),(n.get('user') or {}).get('name')) for n in nodes if n]
    except (ValueError,KeyError,TypeError,AttributeError) as exc:raise Unavailable('Unexpected search response.') from exc
    rows={}
    for link,title,pages,author in found:
        row=_record(link,title or '',platform,'official')
        if row and row['id'] not in rows:
            if type(pages) is int and pages>0:row['pages']=pages
            if isinstance(author,str) and author.strip():row['author']=' '.join(author.split())[:120]
            rows[row['id']]=row
    return list(rows.values())[:LIMIT]

def _terms(value):
    value=unicodedata.normalize('NFKC',value).casefold()
    value=re.sub(r'[ـً-ٰٟ]','',value).translate(str.maketrans('أإآ','ااا'))
    return set(re.findall(r'[^\W_]+',value,re.UNICODE))

def _rank(rows,query):
    terms=_terms(query);unique={}
    for row in rows:
        match=len(_terms(row['title'])&terms)
        if not match:continue
        score=(match,query.casefold() in row['title'].casefold(),row['provider']=='official')
        if row['id'] not in unique or score>unique[row['id']][0]:unique[row['id']]=(score,row)
    return [r for _,r in sorted(unique.values(),key=lambda v:v[0],reverse=True)[:LIMIT]]

def _one(platform,query,index,transport,renderer,visible_chrome=False,native_renderer=False,api=None):
    official=official_url(platform,query);notes=[];rows=[];official_status='unavailable';index_status='disabled'
    deadline=time.monotonic()+25;browser_status='not-used';index_source=None;index_attempts=[];browser_evidence={}
    def check():
        if time.monotonic()>deadline:raise Interrupted()
    try:
        # The official sites render search results client-side. Use normal
        # browser navigation first, and use simple HTML only if no browser
        # could be started. Never switch methods after an access challenge.
        rendered=None
        if api is not None and platform in ('scribd','slideshare'):
            try:rendered=api(platform,query,check)
            except (Unavailable,TemporaryFailure,ValueError,OSError) as exc:
                notes.append('Site search request failed; using its search page: '+str(exc)[:160])
        if rendered is None and renderer is not None:
            browser_status='attempted'
            def project(links):
                return _rank([r for link in links[:450] if isinstance(link,dict)
                    and (r:=_record(link.get('url'),link.get('title',''),platform,'official'))],query)
            args=(official,lambda u:_official_validator(u,platform,query),project)
            rendered=renderer(*args,visible=visible_chrome,evidence=browser_evidence) if native_renderer else renderer(*args)
        if rendered is None:
            if visible_chrome:
                browser_status='startup-unavailable'
                raise Unavailable('Visible Chrome could not start. No hidden browser or official HTTP fallback was used.')
            if renderer is not None:
                browser_status='startup-unavailable';notes.append('Local browser could not start; tried ordinary public HTML.')
            deadline=time.monotonic()+25
            data,mime,_,final=transport(official,check,lambda *_:None,max_size=MAX_RESPONSE,accept='text/html,application/xhtml+xml',url_validator=lambda u:_official_validator(u,platform,query))
            final=_official_validator(final,platform,query)
            rows=_rank(parse_official(data,final,platform),query)
        else:
            rows=rendered
            if browser_status=='attempted':browser_status='completed'
        official_status='results' if rows else 'no-public-cards'
    except (Unavailable,TemporaryFailure,Interrupted,ValueError,OSError) as exc:
        if browser_status=='attempted':browser_status='navigation-unavailable'
        notes.append('Official catalogue did not return usable public results: '+(str(exc)[:200] or type(exc).__name__))
    if not rows and index:
        # Independent public indexes are used only for public references,
        # never to obtain document bytes or as alternate access to blocked pages.
        for source,make_url,validator,parser,accept in (
                ('Bing',_index_url,_index_validator,lambda data,base:parse_index(data,platform),'application/rss+xml,application/xml,text/xml'),
                ('DuckDuckGo',_ddg_url,_ddg_validator,lambda data,base:parse_ddg_index(data,base,platform),'text/html,application/xhtml+xml')):
            deadline=time.monotonic()+25;expected=make_url(platform,query)
            try:
                data,_,_,final=transport(expected,check,lambda *_:None,max_size=MAX_RESPONSE,accept=accept,url_validator=lambda u:validator(u,expected))
                final=validator(final,expected)
                rows=_rank(parser(data,final),query)
                status='results' if rows else 'no-results'
            except (Unavailable,TemporaryFailure,Interrupted,ValueError,OSError,ET.ParseError) as exc:
                status='unavailable'
                notes.append(source+' public index unavailable: '+str(exc)[:160])
            index_attempts.append({'provider':source,'status':status})
            if rows:
                index_source=source;break
        index_status='results' if rows else 'no-results' if any(a['status']=='no-results' for a in index_attempts) else 'unavailable'
    return {'platform':platform,'officialUrl':official,'officialStatus':official_status,'browserStatus':browser_status,
            'browserMode':'not-used' if browser_status=='not-used' else 'visible-chrome' if visible_chrome else 'background','browserEvidence':browser_evidence,
            'indexStatus':index_status,'indexSource':index_source,'indexAttempts':index_attempts,'indexUrl':_ddg_url(platform,query) if index else None,
            'warnings':notes,'results':rows}

def search_public_content(query,platform='all',index=True,*,transport=fetch,renderer=None,visible_chrome=False,api=None):
    query=search_query(query)
    if platform not in ('all',*SITES) or type(index) is not bool or type(visible_chrome) is not bool:raise ValueError('Choose a valid catalogue and index option.')
    native_renderer=renderer is None and transport is fetch
    if native_renderer:
        from catalogue_cards import render_cards
        renderer=render_cards;api=api or search_site_api
    platforms=list(SITES) if platform=='all' else [platform]
    # One visible Chrome window at a time; the user can observe normal pages.
    if visible_chrome:
        reports=[_one(site,query,index,transport,renderer,True,native_renderer,api) for site in platforms]
    else:
        with ThreadPoolExecutor(max_workers=len(platforms)) as workers:
            reports=list(workers.map(lambda site:_one(site,query,index,transport,renderer,False,native_renderer,api),platforms))
    return {'query':query,'platforms':reports,'total':sum(len(r['results']) for r in reports),'partial':any(r['officialStatus']!='results' for r in reports),'availability':'unverified'}

