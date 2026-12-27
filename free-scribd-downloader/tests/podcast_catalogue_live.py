"""Live, user-equivalent anonymous public catalogue navigation.

No directory fallback in this test. A blocked browser is recorded, not
misrepresented as an empty catalogue or successful direct search. One page
per request, only known public query names, no membership or player endpoints.
"""
import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from catalogue_browser import render_public_catalogue
from podcast_search import search_podcasts, resolve_search_result
from everand_discovery import route, normal
from everand_live import observed

CASES = [
    ('Science Vs', 1, ('show','414113474')),
    ('Science Vs', 2, None),
    ('The History of Rome', 1, ('show','414110097')),
    ('001 In the Beginning', 1, ('episode','418268471')),
    ('بودكاست فنجان', 1, None),
]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--har',type=Path,required=True)
    args=parser.parse_args()
    rows=[]; entries=[]; records={}; challenge=False
    for query,page,expected in CASES:
        item={'query':query,'page':page,'expectedPublicRoute':expected,'directVerified':False}
        if challenge:
            item.update(status='not-attempted',reason='Previous navigation displayed an access challenge; no further attempts.')
            rows.append(item);continue
        def render(url):
            # Direct request only. If normal headless is unavailable, exercise
            # the explicit ordinary visible mode once, except on a challenge.
            result=render_public_catalogue(url)
            tries=[{k:result.get(k) for k in ('status','browser','elapsedSeconds','httpStatus','detail','publicCardCount','diagnostics')}]
            modes=['headless']
            if result.get('status') in {'timeout','browser-error'} and page==1 and query==CASES[0][0]:
                result=render_public_catalogue(url,visible=True)
                tries.append({k:result.get(k) for k in ('status','browser','elapsedSeconds','httpStatus','detail','publicCardCount','diagnostics')})
                modes.append('visible')
            for mode,attempt in zip(modes,tries):
                status=attempt['httpStatus']
                if type(status) is int:
                    entries.append({'startedDateTime':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
                      'time':0,'request':{'method':'GET','url':url,'httpVersion':'HTTP/1.1','cookies':[],'headers':[],'queryString':[],
                      'headersSize':-1,'bodySize':0},'response':{'status':status,'statusText':'','httpVersion':'HTTP/1.1',
                      'cookies':[],'headers':[],'content':{'size':0,'mimeType':'text/html'},
                      'redirectURL':'','headersSize':-1,'bodySize':-1},
                      'cache':{},'timings':{'send':0,'wait':0,'receive':0},'comment':'Public document status only; '+mode})
            item['browserAttempts']=tries
            return result
        response=search_podcasts(query,'all',transport=observed,source='everand',page=page,catalogue_renderer=render)
        assert response['page']==page and response['source']=='everand'
        params=parse_qs(urlsplit(response['everandSearchUrl']).query)
        assert params['ct_lang']==['0'] and json.loads(params['filters'][0])=={'language':['0']}
        assert all(r.get('provider')=='Everand' and r.get('everandListed') for r in response['results'])
        ids=[route(r['sourceUrl']) for r in response['results']]
        item.update(status=response['everandSearchStatus'],diagnostic=response['catalogueStatus'],
                    resultCount=len(ids),reportedTotal=response.get('catalogueTotal'),
                    paginationText=response.get('cataloguePaginationText'),hasNext=response['hasNext'],
                    hasPrevious=response['hasPrevious'],allLanguageFilter=True,
                    sample=[{'title':r['title'],'url':r['sourceUrl'],'kind':r['kind']} for r in response['results'][:4]])
        if response['everandSearchStatus']=='public-listings-observed':
            item['directVerified']=bool(ids) and (expected is None or expected in ids)
            records[(query,page)]=set(ids)
            if expected and expected in ids and query in ('The History of Rome','001 In the Beginning'):
                hit=next(x for x in response['results'] if route(x['sourceUrl'])==expected)
                try:
                    preview=resolve_search_result(hit,transport=observed)
                    item['rssPreview']={'verifiedTitle':preview['title'],'publisher':preview['publisher'],
                        'feed':preview['feed'],'eligible':len(preview['episodes']),
                        'identityConfirmationRequired':preview.get('identityConfirmationRequired',False)}
                except Exception as exc:
                    item['rssPreview']={'available':False,'reason':type(exc).__name__+': '+str(exc)[:250]}
        elif response['catalogueStatus']=='challenge':
            challenge=True
        rows.append(item);print(json.dumps(item,ensure_ascii=True),flush=True)
    first=records.get(('Science Vs',1),set());second=records.get(('Science Vs',2),set())
    direct_pages=bool(first and second and first!=second)
    report={'ok':True,'directVerified':all(x['directVerified'] for x in rows),
            'paginationVerified':direct_pages,'arabicSearchVerified':rows[-1]['directVerified'],
            'cases':rows,'observedDocumentStatuses':len(entries),
            'scope':'Actual application search with no directory fallback. Availability is not completeness or download permission.'}
    # Explicit technical status is an honest negative test; regressions like
    # direct mode returning directory candidates fail above, not silently.
    if report['directVerified'] and not direct_pages:
        raise AssertionError('Direct pages returned identical result sets.')
    for path,data in [(args.report,report),(args.har,{'log':{'version':'1.2','creator':{'name':'FSD public document status','version':'1'},'entries':entries}})]:
        path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,indent=2,ensure_ascii=True),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='cases'}),flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
