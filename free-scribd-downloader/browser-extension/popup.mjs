import {collectVisiblePage} from './projection.mjs';
import {publicReference,collectVisiblePublicFiles,validatePublicFile} from './document-links.mjs';
import {parsePairingCode, validateSearchUrl, sendSnapshot} from './protocol.mjs';

const form = document.getElementById('handoff');
const field = document.getElementById('pairing');
const confirmed = document.getElementById('anonymous');
const button = document.getElementById('send');
const status = document.getElementById('status');
function show(message, kind = '') {
    status.textContent = message;
    status.dataset.kind = kind;
}
form.addEventListener('submit', async event => {
    event.preventDefault();
    if (button.disabled || !confirmed.checked) return;
    let pair;
    try { pair = parsePairingCode(field.value); }
    catch (error) { show(error.message, 'error'); return; }
    button.disabled = true;
    show('يُتحقَّق من صفحة البحث العامّة…');
    try {
        const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
        const url = tab?.url;
        if (!Number.isInteger(tab?.id) || !validateSearchUrl(url)) {
            show('افتح صفحة نتائج بحث Podcasts التي أطلقها البرنامج على Everand أولًا.', 'error'); return;
        }
        const [read] = await chrome.scripting.executeScript({target:{tabId:tab.id},func:collectVisiblePage,args:[url]});
        const snapshot = read?.result;
        if (snapshot?.status === 'challenge') {
            show('يعرض Everand تحدّي التحقّق من الوصول. لن تُرسَل نتائج أو تُتجاوَز القيود. يمكنك إكمال التحقّق العاديّ بنفسك إن أتاحه الموقع دون دخول.', 'error'); return;
        }
        if (!snapshot || !['ready','empty'].includes(snapshot.status)) {
            show('الصفحة غير جاهزة أو لا تعرض بطاقات نتائج صالحة بعد. لم تُرسَل أيّ بيانات.', 'error'); return;
        }
        await sendSnapshot(pair, snapshot, url);
        field.value = '';
        confirmed.checked = false;
        show(snapshot.status === 'empty' ? 'أُرسلت حالة عدم وجود نتائج مؤكَّدة إلى البرنامج.' :
            `أُرسلت ${snapshot.cards.length} نتيجةً عامّة. عُد إلى البرنامج لمراجعتها.`, 'success');
    } catch (error) {
        // Do not expose raw browser errors, arbitrary page text or secrets.
        const message = error instanceof Error && /^[\p{Script=Arabic}\s]/u.test(error.message) ?
            error.message.slice(0, 230) : 'تعذّر الاتصال بالبرنامج أو قراءة الصفحة. تأكّد من تشغيل البرنامج ومن الرمز.';
        show(message, 'error');
    } finally {
        button.disabled = false;
    }
});

const refButton=document.getElementById('copyReference');
const scanButton=document.getElementById('scanPublicFiles');
const copyFiles=document.getElementById('copySelectedFiles');
const publicList=document.getElementById('publicFileList');
const publicResults=document.getElementById('publicFileResults');
const publicStatus=document.getElementById('publicLinkStatus');
function linkStatus(message,kind=''){publicStatus.textContent=message;publicStatus.dataset.kind=kind}
async function activeReference(){
    const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
    const reference=publicReference(tab?.url);
    if(!reference||!Number.isInteger(tab?.id))throw new Error('افتح صفحة عامّة مدعومة على Scribd أو SlideShare أو Everand، دون رابط خاصّ.');
    return {tab,reference};
}
refButton.addEventListener('click',async()=>{
    refButton.disabled=true;
    try{
        const {reference}=await activeReference();
        await navigator.clipboard.writeText(reference);
        linkStatus('أُرسل مرجع الصفحة إلى الحافظة. ستظهر نافذة المراجعة إذا كانت مراقبة الحافظة مُفعّلة في البرنامج. الإتاحة لم تُتحقَّق بعد.','success');
    }catch{linkStatus('تعذّر إرسال الرابط. افتح صفحة عامّة مدعومة وتحقّق من صلاحية الحافظة.','error')}
    finally{refButton.disabled=false}
});
scanButton.addEventListener('click',async()=>{
    scanButton.disabled=true;publicResults.hidden=true;publicList.replaceChildren();
    try{
        const {tab,reference}=await activeReference();
        if(new URL(reference).hostname.endsWith('everand.com')){
            linkStatus('للبودكاست استخدم إرسال رابط الصفحة أو بحث الكتالوج أدناه.','error');return
        }
        const [read]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:collectVisiblePublicFiles,args:[tab.url]});
        const result=read?.result;
        if(result?.status==='challenge'){linkStatus('تعذّر الوصول العاديّ؛ لا تُقرأ صفحة التحقّق ولا تُتجاوَز القيود.','error');return}
        if(result?.status!=='ready'||result.pageUrl!==tab.url||!Array.isArray(result.links)){linkStatus('لم يُعثَر على روابط عامّة صالحة. استخدم زرّ التنزيل الرسميّ ثمّ استورد الملفّ إن كان متاحًا.','error');return}
        const links=[...new Set(result.links.slice(0,20).map(validatePublicFile).filter(Boolean))];
        if(!links.length){linkStatus('الصفحة لا تعرض رابطًا خارجيًّا مباشرًا للتنزيل. استخدم خيار التنزيل الرسميّ، إن أُتيح لك.');return}
        for(const url of links){
            const label=document.createElement('label'),box=document.createElement('input'),caption=document.createElement('span');
            box.type='checkbox';box.checked=true;box.value=url;caption.dir='ltr';caption.textContent=url;label.append(box,caption);publicList.append(label);
        }
        publicResults.hidden=false;linkStatus('روابط خارجيّة ظاهرة؛ راجعها قبل الإرسال. لم تُنزَّل أيّ ملفّات.');
    }catch{linkStatus('تعذّر فحص الصفحة العامّة.','error')}
    finally{scanButton.disabled=false}
});
copyFiles.addEventListener('click',async()=>{
    const urls=[...publicList.querySelectorAll('input:checked')].map(input=>validatePublicFile(input.value)).filter(Boolean);
    if(!urls.length){linkStatus('حدّد رابطًا واحدًا على الأقلّ.','error');return}
    try{await navigator.clipboard.writeText(urls.join('\n'));linkStatus('أُرسلت الروابط إلى الحافظة للمراجعة في البرنامج.','success')}
    catch{linkStatus('تعذّر الكتابة إلى الحافظة.','error')}
});
