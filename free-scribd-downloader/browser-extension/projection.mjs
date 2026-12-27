// This function is serialized by chrome.scripting into the isolated world of
// the user-selected active tab. Keep it self-contained; read only the visible
// public search controls and cards, never embedded state or private content.
export function collectVisiblePage(expectedUrl) {
    const result = (status, extra = {}) => ({status, pageUrl: '', cards: [], paginationText: '', hasNextPage: null, ...extra});
    if (location.href !== expectedUrl || location.protocol !== 'https:' ||
        !['everand.com', 'www.everand.com'].includes(location.hostname) ||
        location.port || location.username || location.password || location.pathname !== '/search' ||
        location.hash || new URL(location.href).searchParams.get('content_type') !== 'podcasts') return result('invalid');

    const visible = e => {
        if (!e || !(e instanceof Element) ||
            e.closest('[hidden],[inert],[aria-hidden="true"],.visually_hidden,.visually-hidden,.sr-only')) return false;
        const r = e.getBoundingClientRect();
        if (!r.width || !r.height) return false;
        for (let a = e; a; a = a.parentElement) {
            const s = getComputedStyle(a);
            if (s.display === 'none' || s.visibility === 'hidden' ||
                s.visibility === 'collapse' || s.opacity === '0') return false;
        }
        return true;
    };
    const clean = (v, n) => Array.from((v || '').replace(/[\p{Cc}\p{Cf}]/gu, ' ').replace(/\s+/gu, ' ').trim()).slice(0, n).join('');
    // Only ordinary rendered text is consulted for these narrowly defined
    // interstitial/pagination markers. Never return arbitrary page text.
    const body = (document.body?.innerText || '').slice(0, 120000);
    const lines = body.split(/\r?\n/).map(x => clean(x, 350)).filter(Boolean);
    const challengeTitle = /^(?:just a moment(?:\.\.\.)?|attention required!?|client challenge|access denied|request blocked|verify (?:you are|that you're) human|sign in(?: to everand)?|log in(?: to everand)?)(?:\s*\|.*)?$/i.test(clean(document.title, 160));
    const challengeLine = lines.slice(0, 25).some(x => /^(?:please )?(?:verify (?:you are|that you are|that you're|you're) human|checking your browser(?: before accessing.*)?|access denied|request blocked|unusual traffic|your request has been blocked|you have been blocked|enable javascript and cookies to continue)[.!]?$/i.test(x));
    const challengeControl = Array.from(document.querySelectorAll('iframe[title*="challenge" i],iframe[title*="captcha" i],#challenge-running,#challenge-stage')).some(visible);
    if (challengeTitle || challengeLine || challengeControl) return result('challenge');

    const direct = u => u.protocol === 'https:' &&
        ['everand.com', 'www.everand.com'].includes(u.hostname) &&
        !u.port && !u.username && !u.password &&
        /^\/(podcast-show|podcast)\/[0-9]+(?:\/[^/]+)?\/?$/.test(u.pathname);
    const visibleCards = Array.from(document.querySelectorAll('article[data-e2e="cell"]')).filter(visible).slice(0, 100);
    const found = new Map(), conflicted = new Set();
    for (const card of visibleCards) {
        const titles = [...new Set(Array.from(card.querySelectorAll('[data-e2e="title"]')).filter(visible)
            .map(e => clean(e.innerText, 500)).filter(Boolean))];
        const links = new Map(), labels = new Set();
        for (const e of card.querySelectorAll('a[href]')) {
            try {
                if (!visible(e)) continue;
                const u = new URL(e.href);
                if (!direct(u)) continue;
                u.search = '';
                u.hash = '';
                if (u.href.length > 2048) continue;
                // aria-label is the public accessible name of this already
                // visible anchor. No hidden DOM is inspected.
                const label = clean(e.getAttribute('aria-label'), 500);
                if (label) labels.add(label);
                links.set(u.href, u.pathname.match(/^\/(podcast-show|podcast)\/([0-9]+)/).slice(1).join(':'));
            } catch (_) { /* Skip malformed links. */ }
        }
        if (titles.length !== 1 || links.size !== 1) continue;
        const label = labels.size === 1 ? [...labels][0] : '';
        const shown = titles[0];
        const isPrefix = label && (shown === label ||
            (shown.startsWith(label) && /^[:\s.?!—–-]/.test(shown.slice(label.length))));
        const title = isPrefix ? label : shown;
        const [url, id] = [...links][0];
        if (found.has(id) && found.get(id).title !== title) conflicted.add(id);
        else found.set(id, {title, url});
    }
    const cards = [...found].filter(([id]) => !conflicted.has(id)).map(([, v]) => v);
    let paginationText = '', countNext = null, countZero = false;
    for (const line of lines) {
        const m = line.match(/([0-9][0-9,]*)\s*[-–—]\s*([0-9][0-9,]*)\s+of\s+([0-9][0-9,]*)\s+results?\b/i);
        if (m) {
            const [start, end, total] = m.slice(1).map(x => Number(x.replace(/,/g, '')));
            if ([start, end, total].every(Number.isSafeInteger) &&
                start >= 0 && start <= end && end <= total && total <= 1e9 &&
                (start > 0 || total === 0)) {
                paginationText = `${start} - ${end} of ${total} results`;
                countNext = end < total; countZero = total === 0; break;
            }
        }
        const only = line.match(/^\s*([0-9][0-9,]*)\s+results?\b/i);
        if (only) {
            const total = Number(only[1].replace(/,/g, ''));
            if (Number.isSafeInteger(total) && total >= 0 && total <= 1e9) {
                paginationText = `${total} results`; countZero = total === 0;
                countNext = countZero ? false : null; break;
            }
        }
    }
    const next = Array.from(document.querySelectorAll('nav[aria-label="Pagination"] button[aria-label="next" i]')).filter(visible);
    const buttonNext = next.length === 1 ? !next[0].disabled && next[0].getAttribute('aria-disabled') !== 'true' : null;
    const hasNextPage = buttonNext === null ? countNext :
        (countNext === null || countNext === buttonNext ? buttonNext : null);
    if (cards.length) return result('ready', {pageUrl: location.href, cards, paginationText, hasNextPage});
    const empty = lines.some(x => /^(?:no results(?: found)?|no search results|we couldn['’]?t find any results|we couldn['’]?t find what you(?: are|'re|’re) looking for)[.!]?(?:\s+for\s+["“].{1,230}["”])?$/i.test(x));
    const loading = Array.from(document.querySelectorAll('[aria-busy="true"],[role="progressbar"]')).some(visible);
    if ((empty || countZero) && document.readyState === 'complete' && visibleCards.length === 0 && !loading)
        return result('empty', {pageUrl: location.href, paginationText: '0 results', hasNextPage: false});
    return result('pending');
}
