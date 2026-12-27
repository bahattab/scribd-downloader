"""Observe ordinary, anonymous Scribd UI controls on public-domain test pages.

No account, previous cookies, headers, tokens, hidden endpoints, entitlement
changes, or CAPTCHA interaction are used. A displayed download initiation is
not proof a document was saved. The actual engine's download/format checks are
in live_smoke.py. Keep only bounded first-party top-frame navigation metadata
in the published HAR; Playwright's intermediate HAR is temporary and omits all
response contents.
"""
from __future__ import annotations

import argparse
import json
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

DOCUMENTS = (
    "https://www.scribd.com/document/202897220/The-Constitution-of-the-United-States-With-Amendments",
    "https://www.scribd.com/document/310912574/Luther-v-Borden-48-U-S-1-1849",
)
HOSTS = {"scribd.com", "www.scribd.com"}
PUBLIC_PATHS = {urlsplit(url).path for url in DOCUMENTS}
# Never include arbitrary route segments, redirect parameters, or auth tokens
# in CI artifacts. An unknown first-party path is explicitly redacted.
SAFE_ROUTE = re.compile(r"^/(?:login|log-in|signin|sign-in|signup|sign-up|register|subscribe|subscriptions?|access-denied|account/sign-in)/?$", re.I)
DOWNLOAD_NAME = re.compile(r"^download(?: (?:this document|document|file|pdf|now))?$", re.I)
GATES = {
    "captcha_or_challenge": re.compile(r"verify (?:that )?you(?: are|'re) (?:a )?human|verify you are human|captcha|not a robot|checking your browser|security verification|just a moment|enable javascript and cookies to continue", re.I),
    "access_denied": re.compile(r"access denied|request blocked|page is unavailable|access is restricted", re.I),
    "login_required": re.compile(r"(?:log\s*in|sign\s*in|sign\s*up|create an account)\s+(?:for free\s+)?(?:to (?:download|continue|access)|before (?:downloading|continuing))|(?:download|continue)\s+(?:requires|with)\s+(?:a |an )?(?:log\s*in|account|sign\s*in)", re.I),
    "subscription_required": re.compile(r"(?:subscribe|start (?:your )?(?:free )?trial|upgrade|become a member)\s+(?:now\s+)?to\s+(?:download|continue|access)|(?:download|access)\s+(?:requires|with)\s+(?:a |an )?(?:subscription|premium membership)|unlock (?:this|the) document", re.I),
}
ALLOWED_HOST = re.compile(r"^https://(?:www\.)?scribd\.com(?:/|$)", re.I)
MAX_ENTRIES = 64


def safe_url(url):
    """Keep only public known paths and the schemes/hosts of first-party URLs."""
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname not in HOSTS:
            return None
        if parsed.username or parsed.password or parsed.port not in (None, 443):
            return None
        path = parsed.path or "/"
        if path not in PUBLIC_PATHS and path != "/" and not SAFE_ROUTE.fullmatch(path):
            path = "/_redacted_path"
        return urlunsplit(("https", parsed.hostname, path, "", ""))
    except ValueError:
        return None


def gate_state(page):
    """Detect explicit access restrictions, not generic navigation/login links."""
    path = urlsplit(page.url).path.lower()
    if re.search(r"/(?:login|log-in|signin|sign-in|signup|sign-up|register)(?:/|$)", path):
        return "login_required"
    if re.search(r"/(?:subscribe|subscriptions?)(?:/|$)", path):
        return "subscription_required"
    # Read only enough visible text to notice explicit gate phrases; never emit it.
    fragments = []
    try:
        fragments.append(page.title()[:250])
        for dialog in page.get_by_role("dialog").all()[:4]:
            if dialog.is_visible():
                fragment = dialog.inner_text(timeout=1200)[:5000]
                # A visible authentication/trial dialog can have only button labels.
                if re.search(r"log\s*in|sign\s*in|sign\s*up|create an account", fragment, re.I):
                    return "login_required"
                if re.search(r"free trial|subscribe|subscription|upgrade", fragment, re.I):
                    return "subscription_required"
                fragments.append(fragment)
        fragments.append(page.locator("body").inner_text(timeout=2000)[:12000])
        for frame in page.frames[:12]:
            if frame != page.main_frame and re.search(r"(?:captcha|challenges\.cloudflare\.com|recaptcha)", frame.url, re.I):
                return "captcha_or_challenge"
    except Exception:
        pass
    text = "\n".join(fragments)
    for status, pattern in GATES.items():
        if pattern.search(text):
            return status
    return None


def HAR_entry(raw, request_urls):
    request, response = raw.get("request") or {}, raw.get("response") or {}
    if (request.get("method"), request.get("url")) not in request_urls:
        return None
    url = safe_url(request.get("url", ""))
    if not url:
        return None
    # Build a new entry from selected scalar fields. Never copy headers,
    # cookie/query/post data, content text, server addresses, or vendor fields.
    raw_content = response.get("content") or {}
    mime = str(raw_content.get("mimeType") or "").split(";", 1)[0]
    if not re.fullmatch(r"[a-zA-Z0-9!#$&^_.+*-]+/[a-zA-Z0-9!#$&^_.+*-]+", mime):
        mime = "application/octet-stream"
    # Retain timings only if the browser recorder supplies finite numbers.
    def number(value, fallback=-1):
        if isinstance(value, (int, float)) and -1 <= value <= 1e12:
            return value
        return fallback
    timings = {key: number((raw.get("timings") or {}).get(key))
               for key in ("blocked", "dns", "connect", "ssl", "send", "wait", "receive")}
    status = response.get("status")
    if not isinstance(status, int) or not 0 <= status <= 599:
        status = 0
    start = str(raw.get("startedDateTime", ""))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T[\d:.]+(?:Z|[+-]\d{2}:\d{2})", start):
        return None
    method = request.get("method")
    if method != "GET":
        # Do not capture method/value evidence from unexpected form submissions.
        return None
    protocol = lambda val: val if val in {"HTTP/1.0", "HTTP/1.1", "HTTP/2", "HTTP/3", "h2", "h3"} else ""
    return {
        "startedDateTime": start,
        "time": number(raw.get("time"), 0),
        "request": {"method": method, "url": url,
                    "httpVersion": protocol(request.get("httpVersion")),
                    "headers": [], "cookies": [], "queryString": [],
                    "headersSize": -1, "bodySize": -1},
        "response": {"status": status, "statusText": "",
                     "httpVersion": protocol(response.get("httpVersion")),
                     "headers": [], "cookies": [],
                     "content": {"size": number(raw_content.get("size")), "mimeType": mime},
                     "redirectURL": safe_url(response.get("redirectURL", "")) or "",
                     "headersSize": -1, "bodySize": -1},
        "cache": {},
        "timings": timings,
    }


def observe(browser, url, scratch):
    raw_har = scratch / "raw.har"
    result = {"source": url, "status": "not_observed",
              "download_control_visible": False, "download_clicked": False,
              "download_initiated": False, "download_verified": False}
    requests = set()
    entries = []
    context = browser.new_context(
        accept_downloads=False, service_workers="block",
        record_har_path=raw_har, record_har_content="omit",
        record_har_mode="minimal", record_har_url_filter=ALLOWED_HOST,
        locale="en-US",
    )
    page = context.new_page()

    def capture_request(req):
        try:
            if req.is_navigation_request() and req.frame.parent_frame is None and safe_url(req.url):
                requests.add((req.method, req.url))
        except Exception:
            pass

    context.on("request", capture_request)
    page.on("download", lambda event: result.update(download_initiated=True))
    try:
        response = page.goto(url, wait_until="domcontentloaded", timeout=25000)
        result["navigation_http_status"] = response.status if response else None
        page.wait_for_timeout(1500)
        result["final_url"] = safe_url(page.url)
        if not result["final_url"]:
            result["status"] = "left_first_party"
            return result, entries
        gate = gate_state(page)
        if gate:
            result["status"] = gate
            return result, entries
        if response and response.status >= 400:
            result["status"] = "navigation_http_error"
            return result, entries
        # Locate only ordinary visible, accessible first-party Download actions.
        candidate = None
        for role in ("button", "link"):
            matches = page.get_by_role(role, name=DOWNLOAD_NAME)
            for idx in range(min(matches.count(), 10)):
                item = matches.nth(idx)
                if item.is_visible() and item.is_enabled():
                    if role == "link":
                        href = item.get_attribute("href") or ""
                        # Ordinary post-click auth redirects are not bypassed. Do
                        # not click external or script-backed links.
                        if href.startswith("//") or (href and ":" in href.split("/")[0]
                                                      and not safe_url(href)):
                            continue
                    candidate = item
                    break
            if candidate is not None:
                break
        if candidate is None:
            result["status"] = "no_visible_download_control"
            return result, entries
        result["download_control_visible"] = True
        try:
            # No force, JS event injection or hidden routes.
            candidate.click(timeout=6000)
            result["download_clicked"] = True
        except PlaywrightTimeoutError:
            result["status"] = "download_control_not_actionable"
            return result, entries
        page.wait_for_timeout(3000)
        for current in context.pages[:3]:
            gate = gate_state(current)
            if gate:
                result["status"] = gate
                return result, entries
        result["post_click_url"] = safe_url(page.url)
        if result["download_initiated"]:
            result["status"] = "browser_download_initiated_not_verified"
        else:
            result["status"] = "download_control_clicked_no_file_observed"
    except PlaywrightTimeoutError:
        result["status"] = "navigation_timeout"
    except Exception as error:
        result["status"] = "probe_error"
        result["error_type"] = type(error).__name__
    finally:
        try:
            context.close()
            if raw_har.exists():
                raw = json.loads(raw_har.read_text(encoding="utf-8"))
                for entry in raw.get("log", {}).get("entries", []):
                    clean = HAR_entry(entry, requests)
                    if clean and len(entries) < MAX_ENTRIES:
                        entries.append(clean)
        finally:
            raw_har.unlink(missing_ok=True)
            result["recorded_first_party_navigation_entries"] = len(entries)
    return result, entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--har", type=Path, required=True)
    args = parser.parse_args()
    report = {"anonymous": True, "no_prior_session": True,
              "scope": "ordinary visible Scribd navigation and one official Download click per page",
              "material_saved": False, "results": []}
    har = {"log": {"version": "1.2",
                   "creator": {"name": "Scribd browser probe (sanitized Playwright capture)", "version": "1"},
                   "entries": []}}
    try:
        with tempfile.TemporaryDirectory() as temp, sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                for index, url in enumerate(DOCUMENTS):
                    scratch = Path(temp) / str(index)
                    scratch.mkdir()
                    result, entries = observe(browser, url, scratch)
                    report["results"].append(result)
                    har["log"]["entries"].extend(entries[:MAX_ENTRIES - len(har["log"]["entries"])])
            finally:
                browser.close()
    except Exception as error:
        report["probe_error_type"] = type(error).__name__
    report["har_entries"] = len(har["log"]["entries"])
    report["probe_completed"] = len(report["results"]) == len(DOCUMENTS)
    for path, payload in ((args.report, report), (args.har, har)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=True, allow_nan=False), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True), flush=True)
    # Access restrictions are meaningful observations, not a failed harness.
    return 0 if report["probe_completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
