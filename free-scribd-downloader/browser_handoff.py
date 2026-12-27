"""Short-lived, user-authorized import of public visible catalogue cards.

Browser-supplied metadata is not independent evidence of RSS identity or
download permission. Only a user-triggered page, never background crawling.
"""
from __future__ import annotations
import re
import secrets
import threading
import time
from urllib.parse import urlsplit
from catalogue_browser import _url_parts, _same_search, _pagination
from everand_discovery import route, public_catalogue_url, normal
from podcast_search import everand_search_url, _text, KINDS, MAX_CATALOGUE_PAGE
from podcasts import MUSIC_TITLE

PROVIDER = 'Everand browser handoff'
STATUS = 'user-browser-observed'
PAIR_TTL = 300
MAX_PENDING = 5
_TOKEN = re.compile(r'[A-Za-z0-9_-]{43}\Z')
_ORIGIN = re.compile(r'chrome-extension://[a-p]{32}\Z')
_KEYS = {'token','pageUrl','cards','paginationText','hasNextPage'}

def extension_origin(value):
    return isinstance(value,str) and _ORIGIN.fullmatch(value) is not None

def valid_token(value):
    return isinstance(value,str) and _TOKEN.fullmatch(value) is not None

def parse_browser_cards(payload, query, kind, page):
    if not isinstance(payload,dict) or set(payload)!=_KEYS:
        raise ValueError('Invalid browser handoff payload.')
    if not _same_search(payload.get('pageUrl'),_url_parts(everand_search_url(query,page))):
        raise ValueError('Browser page does not match the paired public search, language filter and page.')
    cards=payload.get('cards')
    text=payload.get('paginationText')
    next_page=payload.get('hasNextPage')
    if not isinstance(cards,list) or len(cards)>100 or not isinstance(text,str) or len(text)>350 or (next_page is not None and type(next_page) is not bool):
        raise ValueError('Invalid browser handoff result data.')
    pagination,total,reported_next=_pagination(text,page)
    if not cards and not (total==0 and next_page is False):
        raise ValueError('The browser must show catalogue cards or an explicit empty result.')
    if cards and total==0:
        raise ValueError('Browser catalogue count conflicts with visible cards.')
    if reported_next is not None and next_page is not None and reported_next!=next_page:
        raise ValueError('Browser pagination indicators conflict.')
    results={};seen={}
    for row in cards:
        if not isinstance(row,dict) or set(row)!= {'title','url'}:
            raise ValueError('Invalid public browser card.')
        raw_title,url=row['title'],row['url']
        if not isinstance(raw_title,str) or not 1<=len(raw_title)<=500 or not isinstance(url,str) or not 1<=len(url)<=2048:
            raise ValueError('Invalid public browser card fields.')
        title=_text(raw_title,500)
        if not normal(title):
            raise ValueError('Invalid public browser card title.')
        try:
            key=route(url);u=urlsplit(url)
            if not key or u.netloc not in {'www.everand.com','everand.com'} or u.path.startswith('/listen/') or public_catalogue_url(url)!=url:
                raise ValueError
        except (TypeError,ValueError):
            raise ValueError('Only public Everand podcast catalogue links may be imported.') from None
        if key in seen and normal(seen[key])!=normal(title):
            raise ValueError('Conflicting titles for the same public catalogue identifier.')
        seen[key]=title
        label=key[0]
        if kind in ('all',label) and not MUSIC_TITLE.search(title):
            results[key]={'kind':label,'title':title,'show':title if label=='show' else '',
                          'publisher':'','date':'','sourceUrl':url,'provider':PROVIDER,
                          'everandVerified':False,'everandListed':False,'catalogueStatus':STATUS}
    response={'query':query,'kind':kind,'source':'browser','page':page,'hasPrevious':page>1,
              'hasNext':bool((next_page if next_page is not None else reported_next) and page<MAX_CATALOGUE_PAGE),
              'results':list(results.values()),'partial':False,'warnings':[],
              'provider':PROVIDER,'everandVerified':False,'everandSearchUrl':everand_search_url(query,page),
              'everandSearchStatus':'browser-handoff','catalogueStatus':STATUS,
              'cataloguePublicCards':len(seen),'cataloguePaginationText':pagination,
              'catalogueDetail':'User-transferred visible search metadata; check publisher RSS and confirm identity before downloading.',
              'directoryResultCount':0}
    if total is not None:response['catalogueTotal']=total
    return response

class BrowserHandoffs:
    def __init__(self,store_search):
        self.store_search=store_search
        self.pending={}
        self.lock=threading.RLock()
    def _prune(self):
        now=time.monotonic()
        self.pending={k:v for k,v in self.pending.items() if v['expiry']>now}
    def start(self,query,kind,page,port,folder):
        if kind not in KINDS or type(port) is not int or not 1024<=port<=65535:
            raise ValueError('Invalid browser handoff search.')
        page_url=everand_search_url(query,page)
        query=_url_parts(page_url)[0]
        token=secrets.token_urlsafe(32)
        with self.lock:
            self._prune()
            while len(self.pending)>=MAX_PENDING:self.pending.pop(next(iter(self.pending)))
            self.pending[token]={'query':query,'kind':kind,'page':page,'expiry':time.monotonic()+PAIR_TTL,'result':None}
        return {'token':token,'code':f'FSD1:{port}:{token}','pageUrl':page_url,'expirySeconds':PAIR_TTL,'extensionFolder':str(folder)}
    def submit(self,payload):
        token=payload.get('token') if isinstance(payload,dict) else None
        if not valid_token(token):raise ValueError('Invalid or expired browser pairing code.')
        with self.lock:
            self._prune()
            entry=self.pending.get(token)
            if not entry or entry['result'] is not None:raise ValueError('Invalid, expired or already used browser pairing code.')
            result=parse_browser_cards(payload,entry['query'],entry['kind'],entry['page'])
            entry['result']=self.store_search(result)
        return {'ok':True,'count':len(result['results'])}
    def status(self,token):
        if not valid_token(token):raise ValueError('Invalid or expired browser pairing code.')
        with self.lock:
            self._prune()
            entry=self.pending.get(token)
            if entry is None:return {'status':'expired'}
            if entry['result'] is None:return {'status':'pending'}
            return {'status':'ready','result':entry['result']}
    def cancel(self,token):
        if not valid_token(token):raise ValueError('Invalid browser pairing code.')
        with self.lock:self.pending.pop(token,None)
        return {'ok':True}
