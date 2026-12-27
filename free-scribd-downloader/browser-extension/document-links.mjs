// Independent implementation. A user-selected tab is only a reference;
// no document, slide image, stream, hidden viewer data or session is read.
// The engine makes the final anonymous HTTPS/format/permission checks.
export function publicReference(value) {
    try {
        const u=new URL(value);
        if(u.protocol!=='https:'||u.username||u.password||u.port||u.href.length>2048)return null;
        // Private/share-token URLs are deliberately not copied.
        if([...u.searchParams.keys()].some(k=>/secret|password|token|auth|session|signature|key|credential/i.test(k)))return null;
        const scribd=/^(?:www\.|[a-z]{2}(?:-[a-z]{2})?\.)?scribd\.com$/i.test(u.hostname);
        const slides=['slideshare.net','www.slideshare.net'].includes(u.hostname);
        const everand=['everand.com','www.everand.com'].includes(u.hostname);
        const blocked=/(?:^|\/)(?:preview|reader|read|api|login|log-in|sign-in|signin|signup|subscribe|subscription|checkout|account|captcha|challenge|paywall)(?:\/|$)/i;
        if(blocked.test(decodeURIComponent(u.pathname)))return null;
        if(scribd){
            const embed=u.pathname.match(/^\/embeds\/([0-9]+)(?:\/content)?\/?$/i);
            if(embed)return 'https://www.scribd.com/document/'+embed[1];
            if(!/^\/(?:doc|document|presentation)\/[0-9]+(?:\/[^?#]*)?\/?$/i.test(u.pathname))return null;
        }else if(slides){
            if(/^\/embeds?\//i.test(u.pathname))return null;
            if(!/^\/(?:slideshow\/[^/]+\/[0-9]+|[^/]+\/[^/]+)\/?$/i.test(u.pathname))return null;
        }else if(everand){
            if(!/^\/(?:podcast-show|podcast|listen\/podcast)\/[0-9]+(?:\/[^/]+)?\/?$/i.test(u.pathname))return null;
        }else return null;
        u.search='';u.hash='';
        return u.href;
    }catch{return null}
}

// Self-contained isolated-world projection for chrome.scripting. The caller
// independently validates the reference and every returned link once more.
export function collectVisiblePublicFiles(expectedUrl){
    const empty=status=>({status,pageUrl:'',links:[]});
    if(location.href!==expectedUrl||location.protocol!=='https:')return empty('invalid');
    const platform=/^(?:www\.|[a-z]{2}(?:-[a-z]{2})?\.)?scribd\.com$/i.test(location.hostname)||['slideshare.net','www.slideshare.net'].includes(location.hostname);
    if(!platform)return empty('invalid');
    const visible=e=>{
        if(!e.getBoundingClientRect().width||!e.getBoundingClientRect().height)return false;
        if(e.closest('[hidden],[inert],[aria-hidden="true"],[disabled],[aria-disabled="true"],.hidden,.disabled,.locked,.premium,.preview,.paywall,.sr-only'))return false;
        for(let a=e;a;a=a.parentElement){const style=getComputedStyle(a);if(style.display==='none'||['hidden','collapse'].includes(style.visibility)||style.opacity==='0')return false}
        return true;
    };
    // Examine only challenge signals, not content inside a reader.
    if(/^(?:just a moment|attention required|client challenge|access denied|request blocked|verify you are human)/i.test(document.title.trim())||
        [...document.querySelectorAll('iframe[title*="challenge" i],iframe[title*="captcha" i],#challenge-running,#challenge-stage')].some(visible))
        return empty('challenge');
    const blocked=/(?:^|\/)(?:embed|embeds|preview|reader|read|api|login|log-in|sign-in|signin|signup|subscribe|subscription|checkout|account|captcha|challenge|paywall)(?:\/|$)/i;
    const labelDownload=/\bdownload\b|تنزيل|تحميل|\bdescargar\b|\bbaixar\b|télécharger|herunterladen|\bunduh\b/i;
    const labelRestricted=/\b(?:sign[ -]?in|log[ -]?in|subscribe|subscription|membership|unlock|premium|preview|captcha)\b|تسجيل الدخول|اشتراك|معاينة/i;
    const links=[];
    for(const anchor of document.querySelectorAll('a[href]')){
        if(links.length>=20)break;
        if(!visible(anchor))continue;
        const label=[anchor.innerText,anchor.getAttribute('aria-label'),anchor.getAttribute('title')].filter(Boolean).join(' ').trim();
        if((!anchor.hasAttribute('download')&&!labelDownload.test(label))||labelRestricted.test(label))continue;
        try{
            const u=new URL(anchor.href),host=u.hostname;
            if(u.protocol!=='https:'||u.username||u.password||u.port||u.search||u.href.length>2048||
                !host.includes('.')||host.endsWith('.')||/^[\d.]+$/.test(host)||host.includes(':')||
                /(?:^|\.)(?:local|localhost|internal|intranet|lan|onion|invalid|test|example)$/i.test(host)||
                /(?:slideshare|scribd|sscdn|everand)/i.test(host)||
                blocked.test(decodeURIComponent(u.pathname))||! /\.(?:pdf|docx|pptx|txt|png|jpe?g)$/i.test(u.pathname))continue;
            u.hash='';
            if(!links.includes(u.href))links.push(u.href);
        }catch{}
    }
    return {status:'ready',pageUrl:location.href,links};
}

export function validatePublicFile(value){
    try{
        const u=new URL(value);
        if(u.protocol!=='https:'||u.username||u.password||u.port||u.search||u.hash||u.href.length>2048||
            !u.hostname.includes('.')||u.hostname.endsWith('.')||/^[\d.]+$/.test(u.hostname)||u.hostname.includes(':')||
            /(?:^|\.)(?:local|localhost|internal|intranet|lan|onion|invalid|test|example)$/i.test(u.hostname)||
            /(?:slideshare|scribd|sscdn|everand)/i.test(u.hostname)||
            /(?:^|\/)(?:embed|embeds|preview|reader|read|api|login|log-in|sign-in|signin|signup|subscribe|subscription|checkout|account|captcha|challenge|paywall)(?:\/|$)/i.test(decodeURIComponent(u.pathname))||
            !/\.(?:pdf|docx|pptx|txt|png|jpe?g)$/i.test(u.pathname))return null;
        return u.href;
    }catch{return null}
}
