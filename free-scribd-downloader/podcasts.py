"""Public, explicitly published podcast RSS and MP3 enclosures only.

No Everand player, account, hidden endpoint, cookies, subscription, or DRM access.
"""
from __future__ import annotations
import hashlib, io, re, unicodedata
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from documents import checked_url, fetch, Unavailable, TemporaryFailure
from everand_discovery import discover, discover_directory_candidate, MetadataUnavailable
MAX_AUDIO_BYTES=150*1024*1024
MAX_FEED_BYTES=20*1024*1024
TED_FEED='https://feeds.acast.com/public/shows/ttd'
TED_SHOW='TED Talks Daily'
TED_SUNDAY='Sunday Pick: How to care for the people who take care of us (w/ Ai-jen Poo)'
ITUNES='{http://www.itunes.com/dtds/podcast-1.0.dtd}'
# Deliberately conservative metadata-only screen; titles and categories cannot
# certify that a recording contains no music. User authorization is required.
MUSIC_TITLE=re.compile(r"\b(?:music|musical|songs?|orchestra|concerts?|symphon(?:y|ies)|opera|jazz|instrumental|remix|dj set|live set|karaoke|playlist|guitar|piano|soundtrack|album|beats)\b",re.I)

def music_category(node):
    categories=list(node.findall('category'))
    for category in node.findall(ITUNES+'category'):
        categories.extend(category.iter(ITUNES+'category'))
    return any(norm(c.attrib.get('text') or c.text or '').split(' ')[:1]==['music'] for c in categories)


def norm(v):
    return ' '.join(re.findall(r'\w+',unicodedata.normalize('NFKC',v).casefold()))

def public_podcast_url(value):
    url=checked_url(value);host=urlsplit(url).hostname
    if any(host==domain or host.endswith('.'+domain) for domain in ('everand.com','scribd.com','slideshare.net')):
        raise ValueError('Use an official public podcast feed or enclosure, not a reading platform endpoint.')
    return url

def resolve_feed(value):
    url=checked_url(value);p=urlsplit(url)
    if p.hostname in {'everand.com','www.everand.com'}:
        show=re.fullmatch(r'/podcast-show/([0-9]+)(?:/[^/]+)?/?',p.path)
        ep=re.fullmatch(r'/(?:listen/)?podcast/([0-9]+)(?:/[^/]+)?/?',p.path)
        if show and show[1]=='414106971':return url,TED_FEED,False,True
        if ep and ep[1]=='731670963':return url,TED_FEED,True,True
        raise Unavailable('No verified public publisher feed is mapped to this Everand link. Paste its official podcast RSS URL.')
    return url,public_podcast_url(url),False,False

def parse_rss(data):
    if len(data)>MAX_FEED_BYTES or re.search(br'<!\s*(?:DOCTYPE|ENTITY)',data,re.I) or b'\x00' in data:
        raise Unavailable('Unsupported or unsafe RSS document.')
    try:root=ET.fromstring(data)
    except ET.ParseError as exc:raise Unavailable('The source is not valid RSS.') from exc
    channel=root.find('channel') if root.tag=='rss' else None
    if channel is None:raise Unavailable('Use an official RSS 2.0 podcast feed.')
    title=(channel.findtext('title') or '').strip()[:250]
    publisher=(channel.findtext(ITUNES+'author') or channel.findtext('managingEditor') or '').strip()[:250]
    if not title:raise Unavailable('RSS has no podcast title.')
    if music_category(channel):raise Unavailable('Public RSS identifies this show as music; spoken-word podcasts only.')
    seen=set();episodes=[]
    items=channel.findall('item')
    if len(items)>10000:raise Unavailable('RSS exceeds the 10,000-item safety limit; no partial archive is presented as complete.')
    for item in items:
        name=(item.findtext('title') or '').strip()[:500]
        guid=(item.findtext('guid') or '').strip()[:500]
        if not name:continue
        for enc in item.findall('enclosure'):
            if enc.get('type','').lower().split(';')[0] not in {'audio/mpeg','audio/mp3'}:continue
            try:
                url=public_podcast_url(enc.get('url',''))
                size=int(enc.get('length') or 0)
                if size<0 or size>MAX_AUDIO_BYTES:continue
            except ValueError:continue
            identity=guid or url
            if identity in seen or url in seen:break
            seen.update((identity,url))
            episodes.append({'title':name,'guid':identity,'url':url,'length':size,
                            'date':(item.findtext('pubDate') or '').strip()[:100],
                            'bulkEligible':not (music_category(item) or MUSIC_TITLE.search(name))})
            break
    return title,publisher,episodes

def read_feed(feed,transport=fetch):
    data,mime,_,final=transport(feed,lambda:None,lambda *a:None,max_size=MAX_FEED_BYTES,accept='application/rss+xml,application/xml,text/xml',url_validator=public_podcast_url)
    final=public_podcast_url(final)
    title,publisher,episodes=parse_rss(data)
    if not episodes:raise Unavailable('No publicly declared MP3 enclosures are available in this feed.')
    return {'feed':final,'title':title,'publisher':publisher,'episodes':episodes}

def list_feed(value,transport=fetch):
    url=checked_url(value)
    if urlsplit(url).hostname in {'everand.com','www.everand.com'}:
        try:
            return discover(url,transport,public_podcast_url,read_feed)
        except MetadataUnavailable:
            # Prior independent TED mapping is retained only when the public
            # Everand catalogue did not provide usable metadata. Never trust
            # arbitrary descriptive slugs or fall back after identity conflict.
            try:source,feed,single,known=resolve_feed(url)
            except Unavailable:
                return discover_directory_candidate(url,transport,public_podcast_url,read_feed)
    else:
        source,feed,single,known=resolve_feed(url)
    result=read_feed(feed,transport)
    title,publisher,episodes,final=(result[k] for k in ('title','publisher','episodes','feed'))
    if known and (norm(title)!=norm(TED_SHOW) or norm(publisher) not in {'ted','ted talks','ted talks daily'}):
        raise Unavailable('Publisher feed identity does not match TED Talks Daily.')
    if single:
        # External metadata corroborates the episode title/date, not the Everand numeric
        # identifier. Require the exact public RSS title and publication date.
        from email.utils import parsedate_to_datetime
        def matches(ep):
            try:return norm(ep['title'])==norm(TED_SUNDAY) and parsedate_to_datetime(ep['date']).date().isoformat()=='2024-05-12'
            except (TypeError,ValueError,OverflowError):return False
        episodes=[ep for ep in episodes if matches(ep)]
        if len(episodes)!=1:
            raise Unavailable('The requested May 12, 2024 Sunday Pick is not identifiable in this public RSS feed. No substitute will be downloaded.')
    if not episodes:raise Unavailable('No publicly declared MP3 enclosures are available in this feed.')
    return {'source':source,'feed':final,'title':title,'publisher':publisher,'episodes':episodes,
            'mappingNote':'Everand episode ID not independently verified; exact public title/date required.' if single else
                          ('Previously corroborated TED publisher feed; public Everand catalogue metadata was unavailable.' if known else ''),
            'discoveryMethod':'verified-ted-fallback' if known else 'direct-rss'}

def acquire_episode(spec,check,progress,rate=0,transport=fetch):
    from tinytag import TinyTag
    data,mime,_,final=transport(spec['url'],check,progress,rate,max_size=MAX_AUDIO_BYTES,accept='audio/mpeg,audio/mp3,application/octet-stream',url_validator=public_podcast_url)
    if mime not in {'audio/mpeg','audio/mp3','application/octet-stream'}:
        raise Unavailable('Enclosure did not return a public MP3.')
    try:
        # Force the MP3 parser rather than accepting mislabeled AAC/FLAC.
        info=TinyTag.get(filename='episode.mp3',file_obj=io.BytesIO(data),tags=False,check_magic_bytes=False)
        if not info.duration or not info.samplerate or info.duration<=0 or info.samplerate<=0:raise ValueError()
    except Exception as exc:raise Unavailable('Enclosure did not return a valid MP3.') from exc
    return data,{**spec,'mediaUrl':final,'duration':round(info.duration,2),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
