"""Public bibliographic discovery. Never uses hidden Scribd viewer endpoints.

Exact, versioned identifiers are stronger than titles. Search-only matches
are suggestions, not permissions to download or claims about uploaded bytes.
"""
from __future__ import annotations
import hashlib, io, json, re, unicodedata, time, threading
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit, unquote
from documents import fetch, checked_url, scribd_host, SCRIBD_PAGE, identify, Unavailable, TemporaryFailure, Interrupted
from pypdf import PdfReader

DOI = re.compile(r'10\.\d{4,9}/[^\s<>"]{1,200}', re.I)
ARXIV = re.compile(r'(\d{4})[.\-](\d{4,5})(v[1-9]\d*)', re.I)
PLOS = re.compile(r'(?:10[.-]1371[./-])?journal[.-](p[a-z]{3})[.-](\d{7})', re.I)
ARXIV_LOCK=threading.Lock()
ARXIV_LAST=[0.0]

class DiscoveryUnavailable(Unavailable):
    def __init__(self,message,candidates=None):
        super().__init__(message);self.candidates=candidates or []

def norm(text):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(text)).casefold() if c.isalnum())

def scribd_parts(url):
    p=urlsplit(checked_url(url))
    if not scribd_host(p.hostname) or not SCRIBD_PAGE.fullmatch(p.path):
        raise ValueError('Use a Scribd document page for official discovery.')
    parts=p.path.strip('/').split('/',2)
    slug=unquote(parts[2]) if len(parts)>2 else ''
    return parts[1],slug

def slug_identity(slug):
    # Only exact filename-shaped identifiers, never a citation in a title/description.
    s=re.sub(r'(?:[.\-]pdf)$','',slug,flags=re.I)
    s=re.sub(r'^arxiv[.:-]','',s,flags=re.I)
    m=ARXIV.fullmatch(s)
    if m:return ('arxiv',m[1]+'.'+m[2]+m[3].lower())
    m=PLOS.fullmatch(s)
    if m:return ('doi','10.1371/journal.'+m[1].lower()+'.'+m[2])
    return None

class Metadata(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.meta={};self.links=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='meta' and a.get('content'):
            key=(a.get('name') or a.get('property') or '').lower()
            self.meta.setdefault(key,[]).append(a['content'][:4096])
        if tag=='link' and (a.get('rel') or '').lower()=='canonical' and a.get('href'):
            self.meta.setdefault('canonical',[]).append(a['href'])
        if tag=='a' and a.get('href'):self.links.append(a['href'])
    def first(self,*keys):
        return next((self.meta[k][0] for k in keys if self.meta.get(k)),'')

def read_html(url,check,transport):
    data,mime,_,final=transport(url,check,lambda *a:None,0)
    if len(data)>5*1024*1024 or mime not in ('text/html','application/xhtml+xml'):
        raise Unavailable('Expected a public bibliographic page.')
    p=Metadata();p.feed(data.decode('utf-8','replace'));p.close()
    return p,final

def read_json(url,check,transport,host):
    data,mime,_,final=transport(url,check,lambda *a:None,0)
    if urlsplit(final).hostname!=host or len(data)>2*1024*1024 or 'json' not in mime:
        raise Unavailable('Official metadata service returned an unexpected response.')
    return json.loads(data)

def public_metadata(url,check,transport):
    try:
        p,final=read_html(url,check,transport)
        if scribd_parts(final)[0]!=scribd_parts(url)[0]:return {}
        canonical=p.first('canonical','og:url')
        if canonical and scribd_parts(urljoin(final,canonical))[0]!=scribd_parts(url)[0]:return {}
        title=p.first('citation_title','dc.title','og:title')
        # Ordinary document-level bibliographic metadata only; not uploader name,
        # preview text, reference list, scripts or embedded page assets.
        doi=p.first('citation_doi','dc.identifier.doi').strip()
        aid=p.first('citation_arxiv_id').removeprefix('arXiv:').strip()
        if re.search(r'captcha|challenge|access denied|just a moment|sign in|log in',title,re.I):return {}
        return {'title':re.sub(r'\s*\|\s*(?:PDF|Scribd).*$','',title,flags=re.I).strip(),
                'author':p.first('citation_author','dc.creator'), 'publicationTitle':bool(p.first('citation_title','dc.title')),
                'identity':('doi',doi.lower()) if DOI.fullmatch(doi) else ('arxiv',aid) if ARXIV.fullmatch(aid) else None}
    except Interrupted:raise
    except (Unavailable,TemporaryFailure,ValueError,UnicodeError):return {}

def crossref(title,check,transport):
    q=urlencode({'query.title':title[:220],'rows':5,'select':'DOI,title,author,publisher,URL'})
    obj=read_json('https://api.crossref.org/works?'+q,check,transport,'api.crossref.org')
    results=[]
    for x in obj.get('message',{}).get('items',[]):
        t=(x.get('title') or [''])[0];doi=x.get('DOI','')
        if not DOI.fullmatch(doi) or not t:continue
        authors=x.get('author') or [];author=' '.join(str(authors[0].get(k,'')) for k in ('given','family')).strip() if authors else ''
        results.append({'title':t[:350],'author':author[:160],'publisher':str(x.get('publisher',''))[:160],
                        'identifier':doi,'url':'https://doi.org/'+doi,'provider':'Crossref',
                        'exactTitle':norm(t)==norm(title)})
    return results

def loc_candidates(title,check,transport):
    q=urlencode({'q':title[:220],'fo':'json','at':'results','c':5})
    obj=read_json('https://www.loc.gov/search/?'+q,check,transport,'www.loc.gov')
    out=[]
    for x in obj.get('results',[]):
        t=str(x.get('title',''));url=x.get('id','')
        if t and isinstance(url,str) and url.startswith(('https://www.loc.gov/item/','https://loc.gov/item/')):
            out.append({'title':t[:350],'author':'','publisher':'Library of Congress','identifier':'',
                        'url':url,'provider':'Library of Congress','exactTitle':norm(t)==norm(title)})
    return out

def search_title(title,check,transport):
    out=[];outages=0
    for provider in (crossref,loc_candidates):
        check()
        try:out.extend(provider(title,check,transport))
        except Interrupted:raise
        except (Unavailable,TemporaryFailure,ValueError,TypeError,KeyError):outages+=1
    return sorted(out,key=lambda x:not x['exactTitle'])[:6],outages

def arxiv_record(ident,check,transport):
    # Respect arXiv's published serial request spacing when resolving records.
    with ARXIV_LOCK:
        while time.monotonic()-ARXIV_LAST[0]<3:
            check();time.sleep(.1)
        check();ARXIV_LAST[0]=time.monotonic()
        page='https://arxiv.org/abs/'+ident
        p,final=read_html(page,check,transport)
    if urlsplit(final).hostname!='arxiv.org' or urlsplit(final).path!='/abs/'+ident:
        raise Unavailable('arXiv record version could not be confirmed.')
    title=p.first('citation_title');author=p.first('citation_author')
    links=[p.first('citation_pdf_url'),*p.links]
    pdf=next((urljoin(final,l) for l in links if l and urlsplit(urljoin(final,l)).hostname=='arxiv.org' and urlsplit(urljoin(final,l)).scheme=='https' and urlsplit(urljoin(final,l)).path.rstrip('/')=='/pdf/'+ident),'')
    if not title or not author or not pdf:raise Unavailable('arXiv did not disclose exact-version PDF metadata.')
    return {'title':title,'author':author,'publisher':'arXiv','url':pdf,'recordUrl':final,'identifier':ident,'provider':'arXiv'}

def plos_record(ident,check,transport):
    # DOI resolution is a published persistent resolver; the PDF comes from
    # the resulting publisher's own citation metadata, not a guessed file endpoint.
    p,final=read_html('https://doi.org/'+ident,check,transport)
    title=p.first('citation_title');author=p.first('citation_author')
    declared=p.first('citation_doi').lower();pdf=urljoin(final,p.first('citation_pdf_url'))
    if (urlsplit(final).hostname!='journals.plos.org' or declared!=ident.lower() or not title or not author or
        urlsplit(pdf).hostname!='journals.plos.org' or urlsplit(pdf).scheme!='https' or '/article/file' not in urlsplit(pdf).path):
        raise Unavailable('PLOS did not disclose matching publisher PDF metadata.')
    return {'title':title,'author':author,'publisher':'PLOS','url':pdf,'recordUrl':final,'identifier':ident,'provider':'PLOS'}

def epmc_record(ident,check,transport):
    q=urlencode({'query':'DOI:"'+ident+'" AND OPEN_ACCESS:Y','format':'json','resultType':'core','pageSize':5})
    obj=read_json('https://www.ebi.ac.uk/europepmc/webservices/rest/search?'+q,check,transport,'www.ebi.ac.uk')
    records=[x for x in obj.get('resultList',{}).get('result',[]) if str(x.get('doi','')).lower()==ident.lower() and x.get('isOpenAccess')=='Y' and x.get('pmcid')]
    if len(records)!=1:raise Unavailable('No unique Europe PMC open-access record for this DOI.')
    x=records[0];authors=x.get('authorList',{}).get('author',[]);author=authors[0].get('fullName','') if authors else ''
    title=x.get('title','');pmcid=x.get('pmcid','')
    links=x.get('fullTextUrlList',{}).get('fullTextUrl',[])
    pdf=next((l.get('url','') for l in links if l.get('availabilityCode')=='OA' and str(l.get('documentStyle','')).lower()=='pdf' and urlsplit(l.get('url','')).scheme=='https' and urlsplit(l.get('url','')).hostname in {'europepmc.org','www.ebi.ac.uk','pmc.ncbi.nlm.nih.gov','www.ncbi.nlm.nih.gov'}),'')
    if not pdf or not title or not author:raise Unavailable('Europe PMC did not disclose an open PDF for this record.')
    return {'title':title,'author':author,'publisher':'Europe PMC','url':pdf,'recordUrl':'https://europepmc.org/articles/'+pmcid,'identifier':ident,'provider':'Europe PMC'}

def verify_pdf(data,mime,filename,final,record,check):
    if mime!='application/pdf' or identify(data,mime,filename or final)!='pdf':
        raise Unavailable('Official source did not return a PDF.')
    if urlsplit(final).scheme!='https' or urlsplit(final).hostname!=urlsplit(record['url']).hostname:
        raise Unavailable('PDF redirected outside the official source.')
    if record['provider']=='arXiv' and urlsplit(final).path.rstrip('/')!='/pdf/'+record['identifier']:
        raise Unavailable('PDF redirected to a different arXiv version.')
    reader=PdfReader(io.BytesIO(data));pages=len(reader.pages)
    text=''
    for page in reader.pages[:min(3,pages)]:
        check();text+=page.extract_text() or ''
    normalized=norm(text);title=norm(record['title']);author=norm(record['author'])
    # Require exact identifier, title and first author in the downloaded document.
    # Europe PMC commonly stores names surname-first; allow reordered author tokens.
    tokens=[norm(t) for t in re.findall(r"[\wÀ-ž]+",record['author']) if len(norm(t))>1]
    author_match=bool(author and author in normalized) or bool(len(tokens)>=2 and all(t in normalized for t in tokens))
    if not title or title not in normalized or norm(record['identifier']) not in normalized or not author_match:
        raise Unavailable('PDF identity check failed (identifier, title, or author).')
    return pages,hashlib.sha256(data).hexdigest()

def discover(original,check,progress,rate=0,transport=fetch,confirmation=None):
    ident,slug=scribd_parts(original);metadata=public_metadata(original,check,transport);hint=slug_identity(slug)
    explicit=metadata.get('identity')
    if explicit and hint and explicit!=hint:
        raise DiscoveryUnavailable('Conflicting document identifiers. No files saved.')
    identity=explicit or hint
    basis='public_document_metadata' if explicit else 'identifier_from_link'
    candidates=[]
    if confirmation:
        chosen=(confirmation['kind'],confirmation['identifier'])
        if explicit and explicit!=chosen or hint and hint!=chosen:
            raise DiscoveryUnavailable('Confirmed identifier disagrees with original metadata or link. No files saved.')
        identity=chosen;basis='user_confirmed_publication'
    if not identity:
        title=metadata.get('title') or re.sub(r'[-_]+',' ',slug).strip()
        if len(title)<8 or len(title)>350:raise DiscoveryUnavailable('Insufficient document identity for automatic search. No files saved.')
        candidates,outages=search_title(title,check,transport)
        # Only metadata explicitly attributed to the original document can
        # authorize title+author resolution. URL slug alone is just a query.
        author=metadata.get('author','')
        exact=[c for c in candidates if c.get('identifier') and DOI.fullmatch(c['identifier']) and c['exactTitle'] and author and norm(c['author'])==norm(author)]
        if len(exact)==1:
            identity=('doi',exact[0]['identifier'].lower());basis='public_title_author'
        else:
            msg='Search completed; document identity not confirmed. No files saved.' if not outages else 'Search incomplete or identity not confirmed. No files saved.'
            for c in candidates:
                c['canConfirm']=bool(c.get('exactTitle') and DOI.fullmatch(c.get('identifier','')))
                c['kind']='doi'
            raise DiscoveryUnavailable(msg,candidates)
    kind,value=identity
    check()
    if kind=='arxiv':record=arxiv_record(value,check,transport)
    elif value.startswith('10.1371/journal.'):record=plos_record(value,check,transport)
    else:record=epmc_record(value,check,transport)
    # If the original had publication-level citation title/author, cross-check it.
    if metadata.get('author') and norm(metadata['author'])!=norm(record['author']):
        raise DiscoveryUnavailable('Original metadata author disagrees with the official record. No files saved.',candidates)
    if metadata.get('title') and (metadata.get('publicationTitle') or metadata.get('author')) and norm(metadata['title'])!=norm(record['title']):
        raise DiscoveryUnavailable('Original metadata title disagrees with the official record. No files saved.',candidates)
    if confirmation and norm(confirmation['title'])!=norm(record['title']):
        raise DiscoveryUnavailable('Confirmed record title changed. No files saved.')
    if basis=='identifier_from_link':
        if metadata.get('publicationTitle') and metadata.get('author') and norm(metadata['title'])==norm(record['title']):
            basis='public_title_author'
        else:
            suggestion=dict(record,url=record['recordUrl'],kind=kind,canConfirm=True,exactTitle=False)
            raise DiscoveryUnavailable('Identifier from the link is unconfirmed. Review the official record before downloading.',[suggestion])
    data,mime,filename,final=transport(record['url'],check,progress,rate)
    pages,sha=verify_pdf(data,mime,filename,final,record,check)
    spec=dict(record,id=ident,scribdUrl=original,originalPages=None,pages=pages,sha256=sha,url=final,
              matchScope='publication_identity_not_uploaded_bytes',identityBasis=basis,exactScribdFile=False)
    return data,'pdf',record['title']+' - Official edition',spec
