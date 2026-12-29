"""Persistent, bounded transfer scheduler. All state changes are serialized."""
from __future__ import annotations
import copy, json, os, threading, time, uuid, subprocess, sys
from pathlib import Path
from datetime import timezone
from email.utils import parsedate_to_datetime
from documents import *
from converters import convert, converter_status
from official_sources import request_for, catalog, acquire_official
from discovery import DiscoveryUnavailable
from podcasts import list_feed, acquire_episode, MAX_AUDIO_BYTES, norm as podcast_norm
from podcast_search import search_podcasts, resolve_search_result
from clipboard_links import public_input_url
from remote_images import normalize_image_urls, acquire_image_pdf, acquire_image_ocr
from image_discovery import image_source_url, discover_image_pages, image_manifest_from_response
from ocr_pipeline import OCR_LANGUAGES
from legacy_viewer import viewer_document_url
from viewer_engine import export_pages, page_source, is_challenge

ACTIVE={'Resolving','Downloading','Converting','Pausing','Cancelling'}
TERMINAL={'Completed','Partial','Failed','Unavailable','Cancelled'}
# A full podcast feed can contain up to 10,000 supported MP3 enclosures.
MAX_PODCAST_EPISODES=10_000
MAX_PODCAST_SELECTION=100
MAX_QUEUE_HISTORY=20_000
MAX_CATEGORY_HISTORY=200
PODCAST_PROVENANCE=('discoveryMethod','feedTruncated','matchedEpisodeSamples','showSource',
                    'episodeSource','directoryPublisher','episodeDateVerified','identityConfirmationRequired',
                    'nameSearchProvider','nameSearchSource','searchProvider','everandVerified','everandListed','catalogueStatus','directoryEpisodeDateVerified')

def category_name(value):
    if not isinstance(value,str) or len(value)>45 or any(ord(c)<32 for c in value):
        raise ValueError('Enter a category of up to 45 characters.')
    return value.strip() or 'Uncategorized'

def existing_folder(value):
    try:
        if isinstance(value,str) and not value.strip():raise ValueError
        folder=Path(value).expanduser().resolve(strict=True)
        if folder.is_dir():return str(folder)
    except (OSError,RuntimeError,TypeError,ValueError):pass
    raise ValueError('Select an existing save directory.')

def initial_folder(saved,default,home):
    """An unavailable removable destination must not prevent startup."""
    try:return existing_folder(saved),None
    except ValueError:pass
    for fallback in (default,home/'downloads'):
        try:
            fallback.mkdir(parents=True,exist_ok=True)
            return existing_folder(fallback),str(saved) if isinstance(saved,str) and saved else None
        except (OSError,ValueError):continue
    raise ValueError('Unable to prepare a local save directory.')

def podcast_alias_key(spec):
    # A publisher can expose the same show under different public RSS URLs.
    # Across feeds, a shared GUID alone is insufficient. Require the episode
    # title and a successfully parsed publication date as well.
    guid=spec.get('guid')
    title=podcast_norm(str(spec.get('title') or ''))
    if not guid or not title:return None
    try:
        dt=parsedate_to_datetime(spec.get('date') or '')
        published=(dt.astimezone(timezone.utc) if dt.tzinfo else dt).date().isoformat()
    except (TypeError,ValueError,OverflowError):
        return None
    return guid,title,published

def fixture_pdf():
    stream=b'BT /F1 21 Tf 60 740 Td (Free Scribd Downloader - Local test document) Tj 0 -35 Td /F1 12 Tf (Original sample content. No external source.) Tj ET'
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',f'<< /Length {len(stream)} >>\nstream\n'.encode()+stream+b'\nendstream']
    body=bytearray(b'%PDF-1.4\n');offsets=[0]
    for i,obj in enumerate(objects,1):offsets.append(len(body));body.extend(f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n')
    x=len(body);body.extend(b'xref\n0 6\n0000000000 65535 f \n');body.extend(''.join(f'{offset:010d} 00000 n \n' for offset in offsets[1:]).encode());body.extend(f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n'.encode());return bytes(body)

class ManagerClosed(ValueError):
    pass

DOCUMENT_MODES=('legacy_viewer','image_auto','official')
DOCUMENT_SOURCE_TYPES={'url','legacy_viewer','image_auto','official','multi'}

def acquisition_modes(job):
    # Older queue files have only sourceType. Never infer requested OCR from
    # a direct acquisition's generated legacy page evidence.
    return list(job.get('acquisitionModes') or ([job['sourceType']] if job['sourceType'] in DOCUMENT_MODES else []))

def requested_ocr(job):
    return job.get('requestedOcrLanguage',job.get('ocrLanguage')) if 'image_auto' in acquisition_modes(job) else None

def acquisition_selection(official=False,legacy_viewer=False,image_ocr=None):
    if type(official) is not bool or type(legacy_viewer) is not bool or (image_ocr is not None and (not isinstance(image_ocr,str) or image_ocr not in OCR_LANGUAGES)):
        raise ValueError('Invalid source mode or OCR language.')
    return [m for m,enabled in zip(DOCUMENT_MODES,(legacy_viewer,image_ocr is not None,official)) if enabled]

def configure_document(source,modes,language,*,editing=False):
    if not isinstance(modes,list) or any(not isinstance(m,str) or m not in DOCUMENT_MODES for m in modes) or len(set(modes))!=len(modes):
        raise ValueError('Invalid acquisition methods.')
    modes=[m for m in DOCUMENT_MODES if m in modes]
    if ('image_auto' in modes)!=(language is not None) or language is not None and language not in OCR_LANGUAGES:
        raise ValueError('Invalid source mode or OCR language.')
    normalized=(public_input_url if editing else normalize_input_url)(source)
    # Each selected method must apply to this URL. Reject the entire batch
    # rather than silently dropping options for mixed unsupported platforms.
    if 'legacy_viewer' in modes:normalized=viewer_document_url(normalized)
    if 'image_auto' in modes:normalized=image_source_url(source)
    spec=request_for(normalized) if 'official' in modes else None
    return normalized, ('multi' if len(modes)>1 else modes[0] if modes else 'url'),modes,language,spec

class TransferManager:
    def __init__(self,home,acquirer=acquire,default_folder=None):
        self.home=Path(home);self.home.mkdir(parents=True,exist_ok=True);self.uploads=self.home/'imports';self.uploads.mkdir(exist_ok=True)
        self.file=self.home/'queue.json';self.lock=threading.RLock();self.running={};self.closed=False;self.acquirer=acquirer;self.logs=[];self.samples=[];self.podcast_previews={};self.podcast_searches={}
        default=Path(default_folder) if default_folder else Path.home()/'Downloads'/'Free Scribd Downloader'
        self.settings={'folder':str(default),'workers':2,'rate':0,'retries':1,'theme':'light','language':'ar','globalPaused':False,'clipboardMonitor':True,'categoryHistory':[]};self.jobs=[]
        if self.file.exists():
            saved=json.loads(self.file.read_text(encoding='utf-8'));self.settings.update(saved['settings']);self.jobs=saved['jobs']
        # Migrate the previous queue into a bounded persistent category history.
        previous=self.settings.get('categoryHistory')
        self.settings['categoryHistory']=[]
        for value in (previous if isinstance(previous,list) else [])+ [j.get('category') for j in self.jobs]:
            if isinstance(value,str) and len(value)<=45 and not any(ord(c)<32 for c in value):
                self.remember_category(value)
        effective,preferred=initial_folder(self.settings.get('preferredFolder',self.settings['folder']),default,self.home)
        self.settings['folder']=effective
        if preferred and preferred!=effective:self.settings['preferredFolder']=preferred
        else:self.settings.pop('preferredFolder',None)
        for j in self.jobs:
            if j['status'] in ACTIVE: j.update(status='Paused',speed=0,message='Interrupted by shutdown; resume to restart transfer.')
        self.save();self.scheduler=threading.Thread(target=self.loop,daemon=True);self.scheduler.start()
    def require_open(self):
        # Called under the mutation lock, including by requests already
        # admitted before the server began shutting down.
        if self.closed:raise ManagerClosed('Desktop engine is shutting down.')
    def save(self):
        temp=self.file.with_suffix('.tmp');temp.write_text(json.dumps({'settings':self.settings,'jobs':self.jobs},ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,self.file)
    def log(self,j,message):
        event={'time':time.time(),'job':j['id'] if j else '', 'title':j['title'] if j else 'Manager','message':str(message)}
        self.logs.append(event);self.logs=self.logs[-300:]
        if j is not None:j['logs']=(j['logs']+[event])[-50:]
    def remember_folder(self,dest):
        self.settings={**self.settings,'folder':dest}
        self.settings.pop('preferredFolder',None)
    def remember_category(self,value):
        name=category_name(value)
        if name=='Uncategorized':return
        history=[v for v in self.settings['categoryHistory'] if v!=name]
        self.settings={**self.settings,'categoryHistory':(history+[name])[-MAX_CATEGORY_HISTORY:]}
    def duplicate_document(self,source,source_type,formats,spec=None,excluded=None,modes=None,language=None):
        return any(j['id']!=excluded and j['sourceType']==source_type
                   and (j.get('official',{}).get('id')==spec['id'] if source_type=='official' else j['source']==source)
                   and (modes is None or acquisition_modes(j)==modes and requested_ocr(j)==language)
                   and set(j['formats'])==set(formats)
                   and j['status'] not in {'Failed','Unavailable','Cancelled','Partial'}
                   for j in self.jobs)
    def add(self,urls,formats,category,folder,authorized,paused=False,local=None,official=False,image_ocr=None,legacy_viewer=False):
        if authorized is not True:raise ValueError('Confirm permission to download or convert these files.')
        if not isinstance(formats,list) or not formats or any(f not in FORMATS for f in formats):raise ValueError('Choose PDF, DOCX, PPTX, or TXT.')
        formats=list(dict.fromkeys(formats)); category=category_name(category)
        modes=acquisition_selection(official,legacy_viewer,image_ocr)
        if local and modes:raise ValueError('Invalid source mode or OCR language.')
        if local:
            sources=[local[0]];title=safe_name(local[0]);kind=identify(local[1],filename=local[0]);source_type='local';specs={}
        else:
            if not isinstance(urls,list) or not 1<=len(urls)<=100:raise ValueError('Enter 1–100 URLs per batch.')
            configs=[configure_document(x,modes,image_ocr) for x in urls]
            sources=list(dict.fromkeys(c[0] for c in configs))
            source_type=configs[0][1];specs={c[0]:c[4] for c in configs if c[4] is not None}
        staged=[];duplicates=0
        with self.lock:
            self.require_open()
            dest=existing_folder(folder or self.settings['folder'])
            for url in sources:
                if not local and (self.duplicate_document(url,source_type,formats,specs.get(url),modes=modes,language=image_ocr)
                                  or (source_type=='official' and any(j['official']['id']==specs[url]['id'] for j in staged))):duplicates+=1;continue
                id=uuid.uuid4().hex; title=safe_name(url) if local else name_for_url(url)
                j={'id':id,'source':url,'sourceType':source_type,'title':title,'formats':formats,'category':category,'folder':str(dest),'priority':0,'status':'Paused' if paused else 'Queued','progress':0,'bytes':0,'total':0,'speed':0,'added':time.time(),'started':None,'finished':None,'attempt':0,'message':'','outputs':[], 'formatErrors':{},'logs':[],'retryAt':0}
                if not local:j.update(acquisitionModes=modes,requestedOcrLanguage=image_ocr)
                if official:
                    j.update(official=specs[url],identityVerified=False,candidates=[])
                    if source_type=='official':j['title']=specs[url]['title']+(' - Official edition' if specs[url]['url'] else ' - Official search')
                if image_ocr:j['ocrLanguage']=image_ocr
                if local:
                    j['kind']=kind
                staged.append(j)
            if len(self.jobs)+len(staged)>MAX_QUEUE_HISTORY:raise ValueError('Queue history capacity is 20,000; remove old records.')
            if staged:
                start=len(self.jobs);old_logs=self.logs;old_settings=self.settings;imports=[]
                try:
                    self.jobs.extend(staged);self.logs=list(old_logs)
                    for j in staged:
                        if local:
                            path=self.uploads/j['id'];imports.append(path);path.write_bytes(local[1])
                        self.log(j,'Added to queue')
                    self.remember_folder(dest);self.remember_category(category);self.save()
                except BaseException:
                    del self.jobs[start:];self.logs=old_logs;self.settings=old_settings
                    for path in imports:
                        try:path.unlink(missing_ok=True)
                        except OSError:pass
                    raise
        return {'ids':[j['id'] for j in staged],'duplicates':duplicates}
    def search_podcasts(self,query,kind='all',page=1,source='auto',visible=False):
        return self._store_search_result(search_podcasts(query,kind,page=page,source=source,visible=visible))
    def _store_search_result(self,result):
        ticket=uuid.uuid4().hex
        records=result['results']
        with self.lock:
            self.require_open()
            now=time.monotonic()
            self.podcast_searches={k:v for k,v in self.podcast_searches.items() if v[0]>now}
            while len(self.podcast_searches)>=5:self.podcast_searches.pop(next(iter(self.podcast_searches)))
            self.podcast_searches[ticket]=(now+900,copy.deepcopy(records))
        fields=('kind','title','show','publisher','date','provider','sourceUrl','everandVerified','everandListed','catalogueStatus','directoryProvider','directoryMatchStatus','directorySourceUrl')
        return {**{k:result[k] for k in ('query','kind','partial','warnings','everandSearchUrl','everandSearchStatus','provider','everandVerified','catalogueStatus','catalogueDetail','catalogueTotal','cataloguePaginationText','cataloguePublicCards','directoryResultCount','source','page','hasNext','hasPrevious') if k in result},
                'ticket':ticket,'results':[{'index':i,**{k:r[k] for k in fields if k in r}} for i,r in enumerate(records)]}
    def preview_search_podcast(self,ticket,index):
        if not isinstance(ticket,str) or type(index) is not int:raise ValueError('Invalid podcast search selection.')
        with self.lock:
            self.require_open()
            cached=self.podcast_searches.get(ticket)
            if not cached or cached[0]<=time.monotonic():raise ValueError('Podcast search expired. Search again.')
            if not 0<=index<len(cached[1]):raise ValueError('Invalid podcast search selection.')
            record=copy.deepcopy(cached[1][index])
        return self._store_podcast_preview(resolve_search_result(record))
    def preview_podcasts(self,url):
        return self._store_podcast_preview(list_feed(url))
    def _store_podcast_preview(self,result):
        ticket=uuid.uuid4().hex
        # The discovery layer validates publisher-declared public MP3 enclosures.
        # Do not offer explicitly music-focused items even in manual selection.
        episodes=[ep for ep in result['episodes'] if ep.get('bulkEligible') is not False and ep.get('music') is not True]
        excluded=int(result.get('excludedMusic',0))+len(result['episodes'])-len(episodes)
        if not episodes:raise Unavailable('No eligible public spoken-word MP3 enclosures are available.')
        if len(episodes)>MAX_PODCAST_EPISODES:raise ValueError('Podcast feed exceeds the 10,000-episode limit.')
        result={**result,'episodes':episodes,'excludedMusic':excluded}
        known_bytes=sum(ep['length'] for ep in episodes if ep['length']>0)
        unknown_sizes=sum(ep['length']<=0 for ep in episodes)
        with self.lock:
            self.require_open()
            now=time.monotonic()
            self.podcast_previews={k:v for k,v in self.podcast_previews.items() if v[0]>now}
            while len(self.podcast_previews)>=3:self.podcast_previews.pop(next(iter(self.podcast_previews)))
            self.podcast_previews[ticket]=(now+900,result)
        return {**{k:result[k] for k in ('title','publisher','feed','mappingNote','excludedMusic')},
                **{k:result[k] for k in PODCAST_PROVENANCE if k in result},
                'ticket':ticket,'total':len(episodes),'bulkTotal':len(episodes),'knownBytes':known_bytes,'unknownSizes':unknown_sizes,
                'episodes':[{'index':i,'bulkEligible':True,**{k:ep[k] for k in ('title','date','length')}} for i,ep in enumerate(episodes)]}
    def add_podcasts(self,ticket,indices,folder,authorized,paused=False,*,all_episodes=False,identity_confirmed=False):
        if authorized is not True:raise ValueError('Confirm that these are authorized public spoken-word podcast downloads.')
        if type(identity_confirmed) is not bool:raise ValueError('Invalid podcast identity confirmation.')
        if type(all_episodes) is not bool or (all_episodes and indices is not None):
            raise ValueError('Choose all episodes or selected episodes, not both.')
        if not isinstance(ticket,str) or (not all_episodes and
                (not isinstance(indices,list) or not 1<=len(indices)<=MAX_PODCAST_SELECTION or any(type(i) is not int for i in indices))):
            raise ValueError('Select 1–100 podcast episodes.')
        with self.lock:
            self.require_open()
            dest=existing_folder(folder or self.settings['folder'])
            cached=self.podcast_previews.get(ticket)
            if not cached or cached[0]<=time.monotonic():raise ValueError('RSS preview expired. Refresh it before adding episodes.')
            result=cached[1];episodes=result['episodes']
            identity_required=result.get('identityConfirmationRequired') is True
            if identity_required and identity_confirmed is not True:
                raise ValueError('Confirm the displayed podcast candidate identity before adding episodes.')
            if all_episodes:
                if not 1<=len(episodes)<=MAX_PODCAST_EPISODES:raise ValueError('Podcast feed exceeds the 10,000-episode limit.')
                indices=range(len(episodes))
            else:
                indices=list(dict.fromkeys(indices))
                if any(i<0 or i>=len(episodes) for i in indices):raise ValueError('Invalid episode selection.')
            # Index existing jobs and stage the full addition in one transaction.
            # Duplicate entries do not consume capacity or create redundant downloads.
            guids=set();urls=set();alias_keys=set();alias_urls=set()
            show=podcast_norm(str(result['title'] or ''));publisher=podcast_norm(str(result['publisher'] or ''))
            for j in self.jobs:
                if j['sourceType']!='podcast' or j['status'] in {'Failed','Unavailable','Cancelled','Partial'}:continue
                spec=j.get('podcast',{})
                if spec.get('feed')==result['feed']:
                    if spec.get('guid'):guids.add(spec['guid'])
                    if spec.get('url'):urls.add(spec['url'])
                elif (show and publisher and podcast_norm(str(spec.get('show') or ''))==show
                      and podcast_norm(str(spec.get('publisher') or ''))==publisher):
                    key=podcast_alias_key(spec)
                    if key:alias_keys.add(key)
                    if spec.get('url'):alias_urls.add(spec['url'])
            staged=[];duplicates=0
            for i in indices:
                ep=episodes[i]
                if ep.get('bulkEligible') is False or ep.get('music') is True:
                    raise ValueError('Episode is not eligible for public spoken-word downloads.')
                if (ep['guid'] in guids or ep['url'] in urls or ep['url'] in alias_urls
                        or (alias_keys and podcast_alias_key(ep) in alias_keys)):
                    duplicates+=1;continue
                guids.add(ep['guid']);urls.add(ep['url'])
                id=uuid.uuid4().hex
                spec={**ep,'feed':result['feed'],'publisher':result['publisher'],'show':result['title'],'mappingNote':result['mappingNote']}
                spec.update({k:result[k] for k in PODCAST_PROVENANCE if k in result})
                if identity_required:spec['identityConfirmed']=True
                j={'id':id,'source':result['source'],'sourceType':'podcast','title':safe_name(ep['title']),'formats':['mp3'],'category':'Podcasts','folder':str(dest),'priority':0,'status':'Paused' if paused else 'Queued','progress':0,'bytes':0,'total':ep['length'],'speed':0,'added':time.time(),'started':None,'finished':None,'attempt':0,'message':'','outputs':[],'formatErrors':{},'logs':[],'retryAt':0,'podcast':spec}
                staged.append(j)
            if len(self.jobs)+len(staged)>MAX_QUEUE_HISTORY:raise ValueError('Queue history capacity is 20,000; remove old records.')
            if staged:
                start=len(self.jobs);old_logs=self.logs;old_settings=self.settings
                self.jobs.extend(staged)
                try:
                    self.logs=list(old_logs)
                    for j in staged:self.log(j,'Added public RSS enclosure to queue')
                    self.remember_folder(dest);self.remember_category('Podcasts');self.save()
                except BaseException:
                    del self.jobs[start:];self.logs=old_logs;self.settings=old_settings
                    raise
        return {'ids':[j['id'] for j in staged],'duplicates':duplicates}
    def add_image_urls(self,urls,title,folder,authorized,paused=False,expected=None,ocr=None,formats=None):
        if authorized is not True:raise ValueError('Confirm that you own or have permission to use these images.')
        if type(paused) is not bool:raise ValueError('Invalid paused state.')
        pages=normalize_image_urls(urls,expected)
        if ocr is not None and (not isinstance(ocr,str) or ocr not in OCR_LANGUAGES):raise ValueError('Invalid OCR language.')
        formats=['pdf'] if formats is None else formats
        if not isinstance(formats,list) or not formats or any(not isinstance(f,str) or f not in (FORMATS if ocr else {'pdf'}) for f in formats):raise ValueError('Choose valid image output formats.')
        formats=list(dict.fromkeys(formats))
        if not isinstance(title,str) or not title.strip() or len(title)>110:raise ValueError('Enter a valid non-empty file title.')
        with self.lock:
            self.require_open()
            dest=existing_folder(folder or self.settings['folder'])
            if any(j['sourceType']=='imageurls' and j.get('imageUrls')==pages and j.get('ocrLanguage')==ocr and set(j['formats'])==set(formats) and j['status'] not in {'Failed','Unavailable','Cancelled','Partial'} for j in self.jobs):
                return {'ids':[],'duplicates':1}
            if len(self.jobs)>=MAX_QUEUE_HISTORY:raise ValueError('Queue history capacity is 20,000; remove old records.')
            id=uuid.uuid4().hex
            job={'id':id,'source':pages[0],'sourceType':'imageurls','imageUrls':pages,'expectedPages':len(pages),'title':safe_name(title),'customTitle':True,'formats':formats,'category':'Image pages','folder':str(dest),'priority':0,'status':'Paused' if paused else 'Queued','progress':0,'bytes':0,'total':0,'speed':0,'added':time.time(),'started':None,'finished':None,'attempt':0,'message':'','outputs':[],'formatErrors':{},'logs':[],'retryAt':0}
            if ocr:job['ocrLanguage']=ocr
            old_logs=self.logs;old_settings=self.settings
            try:
                self.jobs.append(job);self.logs=list(old_logs);self.log(job,'Added authorized public image pages: '+str(len(pages)));self.remember_folder(dest);self.remember_category('Image pages');self.save()
            except BaseException:
                self.jobs.pop();self.logs=old_logs;self.settings=old_settings;raise
            return {'ids':[id],'duplicates':0}
    def edit_job(self,values):
        if not isinstance(values,dict) or not isinstance(values.get('id'),str) or set(values)-{'id','title','category','source','folder','formats','authorized','acquisitionModes','imageOcr'}:
            raise ValueError('Invalid transfer edit.')
        with self.lock:
            self.require_open()
            index=next((i for i,j in enumerate(self.jobs) if j['id']==values['id']),None)
            if index is None:raise ValueError('Transfer not found.')
            original=self.jobs[index]
            if original['id'] in self.running or original['status'] in ACTIVE:raise ValueError('Pause the transfer before editing and wait until it stops.')
            job=copy.deepcopy(original);source_type=job['sourceType']
            if 'title' in values and values['title']!=job['title']:
                title=values['title']
                if not isinstance(title,str) or not title.strip() or len(title)>500:raise ValueError('Enter a valid non-empty file title.')
                job.update(title=safe_name(title),customTitle=True)
            if 'category' in values and values['category']!=job['category']:
                category=values['category']
                job['category']=category_name(category)
            modes=acquisition_modes(original);language=requested_ocr(original)
            if 'acquisitionModes' in values or 'imageOcr' in values:
                if source_type not in DOCUMENT_SOURCE_TYPES:raise ValueError('Acquisition methods are read-only for this transfer.')
                modes=values.get('acquisitionModes',modes);language=values.get('imageOcr',language)
            if 'source' in values and values['source']!=job['source']:
                if source_type not in DOCUMENT_SOURCE_TYPES:raise ValueError('This source link is read-only.')
                if not isinstance(values['source'],str):raise ValueError('Enter a valid source URL.')
                job['source']=values['source']
            spec=None
            if source_type in DOCUMENT_SOURCE_TYPES and (job['source']!=original['source'] or modes!=acquisition_modes(original) or language!=requested_ocr(original)):
                job['source'],source_type,modes,language,spec=configure_document(job['source'],modes,language,editing=True)

            if 'folder' in values and values['folder']!=job['folder']:
                if not isinstance(values['folder'],str) or not values['folder'].strip():raise ValueError('Select an existing save directory.')
                job['folder']=existing_folder(values['folder'])
            if 'formats' in values and values['formats']!=job['formats']:
                formats=values['formats']
                allowed={'mp3'} if source_type=='podcast' else {'pdf'} if source_type=='imageurls' and not job.get('ocrLanguage') else FORMATS
                if not isinstance(formats,list) or not formats or any(not isinstance(f,str) or f not in allowed for f in formats):
                    raise ValueError('Choose valid output formats.')
                job['formats']=list(dict.fromkeys(formats))
            source_changed=job['source']!=original['source']
            mode_changed=(source_type!=original['sourceType'] or modes!=acquisition_modes(original) or language!=requested_ocr(original))
            material=source_changed or mode_changed or job['folder']!=original['folder'] or job['formats']!=original['formats']
            if material:
                if original['outputs'] or original['status']=='Completed':raise ValueError('Source, folder and formats cannot change after an output is saved.')
                if values.get('authorized') is not True:raise ValueError('Confirm permission to apply these transfer changes.')
                if source_type in DOCUMENT_SOURCE_TYPES:
                    if spec is None and 'official' in modes:spec=request_for(job['source'])
                    if self.duplicate_document(job['source'],source_type,job['formats'],spec,job['id'],modes,language):
                        raise ValueError('An equivalent transfer is already in the queue.')
                    for key in ('kind','acquisitionMethod','resolvedMode','attemptedModes','imageUrls','expectedPages','imageSource','imageCountVerified','ocrLanguage','ocrEvidence','viewerEvidence','official','identityVerified','candidates','confirmation'):
                        job.pop(key,None)
                    job.update(sourceType=source_type,acquisitionModes=modes,requestedOcrLanguage=language)
                    if language:job['ocrLanguage']=language
                    if spec is not None:job.update(official=spec,identityVerified=False,candidates=[])
                if (source_changed or mode_changed) and not job.get('customTitle'):
                    job['title']=(spec['title']+(' - Official edition' if spec['url'] else ' - Official search')
                                  if source_type=='official' else name_for_url(job['source']))
                job.update(status='Paused',progress=0,bytes=0,total=0,speed=0,started=None,finished=None,
                           attempt=0,message='Transfer edited; resume when ready.',formatErrors={},retryAt=0)
            if job!=original:
                old_logs=self.logs;old_settings=self.settings
                try:
                    self.jobs[index]=job;self.logs=list(old_logs)
                    self.log(job,'Transfer updated' if material else 'Transfer metadata updated')
                    if job['folder']!=original['folder']:self.remember_folder(job['folder'])
                    if job['category']!=original['category']:self.remember_category(job['category'])
                    self.save()
                except BaseException:
                    self.jobs[index]=original;self.logs=old_logs;self.settings=old_settings
                    raise
            return {'ok':True,'job':copy.deepcopy(job)}
    def update_settings(self,values):
        with self.lock:
            self.require_open()
            option=copy.deepcopy(self.settings)
            for k in ('workers','rate','retries'):
                if k in values:
                    value=int(values[k]);a,b={'workers':(1,4),'rate':(0,100000),'retries':(0,2)}[k]
                    if not a<=value<=b:raise ValueError(f'{k} must be {a}–{b}.')
                    option[k]=value
            for key,allowed in [('theme',('light','dark')),('language',('en','ar'))]:
                if key in values:
                    if values[key] not in allowed:raise ValueError('Invalid preference.')
                    option[key]=values[key]
            if 'clipboardMonitor' in values:
                if type(values['clipboardMonitor']) is not bool:raise ValueError('Invalid clipboard monitoring preference.')
                option['clipboardMonitor']=values['clipboardMonitor']
            if 'folder' in values:
                option['folder']=existing_folder(values['folder']);option.pop('preferredFolder',None)
            old_settings=self.settings
            self.settings=option
            try:self.save()
            except BaseException:self.settings=old_settings;raise
            return copy.deepcopy(self.settings)
    def action(self,action,ids=None,value=None):
        with self.lock:
            self.require_open()
            if action in ('pauseAll','resumeAll'):
                self.settings['globalPaused']=action=='pauseAll'; targets=[j for j in self.jobs if j['status'] in ACTIVE|{'Queued','Paused'}];action='pause' if action=='pauseAll' else 'resume'
            else:
                if not isinstance(ids,list):raise ValueError('Select transfers.');
                wanted=set(ids);targets=[j for j in self.jobs if j['id'] in wanted]
            if action=='category':
                name=category_name(value)
                if not targets:return 0
                old_settings=self.settings;old_categories=[(j,j['category']) for j in targets]
                try:
                    for j in targets:j['category']=name
                    self.remember_category(name);self.save()
                except BaseException:
                    for j,old in old_categories:j['category']=old
                    self.settings=old_settings
                    raise
                return len(targets)
            if action=='remove':
                removable=[j for j in targets if j['id'] not in self.running]
                removed={j['id'] for j in removable}
                self.jobs[:]=[j for j in self.jobs if j['id'] not in removed]
                for j in removable:
                    (self.uploads/j['id']).unlink(missing_ok=True);self.log(None,'Removed '+j['title']+' from queue (saved files kept)')
                self.save();return len(removable)
            count=0
            for j in targets:
                st=j['status'];id=j['id']
                if action in ('pause','cancel') and (st in ACTIVE or st in ('Queued','Paused')):
                    target='Paused' if action=='pause' else 'Cancelled'
                    if id in self.running:
                        stop,_=self.running[id];self.running[id]=(stop,target);j['status']='Pausing' if target=='Paused' else 'Cancelling';stop.set()
                    else:j['status']=target
                    j['speed']=0;self.log(j,action.title()+' requested');count+=1
                elif action in ('resume','retry') and st in ({'Paused'} if action=='resume' else TERMINAL-{'Completed'}|{'Paused'}):
                    j.update(status='Queued',progress=0,bytes=0,total=0,speed=0,attempt=0,retryAt=0,message='',finished=None);self.log(j,'Queued for restart');count+=1
                elif action=='confirmOfficial' and st=='Unavailable' and (j['sourceType']=='official' or j['sourceType']=='multi' and 'official' in acquisition_modes(j)) and not j['outputs']:
                    if type(value) is not int or not 0<=value<len(j.get('candidates',[])):raise ValueError('Select a discovery result.')
                    candidate=j['candidates'][value]
                    if not candidate.get('canConfirm'):raise ValueError('This candidate cannot be confirmed for download.')
                    j['confirmation']={k:candidate[k] for k in ('kind','identifier','title')}
                    j.update(status='Queued',progress=0,bytes=0,total=0,speed=0,attempt=0,retryAt=0,message='',finished=None)
                    self.log(j,'User confirmed publication identity; official PDF will be independently checked');count+=1
                elif action=='priority':
                    j['priority']=max(-10,min(10,j['priority']+int(value)));count+=1
            if action not in ('pause','cancel','resume','retry','priority','category','remove','confirmOfficial'):raise ValueError('Unknown action.')
            self.save();return count
    def loop(self):
        while not self.closed:
            with self.lock:
                if self.closed:break
                if not self.settings['globalPaused']:
                    ready=sorted((j for j in self.jobs if j['status']=='Queued' and j['retryAt']<=time.time()),key=lambda j:(-j['priority'],j['added']))
                    for j in ready[:max(0,self.settings['workers']-len(self.running))]:
                        stop=threading.Event();self.running[j['id']]=(stop,'Paused');j.update(status='Resolving',started=time.time(),progress=0,attempt=j['attempt']+1,speed=0,message='');self.log(j,'Resolving document source');self.save();threading.Thread(target=self.work,args=(j,stop),daemon=True).start()
                self.samples.append({'time':time.time(),'speed':sum(j['speed'] for j in self.jobs if j['status']=='Downloading')});self.samples=self.samples[-60:]
            time.sleep(.5)
    def _export_pages(self,j,check,update):
        def page_progress(n,total):
            update(status='Downloading',progress=round(85*n/total),message=f'Pages exported: {n}/{total}.')
        data,title,text,evidence=export_pages(j['source'],check,page_progress,self.settings['rate'])
        if j['outputs'] and j.get('viewerEvidence')!=evidence:
            raise Unavailable('The document changed since earlier output; remove and re-add it.')
        update(acquisitionMethod='page-export',viewerEvidence=evidence)
        with self.lock:self.log(j,f"Exported all {evidence['pages']} displayed pages; generated PDF, not the original file.");self.save()
        return data,'pdf',title,text
    def _acquire_mode(self,j,mode,check,progress,update):
        ocr_text=None
        if mode=='local':
            data=(self.uploads/j['id']).read_bytes();kind=identify(data,filename=j['source']);title=j['title'];progress(len(data),len(data),0)
        elif mode=='legacy_viewer':
            return self._export_pages(j,check,update)
        elif mode in {'imageurls','image_auto'}:
            spec=None
            if mode=='image_auto':
                spec=discover_image_pages(j['source'],check)
                if not spec.get('countVerified'):raise Unavailable('Page count or order could not be verified.')
                pages=normalize_image_urls(spec['urls'],spec['pageCount'])
                if j['outputs'] and j.get('imageUrls')!=pages:raise Unavailable('Discovered image links changed since earlier output.')
                update(acquisitionMethod='public-image-ocr',imageUrls=pages,expectedPages=len(pages),imageSource=spec['source'],imageCountVerified=True,ocrLanguage=requested_ocr(j))
                title=spec['title']
            else:pages=j['imageUrls'];title=j['title']
            def image_progress(n,total,speed):
                update(status='Downloading',progress=round(85*n/total),speed=round(speed),message=f'Image pages validated: {n}/{total}.')
            if j.get('ocrLanguage'):
                data,ocr_text,evidence=acquire_image_ocr(pages,check,image_progress,self.settings['rate'],j['ocrLanguage'])
                if j['outputs'] and j.get('ocrEvidence',{}).get('imageSha256')!=evidence['imageSha256']:raise Unavailable('Image bytes changed since earlier output.')
                if any(f in {'docx','txt'} for f in j['formats']) and not ocr_text.strip():raise Unavailable('OCR recognized no text; no empty TXT or DOCX was saved.')
                update(ocrEvidence=evidence)
            else:data=acquire_image_pdf(pages,check,image_progress,self.settings['rate'])
            kind='pdf'
            with self.lock:self.log(j,'Verified and merged '+str(len(pages))+' ordered image pages'+(' with OCR' if ocr_text is not None else ''));self.save()
        elif mode=='podcast':
            data,spec=acquire_episode(j['podcast'],check,progress,self.settings['rate'])
            kind='mp3';title=safe_name(spec['title'])
            if j['outputs'] and j['podcast'].get('sha256')!=spec['sha256']:
                raise Unavailable('Public podcast audio changed since earlier download.')
            update(podcast=spec)
            with self.lock:self.log(j,'Verified public RSS MP3: '+str(spec['duration'])+' seconds');self.save()
        elif mode=='official':
            data,kind,title,spec=acquire_official(j['source'],check,progress,self.settings['rate'],confirmation=j.get('confirmation'))
            if j['outputs'] and j.get('official',{}).get('sha256') != spec['sha256']:
                raise Unavailable('Official PDF changed since earlier outputs; remove and re-add to avoid mixing editions.')
            update(acquisitionMethod='verified-official-edition',official=spec,identityVerified=True,candidates=[])
            with self.lock:self.log(j,'Verified official PDF (SHA-256): '+spec['publisher']);self.save()
        else:
            # Whole-file download remains the first choice. The 0.5-style
            # disk-spooled page export is available only for an explicit,
            # complete set of anonymous page downloads on the same HTML.
            # Do not try this after HTTP denial, a failed file transfer,
            # authentication, preview, or a security challenge.
            # Scribd and SlideShare pages without such files use the v0.5
            # page engine, which saves only a complete set of displayed pages.
            if j['outputs'] and j.get('acquisitionMethod')=='page-export':
                return self._export_pages(j,check,update)
            prior_legacy=j.get('acquisitionMethod')=='legacy-public-pages'
            try:
                data,kind,title=self.acquirer(j['source'],check,progress,self.settings['rate'])
                if j['outputs'] and prior_legacy:
                    raise Unavailable('Acquisition method changed since earlier output; remove and re-add to avoid mixing editions.')
                update(acquisitionMethod='direct',imageUrls=[],expectedPages=None,imageSource=None,
                       imageCountVerified=False,ocrLanguage=None,ocrEvidence=None)
            except NoPublicDownloadLink as no_link:
                if j['outputs'] and not prior_legacy:raise
                try:
                    spec=image_manifest_from_response(no_link.source,no_link.final,no_link.html,no_link.mime,check)
                except Unavailable as index_error:
                    try:page_source(no_link.source)
                    except ValueError:pass
                    else:
                        if not j['outputs'] and not is_challenge(no_link.html):
                            return self._export_pages(j,check,update)
                    raise Unavailable(str(no_link)+' '+str(index_error)) from index_error
                pages=normalize_image_urls(spec['urls'],spec['pageCount'])
                if not spec.get('countVerified'):raise Unavailable('Page count or order could not be verified.')
                if j['outputs'] and j.get('imageUrls')!=pages:
                    raise Unavailable('Public page links changed since earlier output.')
                def legacy_progress(n,total,speed):
                    update(status='Downloading',progress=round(85*n/total),speed=round(speed),
                           message=f'Image pages validated: {n}/{total}.')
                # The installed Windows package includes both languages.
                # Preserve original page images and add a searchable layer.
                language='eng+ara'
                data,ocr_text,evidence=acquire_image_ocr(pages,check,legacy_progress,self.settings['rate'],language)
                if j['outputs'] and (j.get('ocrEvidence') or {}).get('imageSha256')!=evidence['imageSha256']:
                    raise Unavailable('Image bytes changed since earlier output.')
                if any(f in {'docx','txt'} for f in j['formats']) and not ocr_text.strip():
                    raise Unavailable('OCR recognized no text; no empty TXT or DOCX was saved.')
                kind='pdf';title=spec['title']
                update(acquisitionMethod='legacy-public-pages',imageUrls=pages,expectedPages=len(pages),
                       imageSource=spec['source'],imageCountVerified=True,ocrLanguage=language,ocrEvidence=evidence)
                # Distinguish a reconstructed page PDF from a source original.
                with self.lock:
                    self.log(j,'0.5-style export: merged '+str(len(pages))+' explicitly downloadable public pages with OCR; generated PDF, not original file.')
                    self.save()
        return data,kind,title,ocr_text
    def work(self,j,stop):
        def check():
            if stop.is_set():raise Interrupted()
        def update(**kw):
            check()
            with self.lock:check();j.update(**kw)
        def progress(n,total,speed):update(status='Downloading',bytes=n,total=total,speed=round(speed),progress=round(min(85,85*n/total)) if total else None)
        status='Failed';message='';ocr_text=None
        try:
            modes=acquisition_modes(j) if j['sourceType']=='multi' else [j['sourceType']]
            if j['sourceType']=='multi' and j['outputs']:
                # A retry may fill missing formats only with the same resolved
                # method; never combine two editions in one transfer.
                if j.get('resolvedMode') not in modes:raise Unavailable('The prior acquisition method cannot be verified.')
                modes=[j['resolvedMode']]
            elif j['sourceType']=='multi' and j.get('confirmation'):
                if 'official' not in modes:raise Unavailable('The confirmed publication is no longer selected.')
                modes=['official']
            attempted=[]
            for mode in modes:
                check();attempted.append(mode);update(attemptedModes=list(attempted))
                try:
                    data,kind,title,ocr_text=self._acquire_mode(j,mode,check,progress,update)
                except PublicMethodNotOffered:
                    # Only a typed absence on a normal public page may move
                    # to the next selected method. A challenge, HTTP denial,
                    # malformed manifest or failed verification stops here.
                    if mode==modes[-1] or j['outputs']:raise
                    with self.lock:self.log(j,'Selected public method not offered: '+mode+'; checking next selected method.');self.save()
                    continue
                update(resolvedMode=mode)
                if mode!='official' and j['sourceType']=='multi':
                    # Keep the requested methods, but never present a pending
                    # alternate edition as the source of a different result.
                    with self.lock:
                        j.pop('official',None);j.pop('identityVerified',None);j.pop('candidates',None)
                break
            if j.get('customTitle'):title=j['title']
            update(title=title,status='Converting',progress=85,speed=0,bytes=len(data),total=len(data),kind=kind,formatErrors={})
            for i,fmt in enumerate(j['formats']):
                check()
                if any(x['format']==fmt and Path(x['path']).is_file() for x in j['outputs']):continue
                try:
                    notes=[]
                    converted=convert(ocr_text.encode('utf-8-sig'),'txt',fmt,check,notes.append) if ocr_text is not None and fmt in {'docx','txt'} else convert(data,kind,fmt,check,notes.append);path=save_unique(j['folder'],title,fmt,converted,check,max_size=MAX_AUDIO_BYTES if fmt=='mp3' else MAX_SIZE)
                    with self.lock:
                        j['outputs']=[x for x in j['outputs'] if x['format']!=fmt]+[{'format':fmt,'path':path,'bytes':len(converted),**({'note':notes[0]} if notes else {})}];self.log(j,'Saved '+Path(path).name+(' — '+notes[0] if notes else ''));self.save()
                except Interrupted:raise
                except Exception as e:
                    with self.lock:j['formatErrors'][fmt]=str(e);self.log(j,f'{fmt.upper()}: {e}')
                update(progress=85+round(14*(i+1)/len(j['formats'])))
            check();success=sum(any(x['format']==fmt and Path(x['path']).is_file() for x in j['outputs']) for fmt in j['formats']);status='Completed' if success==len(j['formats']) else 'Partial' if success else 'Failed';message=f'{success}/{len(j["formats"])} formats saved.' + (' Verified official edition.' if j.get('resolvedMode')=='official' else ' Browser-generated PDF.' if j.get('acquisitionMethod')=='legacy-authorized-viewer' else ' Generated from complete public page downloads.' if j.get('acquisitionMethod')=='legacy-public-pages' else '')
            if any(x.get('note') for x in j['outputs']):message+=' Simplified formatting; see Files.'
            if success and j.get('acquisitionMethod')=='page-export':message+=f" All {j['viewerEvidence']['pages']} pages exported."
        except Interrupted:status='Interrupted';message='Transfer stopped; resume restarts file acquisition.'
        except TemporaryFailure as e:
            message=str(e)
            if j['attempt']<=self.settings['retries']:status='Queued'
        except DiscoveryUnavailable as e:
            status='Unavailable';message=str(e)
            with self.lock:j['candidates']=e.candidates
        except Unavailable as e:status='Unavailable';message=str(e)
        except Exception as e:message=f'{type(e).__name__}: {e}'
        finally:
            with self.lock:
                _,target=self.running.pop(j['id'],(stop,'Paused'))
                if stop.is_set():status=target;message='Stopped. Resuming restarts the transfer; saved outputs are kept.'
                j.update(status=status,message=message,speed=0,finished=time.time() if status in TERMINAL else None)
                if status=='Completed':j['progress']=100
                if status=='Queued':j['retryAt']=time.time()+15;j['progress']=0;j['bytes']=0;j['total']=0
                self.log(j,message or status);self.save()
    def snapshot(self):
        with self.lock:
            return {'jobs':copy.deepcopy(self.jobs),'settings':copy.deepcopy(self.settings),'speed':sum(j['speed'] for j in self.jobs),'samples':copy.deepcopy(self.samples),'logs':copy.deepcopy(self.logs),'pdfConverters':converter_status(),'version':VERSION,'officialSources':catalog()}
    def open_path(self,id,index=None):
        with self.lock:
            self.require_open()
            j=next((j for j in self.jobs if j['id']==id),None)
            if not j:raise ValueError('Transfer not found.')
            path=Path(j['folder'] if index is None else j['outputs'][int(index)]['path'])
            if not path.exists():raise ValueError('The file or folder no longer exists.')
        if os.name=='nt':os.startfile(str(path))
        else:subprocess.Popen(['open' if sys.platform=='darwin' else 'xdg-open',str(path)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    def begin_close(self):
        with self.lock:
            if self.closed:return
            self.closed=True
            for id,(stop,_) in self.running.items():
                self.running[id]=(stop,'Paused');stop.set()
            # Persist paused state before potentially slow network/worker
            # cancellation; a subsequent restart must never see active work.
            for job in self.jobs:
                if job['status'] in ACTIVE:job.update(status='Paused',speed=0,message='Interrupted by shutdown; resume to restart transfer.')
            self.save()
    def close(self):
        self.begin_close()
        self.scheduler.join(1)
        deadline=time.monotonic()+18
        while self.running and time.monotonic()<deadline:time.sleep(.1)

