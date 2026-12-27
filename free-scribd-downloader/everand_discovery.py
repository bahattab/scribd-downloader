"""Resolve public Everand podcast catalogue metadata to public publisher RSS.

Only ordinary catalogue pages, explicit RSS links and Apple's public Search API
are used. Player URLs, embedded state/private APIs and media URLs in HTML are
never opened. The source URL's descriptive slug is not evidence of identity.
"""
from __future__ import annotations
from datetime import date, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import json
import re
import unicodedata
from urllib.parse import urlencode, urljoin, urlsplit, unquote
from documents import checked_url, Unavailable, TemporaryFailure

EVERAND_HOSTS={'everand.com','www.everand.com'}
ROUTE=re.compile(r'/(podcast-show|podcast|listen/podcast)/([0-9]+)(?:/[^/]+)?/?')
RSS_TYPE={'application/rss+xml','application/rdf+xml'}
DATE_TEXT=re.compile(r'\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+\d{1,2},?\s+\d{4}\b',re.I)

class MetadataUnavailable(Unavailable):
    """No usable public metadata; never means that conflicting evidence is safe."""

def normal(value):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',str(value)).casefold()))

def route(value):
    try:
        u=urlsplit(checked_url(value))
        m=ROUTE.fullmatch(u.path)
        if u.hostname in EVERAND_HOSTS and m:
            return ('show' if m[1]=='podcast-show' else 'episode',m[2])
    except (ValueError,TypeError):
        pass
    return None

def public_catalogue_url(value):
    u=urlsplit(checked_url(value))
    if route(value) is None:raise ValueError('Use an ordinary public Everand podcast catalogue page.')
    path=u.path.replace('/listen/podcast/','/podcast/',1) if u.path.startswith('/listen/podcast/') else u.path
    return u._replace(path=path,query='',fragment='').geturl()

def parsed_date(text):
    text=str(text or '').strip()
    for parse in (lambda x:parsedate_to_datetime(x).date(),lambda x:date.fromisoformat(x[:10]),
                  lambda x:datetime.strptime(x.replace(',',''),'%b %d %Y').date(),
                  lambda x:datetime.strptime(x.replace(',',''),'%B %d %Y').date()):
        try:return parse(text).isoformat()
        except (TypeError,ValueError,OverflowError,AttributeError):pass
    return None

def visible_dates(text):
    return {d for match in DATE_TEXT.finditer(text) if (d:=parsed_date(match[0]))}

class CatalogueHTML(HTMLParser):
    VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
    HIDDEN={'script','style','template','noscript','iframe','svg','object','head'}
    def __init__(self,base):
        super().__init__(convert_charrefs=True)
        self.base=base;self.frames=[];self.h1=[];self.identity=[];self.og_titles=[];self.description=[]
        self.authors=[];self.series=[];self.generic_series=[];self.samples={};self.rss=[];self.dates=set()
    def absolute(self,value):
        try:return checked_url(urljoin(self.base,value))
        except (ValueError,TypeError):return ''
    def handle_starttag(self,tag,attrs):
        a=dict(attrs);name=(a.get('property') or a.get('name') or '').lower()
        rel=(a.get('rel') or '').lower().split();mime=(a.get('type') or '').lower().split(';')[0]
        # Only standard, intentionally published page metadata is read.
        if tag=='meta':
            value=(a.get('content') or '').strip()
            if name=='og:url' and value:self.identity.append(self.absolute(value))
            elif name=='og:title' and value:self.og_titles.append(value[:1000])
            elif name in {'description','og:description'} and value:self.description.append(value[:10000])
            elif name in {'author','article:author'} and value:self.authors.append(value[:200])
        if tag=='link':
            if 'canonical' in rel:self.identity.append(self.absolute(a.get('href','')))
            if 'alternate' in rel and mime in RSS_TYPE:self.rss.append(self.absolute(a.get('href','')))
        if tag in self.VOID:return
        hidden=(any(f['hidden'] for f in self.frames[-1:]) or tag in self.HIDDEN or
                'hidden' in a or 'inert' in a or a.get('aria-hidden')=='true' or
                bool(re.search(r'display\s*:\s*none|visibility\s*:\s*hidden',a.get('style') or '',re.I)))
        marker=a.get('data-e2e','')
        capture=not hidden and (tag in {'h1','h3','a','time'} or marker in {
            'content-preview-list-item','content-preview-metadata-release-date','podcast-episode-title'})
        self.frames.append({'tag':tag,'a':a,'hidden':hidden,'text':[] if capture else None,
                            'episodes':[] if marker=='content-preview-list-item' or tag=='li' else None})
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.VOID:self.handle_endtag(tag)
    def handle_data(self,text):
        if not self.frames or self.frames[-1]['hidden']:return
        for f in self.frames:
            if f['text'] is not None and len(f['text'])<5000:f['text'].append(text)
    def handle_endtag(self,tag):
        idx=next((i for i in range(len(self.frames)-1,-1,-1) if self.frames[i]['tag']==tag),None)
        if idx is None:return
        while len(self.frames)>idx:self.finish(self.frames.pop())
    def finish(self,f):
        if f['hidden']:return
        a,tag=f['a'],f['tag'];marker=a.get('data-e2e','')
        text=' '.join(''.join(f['text'] or []).split())[:10000]
        if tag=='h1' and text:self.h1.append(text[:500])
        if marker=='content-preview-metadata-release-date':self.dates.update(visible_dates(text))
        if tag=='time' and a.get('datetime'):
            if (d:=parsed_date(a['datetime'])):self.dates.add(d)
        if (tag=='h3' or marker=='podcast-episode-title') and text:
            anchor=next((x for x in reversed(self.frames) if x['tag']=='a'),None)
            target=route(self.absolute(anchor['a'].get('href',''))) if anchor else None
            if target and target[0]=='episode':
                item=(target[1],text[:500])
                row=next((x for x in reversed(self.frames) if x['episodes'] is not None),None)
                if row is not None:row['episodes'].append(item)
                else:self.add_sample(item,None)
        if f['episodes']:
            dates=visible_dates(' '.join(f['text'] or []));day=next(iter(dates)) if len(dates)==1 else None
            for item in f['episodes']:self.add_sample(item,day)
        if tag=='a':
            u=self.absolute(a.get('href',''));target=route(u)
            if target and target[0]=='show':
                if marker=='podcasts-header-series-link':
                    self.series.append((u,text))
                elif marker=='view-podcast-show-cta' or normal(text)=='view podcast show':
                    self.generic_series.append((u,''))
            if ((a.get('type') or '').lower().split(';')[0] in RSS_TYPE or
                normal(text) in {'rss','rss feed','podcast rss','podcast rss feed','subscribe via rss'}):
                self.rss.append(u)
    def add_sample(self,item,day):
        id,title=item
        old=self.samples.get(id)
        if old and normal(old['title'])!=normal(title):
            raise Unavailable('Conflicting public Everand episode labels.')
        if old and old['date'] and day and old['date']!=day:
            raise Unavailable('Conflicting public Everand episode dates.')
        self.samples[id]={'title':title,'date':day or (old or {}).get('date')}
    def result(self,expected):
        if any(route(i)!=expected for i in self.identity):
            raise Unavailable('Everand canonical metadata does not match the requested numeric catalogue ID.')
        if not self.identity or not self.h1:raise MetadataUnavailable('Everand did not publish identifiable public catalogue metadata.')
        names={normal(x):x for x in self.h1}
        if len(names)!=1:raise Unavailable('Conflicting public Everand catalogue titles.')
        title=next(iter(names.values()))
        # Primary visible H1 is independently corroborated by Open Graph title.
        # Some episode pages append descriptions to secondary OG tags.
        if not self.og_titles:raise MetadataUnavailable('Everand did not publish corroborating Open Graph metadata.')
        if not any(normal(t)==normal(title) or t.startswith(title+' | ') or
            t.startswith(title+' - Podcast | ') for t in self.og_titles):
            raise Unavailable('Everand Open Graph and visible title do not agree.')
        if len(self.dates)>1 and expected[0]=='episode':
            raise Unavailable('Conflicting public Everand release dates.')
        series=self.series or self.generic_series
        if series and len({route(u) for u,_ in series})!=1:
            raise Unavailable('The Everand episode has ambiguous parent podcast links.')
        return {'title':title,'url':self.base,'samples':list(self.samples.values()),'samplesById':self.samples,
                'rss':[x for x in dict.fromkeys(self.rss) if x], 'description':' '.join(self.description),
                'authors':self.authors,'series':series[0] if series else None,
                'date':next(iter(self.dates)) if len(self.dates)==1 else None}

def catalogue(value,transport):
    expected=route(value)
    if expected is None:raise ValueError('Use a public Everand podcast-show or podcast URL.')
    start=public_catalogue_url(value)
    redirect_conflict=False
    def validate(v):
        nonlocal redirect_conflict
        # Normalize input player reference, but reject redirects to a player URL.
        if route(v)!=expected or urlsplit(v).path.startswith('/listen/'):
            redirect_conflict=True
            raise ValueError('Everand redirected outside the requested public catalogue page.')
        return public_catalogue_url(v)
    try:
        payload,mime,_,final=transport(start,lambda:None,lambda *a:None,max_size=5*1024*1024,
                                        accept='text/html,application/xhtml+xml',url_validator=validate)
    except (Unavailable,TemporaryFailure) as ex:
        if redirect_conflict:raise Unavailable('Everand redirected away from the requested public catalogue ID.') from ex
        raise MetadataUnavailable(str(ex)) from ex
    final=validate(final)
    if mime not in {'text/html','application/xhtml+xml'}:
        raise MetadataUnavailable('Everand did not return a public catalogue HTML page.')
    parser=CatalogueHTML(final)
    parser.feed(payload.decode('utf-8','replace'));parser.close()
    return parser.result(expected)

def publisher_agrees(a,b):
    # Require exact normalized identity; exact title+episode overlap alone must
    # not silently swap a publisher. Ignore punctuation only, not words.
    na,nb=normal(a),normal(b)
    return bool(na and nb and na==nb)

def publisher_in_page(publisher,show):
    name=normal(publisher)
    if not name:return False
    if any(publisher_agrees(name,a) for a in show['authors']):return True
    return len(name.split())>=2 and ' '+name+' ' in ' '+normal(show['description'])+' '

def apple_rows(title,transport,entity='podcast',limit=50):
    if type(limit) is not int or not 1<=limit<=200:raise ValueError('Directory limit must be 1–200.')
    query='https://itunes.apple.com/search?'+urlencode({'term':title,'media':'podcast','entity':entity,'limit':limit})
    def validate_directory(v):
        u=urlsplit(checked_url(v))
        if u.hostname!='itunes.apple.com' or u.path!='/search':raise ValueError('Unexpected podcast directory redirect.')
        return u.geturl()
    data,_,_,final=transport(query,lambda:None,lambda *a:None,max_size=8*1024*1024,
                             accept='application/json,text/javascript',url_validator=validate_directory)
    validate_directory(final)
    try:rows=json.loads(data).get('results',[])
    except (ValueError,AttributeError,TypeError) as ex:raise Unavailable('Podcast directory response was not valid JSON.') from ex
    if not isinstance(rows,list):raise Unavailable('Podcast directory response was not valid JSON.')
    return rows[:limit]

def apple_candidates(title,transport,validate_feed):
    found={}
    for row in apple_rows(title,transport):
        if not isinstance(row,dict) or normal(row.get('collectionName',''))!=normal(title):continue
        artist=row.get('artistName','')
        if not isinstance(artist,str) or not artist.strip():continue
        try:url=validate_feed(row.get('feedUrl',''))
        except (ValueError,TypeError):continue
        genres=row.get('genres',[])
        if isinstance(genres,list) and any(normal(g)=='music' for g in genres):
            continue
        if normal(row.get('primaryGenreName',''))=='music':continue
        if url in found and not publisher_agrees(found[url],artist):
            raise Unavailable('Podcast directory publishers disagree for the same feed.')
        found[url]=artist[:250]
    if len(found)>8:raise Unavailable('Too many exact podcast catalogue matches; identity is ambiguous.')
    return found

def matches_sample(sample,episode):
    return normal(episode['title'])==normal(sample['title']) and (
        not sample['date'] or parsed_date(episode['date'])==sample['date'])

def discover(value,transport,validate_feed,read_feed):
    """Return one corroborated feed and, for an episode, only the matched item."""
    requested=route(value)
    page=catalogue(value,transport);episode=None;show=page
    if requested[0]=='episode':
        episode=page
        if not page['series']:raise Unavailable('No public parent podcast link was published for this Everand episode.')
        link,label=page['series'];show=catalogue(link,transport)
        if label and normal(label)!=normal(show['title']):
            raise Unavailable('Everand parent podcast link label does not match its public page title.')
        sample=show['samplesById'].get(requested[1])
        if sample:
            if normal(sample['title'])!=normal(episode['title']) or (sample['date'] and episode['date'] and sample['date']!=episode['date']):
                raise Unavailable('Everand episode metadata disagrees with the parent catalogue entry.')
            episode={**episode,'date':episode['date'] or sample['date']}
        if not episode['date']:
            raise Unavailable('Everand did not publish the requested episode release date; a title-only match is not downloaded.')
    direct={}
    for candidate in show['rss']:
        try:direct[validate_feed(candidate)]=None
        except ValueError:continue
    try:directory=apple_candidates(show['title'],transport,validate_feed)
    except (TemporaryFailure,Unavailable,ValueError):
        if not direct:raise
        directory={}
    candidates={**direct,**directory}
    if not candidates:raise Unavailable('No exact public podcast directory title and HTTPS RSS link were found.')
    if len(candidates)>8:raise Unavailable('Too many public RSS candidates; identity is ambiguous.')
    verified={}
    for url,artist in candidates.items():
        try:
            feed=read_feed(url,transport)
        except (Unavailable,TemporaryFailure,ValueError):continue
        if normal(feed['title'])!=normal(show['title']) or not feed['publisher']:continue
        if artist and not publisher_agrees(artist,feed['publisher']):continue
        if show['authors'] and not any(publisher_agrees(a,feed['publisher']) for a in show['authors']):continue
        matched={normal(s['title']) for s in show['samples'] if any(matches_sample(s,ep) for ep in feed['episodes'])}
        # Two distinct matching catalogue episode titles/dates prove the link
        # even when the show page does not publish the publisher's business name.
        publisher_match=publisher_in_page(feed['publisher'],show)
        if len(matched)<2 and not (publisher_match and (matched or url in direct)):
            continue
        if len(matched)<2 and not matched and not (url in direct and publisher_match):
            continue
        chosen=feed['episodes']
        if episode:
            chosen=[ep for ep in chosen if matches_sample({'title':episode['title'],'date':episode['date']},ep)]
            if len(chosen)!=1:continue
        method='everand-public-metadata+apple-directory+rss' if artist else 'everand-public-metadata+declared-rss'
        note='Matched public Everand catalogue title and publisher RSS; '+str(len(matched))+' distinct catalogue episode title/date matches.'
        if episode:
            note+=(' Exact episode title and published date match.' if episode['date'] else
                   ' Exact unique episode title match; release date was not published by Everand.')
        verified[feed['feed']]={**feed,'source':value,'episodes':chosen,'discoveryMethod':method,
            'mappingNote':note,'matchedEpisodeSamples':len(matched),'showSource':show['url'],
            'directoryPublisher':artist or '', 'episodeDateVerified':bool(episode and episode['date']),
            'episodeSource':episode['url'] if episode else ''}
    if len(verified)!=1:
        raise Unavailable('No unique corroborated public publisher RSS and requested episode were found. Unverified matches are not downloaded.')
    result=next(iter(verified.values()))
    return result

def url_title_hint(value):
    """User-provided URL slug is a search hint, NEVER an identity proof."""
    if route(value) is None:raise ValueError('Use a public Everand catalogue URL.')
    path=urlsplit(value).path
    m=ROUTE.fullmatch(path)
    rest=path[m.end(2):].strip('/') if m else ''
    hint=normal(unquote(rest))
    if not hint or len(hint)>500 or not re.search(r'\D',hint):
        raise Unavailable('Everand public metadata is unavailable and the URL has no searchable title hint.')
    return hint

def episode_directory_candidates(hint,transport,validate_feed):
    # Public episode search works without credentials. A long Everand URL slug
    # can include part of the description after the title. Search bounded full/
    # leading phrases, but accept only exact normalized title or a >=4-word
    # title at the start of the complete slug. Nothing establishes Everand ID.
    words=hint.split()
    if len(words)<4:raise Unavailable('The episode URL title hint is too short to propose a unique match.')
    limits=(5,8,16) if len(words)>12 else (len(words),8,5)
    phrases=list(dict.fromkeys(' '.join(words[:n]) for n in limits))
    found={}
    for phrase in phrases:
        for row in apple_rows(phrase,transport,entity='podcastEpisode'):
            if not isinstance(row,dict) or row.get('wrapperType')!='podcastEpisode':continue
            title=row.get('trackName','');show=row.get('collectionName','');day=parsed_date(row.get('releaseDate',''))
            if not isinstance(title,str) or not isinstance(show,str) or not day or not normal(show):continue
            name=normal(title)
            if len(name.split())<4 or not (hint==name or hint.startswith(name+' ')):continue
            try:feed=validate_feed(row.get('feedUrl',''))
            except (ValueError,TypeError):continue
            key=(normal(show),name,day,feed)
            found[key]={'title':title,'show':show,'date':day,'feed':feed}
        # Each public query can return up to 50 results. Stop on any matching
        # candidates: this is an expressly unconfirmed recommendation, not a
        # proof of identity. If several matches are returned, do not select one.
        if found:break
    if len(found)!=1:
        raise Unavailable('No unique dated public directory episode matches this URL title hint.')
    return next(iter(found.values()))

def discover_directory_candidate(value,transport,validate_feed,read_feed):
    """Offer an unconfirmed candidate after missing public Everand metadata.

    This result must be gated by an independent, explicit user confirmation at
    the queue boundary. Neither directory title matching nor RSS identity proves
    that the numeric Everand ID refers to the candidate.
    """
    requested=route(value)
    hint=url_title_hint(value)
    episode=None
    if requested[0]=='episode':
        episode=episode_directory_candidates(hint,transport,validate_feed)
        requested_show=episode['show']
        candidates=apple_candidates(requested_show,transport,validate_feed)
        # Episode search lacks publisher in some records; correlate the same
        # public feed with the show's directory publisher before reading RSS.
        if episode['feed'] not in candidates:
            raise Unavailable('The directory episode feed has no matching public show directory publisher.')
        candidates={episode['feed']:candidates[episode['feed']]}
    else:
        requested_show=hint
        candidates=apple_candidates(hint,transport,validate_feed)
    if len(candidates)!=1:
        raise Unavailable('The URL title hint did not identify exactly one public publisher directory feed.')
    url,artist=next(iter(candidates.items()))
    result=read_feed(url,transport)
    if normal(result['title'])!=normal(requested_show) or not publisher_agrees(artist,result['publisher']):
        raise Unavailable('The proposed directory feed title or publisher does not agree with the RSS.')
    episodes=result['episodes']
    if episode:
        episodes=[ep for ep in episodes if matches_sample(episode,ep)]
        if len(episodes)!=1:
            raise Unavailable('The proposed directory episode does not match exactly one public RSS title and release date.')
    return {**result,'source':value,'episodes':episodes,'discoveryMethod':'directory-title-unconfirmed',
        'mappingNote':('Everand public catalogue identity was unavailable. This is a title-hint candidate from the public podcast directory; '
                       'RSS title and publisher match'+('; exact episode title and release date match the directory' if episode else '')+
                       '. The numeric Everand ID is NOT verified. Explicitly confirm the candidate identity before downloading.'),
        'identityConfirmationRequired':True,'matchedEpisodeSamples':0,'directoryPublisher':artist,
        'showSource':'','episodeDateVerified':False,'directoryEpisodeDateVerified':bool(episode)}
