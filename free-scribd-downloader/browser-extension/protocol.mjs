// The only destination is the local engine; neither page-controlled URLs nor
// credentials are used for network requests.
export const MAX_WIRE_BYTES = 250000;
export function parsePairingCode(value) {
    const m = typeof value === 'string' && value.trim().match(/^FSD1:([1-9][0-9]{3,4}):([A-Za-z0-9_-]{43})$/);
    if (!m) throw new Error('رمز الاقتران غير صالح. انسخ الرمز الجديد من البرنامج.');
    const port = Number(m[1]);
    if (port < 1024 || port > 65535) throw new Error('رمز الاقتران غير صالح.');
    return {port, token: m[2]};
}
function directUrl(value, path) {
    if (typeof value !== 'string' || value.length > 2048) return null;
    try {
        const u = new URL(value);
        if (u.protocol !== 'https:' || !['everand.com', 'www.everand.com'].includes(u.hostname) ||
            u.port || u.username || u.password || u.hash || !path.test(u.pathname)) return null;
        return u;
    } catch (_) { return null; }
}
export function validateSearchUrl(value) {
    const u = directUrl(value, /^\/search$/);
    if (!u) return false;
    const p = u.searchParams;
    const keys = [...p.keys()];
    const allowed = new Set(['query', 'content_type', 'page', 'ct_lang', 'filters']);
    if (keys.length !== new Set(keys).size || keys.some(k => !allowed.has(k)) ||
        p.get('content_type') !== 'podcasts' || !p.has('query')) return false;
    const q = p.get('query');
    if (Array.from(q).length < 2 || Array.from(q).length > 200 || q !== q.trim().replace(/\s+/gu,' ') ||
        /[\p{Cc}\p{Cf}]/u.test(q) || !/[\p{L}\p{N}]/u.test(q) ||
        /(?::\/\/|^\s*(?:https?|ftp|file|data|javascript):|\bwww\.|\b(?:everand|scribd|slideshare|itunes|podcasts\.apple)\.com\b)/i.test(q) ||
        /^[\p{L}\p{N}_-]+(?:\.[\p{L}\p{N}_-]+)+(?::\d+)?(?:[/#?].*)?$/u.test(q) ||
        /[<>{}\\]/.test(q)) return false;
    if (p.has('page') && (!/^[1-9][0-9]{0,3}$/.test(p.get('page')) || Number(p.get('page')) > 1000)) return false;
    if (p.has('ct_lang') !== p.has('filters')) return false;
    if (p.has('ct_lang') && (p.get('ct_lang') !== '0' ||
        !/^\{\s*"language"\s*:\s*\[\s*"0"\s*\]\s*\}$/.test(p.get('filters')))) return false;
    return true;
}
export function buildPayload(pair, snapshot, expectedUrl) {
    if (!snapshot || !['ready','empty'].includes(snapshot.status) ||
        snapshot.pageUrl !== expectedUrl || !validateSearchUrl(snapshot.pageUrl) ||
        !Array.isArray(snapshot.cards) || snapshot.cards.length > 100 ||
        (snapshot.status === 'ready' && snapshot.cards.length === 0) ||
        (snapshot.status === 'empty' && (snapshot.cards.length !== 0 ||
            snapshot.paginationText !== '0 results' || snapshot.hasNextPage !== false))) {
        throw new Error('صفحة نتائج عامّة غير جاهزة للإرسال.');
    }
    const cards = snapshot.cards.map(c => {
        const link = directUrl(c?.url, /^\/(podcast-show|podcast)\/[0-9]+(?:\/[^/]+)?\/?$/);
        if (!link || link.search || typeof c.title !== 'string' || !c.title ||
            Array.from(c.title).length > 500 || /[\p{Cc}\p{Cf}]/u.test(c.title))
            throw new Error('تمّ رفض بطاقة غير صالحة في صفحة النتائج.');
        return {title: c.title, url: c.url};
    });
    if (typeof snapshot.paginationText !== 'string' ||
        !/^(?:[0-9]{1,10}(?: - [0-9]{1,10} of [0-9]{1,10})? results)?$/.test(snapshot.paginationText) ||
        ![true, false, null].includes(snapshot.hasNextPage)) throw new Error('بيانات ترقيم الصفحات غير صالحة.');
    const payload = {token:pair.token,pageUrl:snapshot.pageUrl,cards,
        paginationText:snapshot.paginationText,hasNextPage:snapshot.hasNextPage};
    const json = JSON.stringify(payload);
    if (new TextEncoder().encode(json).byteLength > MAX_WIRE_BYTES) throw new Error('صفحة النتائج أكبر من الحدّ المسموح به.');
    return json;
}
export async function sendSnapshot(pair, snapshot, expectedUrl, fetcher = fetch) {
    const body = buildPayload(pair, snapshot, expectedUrl);
    // Revalidate these separately in case the helper is called outside its
    // usual parsePairingCode flow.
    if (!Number.isInteger(pair.port) || pair.port < 1024 || pair.port > 65535 ||
        !/^[A-Za-z0-9_-]{43}$/.test(pair.token)) throw new Error('رمز الاقتران غير صالح.');
    const response = await fetcher(`http://127.0.0.1:${pair.port}/api/browser-handoff`, {
        method:'POST', headers:{'Content-Type':'application/json'},
        credentials:'omit', redirect:'error', cache:'no-store',
        signal:AbortSignal.timeout(10000), body
    });
    if (!response.ok) throw new Error(response.status === 403 || response.status === 409 || response.status === 410
        ? 'لم يُقبل رمز الاقتران؛ انسخ رمزًا جديدًا من نفس البحث في البرنامج.'
        : 'تعذّر قبول صفحة النتائج في البرنامج. تحقّق من البحث والرمز.');
    return response.ok;
}
