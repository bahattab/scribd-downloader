import {collectVisiblePage} from './projection.mjs';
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
