"""Exercise the real browser UI, packaged engine and official discovery.

Examples:
    python tests/browser_smoke.py --screenshots qa/browser
    python tests/browser_smoke.py --exe dist/FreeScribdDownloader.exe --screenshots qa/browser

Requires playwright and 'python -m playwright install chromium'.
Local fixtures and a reviewed public arXiv publication are converted; fake
external URL jobs are added paused and cancelled without ever acquiring them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from email.utils import parsedate_to_datetime
import re
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from urllib.request import urlopen
from zipfile import ZipFile

from playwright.sync_api import expect, sync_playwright
from PIL import Image
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(fn, label, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(0.15)
    raise AssertionError(f"Timed out: {label}")


def run_test(args, scratch, out, report):
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    data = scratch / "data"
    downloads = scratch / "downloads"
    downloads.mkdir()
    env = os.environ.copy()
    env.update(HOME=str(scratch), USERPROFILE=str(scratch))
    command = ([str(args.exe.resolve())] if args.exe else
               [sys.executable, str(ROOT / "app.py")])
    command += ["--data-dir", str(data), "--port", str(port), "--no-browser"]
    log = out / "engine.log"

    def api(path):
        with urlopen(url + path, timeout=3) as response:
            return json.load(response)

    def health():
        if proc.poll() is not None:
            raise AssertionError(f"Engine exited early: {proc.returncode}")
        try:
            return api("/api/health")
        except (OSError, ValueError):
            return None

    def jobs():
        return api("/api/state")["jobs"]

    def find_job(job_id):
        return next((job for job in jobs() if job["id"] == job_id), None)

    def await_jobs(predicate, label):
        def check():
            current = jobs()
            return current if predicate(current) else None
        return wait_until(check, label)

    def await_settings(values):
        def check():
            settings = api("/api/state")["settings"]
            return all(settings.get(key) == value for key, value in values.items())
        wait_until(check, f"settings {values}")

    def record(step):
        report["steps"].append(step)
        print("PASS:", step, flush=True)

    def verify_outputs(job, expected, marker):
        assert job["status"] == "Completed", job
        assert {entry["format"] for entry in job["outputs"]} == expected, job
        assert job["progress"] == 100, job
        files = {}
        for entry in job["outputs"]:
            path = Path(entry["path"])
            assert path.parent.resolve() == downloads.resolve(), path
            payload = path.read_bytes()
            assert len(payload) == entry["bytes"] > 0, entry
            if entry["format"] == "pdf":
                assert payload.startswith(b"%PDF-"), path
            elif entry["format"] == "docx":
                with ZipFile(path) as archive:
                    assert archive.testzip() is None, path
                    assert "[Content_Types].xml" in archive.namelist(), path
                    assert marker in archive.read("word/document.xml").decode("utf-8"), path
            elif entry["format"] == "txt":
                assert marker in payload.decode("utf-8"), path
            report["files"].append({"name": path.name, "format": entry["format"],
                                    "bytes": len(payload),
                                    "sha256": hashlib.sha256(payload).hexdigest()})
            files[entry["format"]] = path
        return files

    with log.open("wb") as logfile:
        proc = subprocess.Popen(command, cwd=ROOT, env=env,
                                stdout=logfile, stderr=subprocess.STDOUT)
        try:
            report["health"] = wait_until(health, "HTTP engine health")
            record("Engine starts; actual app reports healthy")
            with sync_playwright() as playwright:
                launch = {"headless": True}
                if args.chromium:
                    launch["executable_path"] = str(args.chromium.resolve())
                browser = playwright.chromium.launch(**launch)
                context = browser.new_context(viewport={"width": 1536, "height": 1000},
                                              device_scale_factor=1, accept_downloads=True)
                page = context.new_page()
                page.set_default_timeout(15_000)
                errors = report["browser_errors"]
                shutting_down = [False]

                def record_error(message):
                    if not shutting_down[0]:
                        errors.append(str(message))


                # The historical episode can legitimately disappear from a publisher's
                # rolling RSS catalog. Only that exact, asserted HTTP 400 is expected.
                historic_preview = [False]
                def record_console(message):
                    if message.type != "error":
                        return
                    if (historic_preview[0] and "400" in message.text and
                            message.location.get("url", "").endswith("/api/podcast-preview")):
                        return
                    record_error(message.text)

                page.on("pageerror", record_error)
                page.on("console", record_console)
                page.on("dialog", lambda dialog: dialog.accept())
                try:
                    page.goto(url, wait_until="domcontentloaded")
                    expect(page.locator("#statusNav [data-key='all']")).to_be_visible()
                    assert page.title() == "Free Scribd Downloader"
                    if page.locator("html").get_attribute("lang") != "en":
                        page.locator("#lang").click()
                    expect(page.locator("html")).to_have_attribute("lang", "en")
                    expect(page.locator("html")).to_have_attribute("dir", "ltr")
                    expect(page.locator("#viewTitle")).to_have_text("All downloads")
                    await_settings({"language": "en"})
                    expect(page.locator("#empty")).to_be_visible()
                    record("English UI loads and empty queue is visible")

                    page.locator("#settings").click()
                    expect(page.locator("#settingsDialog")).to_be_visible()
                    page.locator("#settingFolder").fill(str(downloads))
                    page.locator("#workers").fill("3")
                    page.locator("#rate").fill("128")
                    page.locator("#retries").fill("2")
                    page.locator("#settingsForm button[type=submit]").click()
                    expect(page.locator("#settingsDialog")).not_to_be_visible()
                    await_settings({"folder": str(downloads.resolve()), "workers": 3,
                                    "rate": 128, "retries": 2})
                    page.locator("#settings").click()
                    expect(page.locator("#workers")).to_have_value("3")
                    expect(page.locator("#rate")).to_have_value("128")
                    expect(page.locator("#retries")).to_have_value("2")
                    page.screenshot(path=str(out / "01-settings.png"))
                    page.locator("[data-close=settingsDialog]").last.click()
                    record("Settings save and reopen with the chosen values")

                    page.locator("#menuDemo").click()
                    await_jobs(lambda js: len(js) == 1 and js[0]["status"] == "Completed",
                               "local demo conversion PDF/DOCX/TXT")
                    demo = jobs()[0]
                    demo_files = verify_outputs(demo, {"pdf", "docx", "txt"},
                                                "Original sample content.")
                    expect(page.locator("#rows tr")).to_have_count(1)
                    page.locator(f"#rows tr[data-id='{demo['id']}']").click()
                    page.locator("[data-tab=files]").click()
                    expect(page.locator("#detailBody .file-row")).to_have_count(3)
                    record("One-click local demo produces genuine PDF, DOCX and TXT; files tab lists all")

                    page.locator("#add").click()
                    expect(page.locator("#addDialog")).to_be_visible()
                    page.locator("#links").fill(
                        "https://example.org/qa-alpha.pdf\nhttps://example.org/qa-beta.pdf")
                    page.locator("#jobCategory").fill("Remote queue only")
                    for fmt in ("pdf", "docx", "pptx", "txt"):
                        (page.locator(f"input[name=fmt][value={fmt}]").check()
                         if fmt == "pdf" else
                         page.locator(f"input[name=fmt][value={fmt}]").uncheck())
                    expect(page.locator("#authorized")).to_have_count(0)
                    page.locator("#addPaused").check()
                    page.locator("#submitAdd").click()
                    expect(page.locator("#addDialog")).not_to_be_visible()
                    current = await_jobs(lambda js: len(js) == 3 and
                                         all(j["status"] == "Paused" for j in js
                                             if j["sourceType"] == "url"), "bulk add paused")
                    remote = [j for j in current if j["sourceType"] == "url"]
                    assert len(remote) == 2
                    assert all(j["attempt"] == 0 and not j["outputs"] for j in remote)
                    expect(page.locator("#rows tr")).to_have_count(3)
                    record("Two-link bulk queue submission creates paused, unattempted jobs")

                    page.locator("#statusNav [data-key=paused]").click()
                    expect(page.locator("#rows tr")).to_have_count(2)
                    expect(page.locator("#viewTitle")).to_have_text("Paused")
                    page.locator("#search").fill("qa-beta")
                    expect(page.locator("#rows tr")).to_have_count(1)
                    page.locator("#search").clear()
                    page.locator("#categoryNav [data-key='Remote queue only']").click()
                    expect(page.locator("#rows tr")).to_have_count(2)
                    page.locator("#formatNav [data-key=docx]").click()
                    expect(page.locator("#rows tr")).to_have_count(1)
                    page.locator("#statusNav [data-key=all]").click()
                    page.locator(f"#rows tr[data-id='{remote[1]['id']}']").click()
                    page.locator("[data-action=priority][data-value='1']").click()
                    await_jobs(lambda js: any(j["id"] == remote[1]["id"] and
                                               j["priority"] == 1 for j in js),
                               "increase priority")
                    expect(page.locator("#rows tr").first).to_have_attribute(
                        "data-id", remote[1]["id"])
                    page.locator("[data-action=priority][data-value='-1']").click()
                    await_jobs(lambda js: any(j["id"] == remote[1]["id"] and
                                               j["priority"] == 0 for j in js),
                               "decrease priority")
                    page.locator("#categoryNav [data-key='Remote queue only']").click()
                    page.locator("#selectAll").check()
                    page.locator("[data-action=cancel]").click()
                    await_jobs(lambda js: all(j["status"] == "Cancelled" and j["attempt"] == 0
                                               for j in js if j["sourceType"] == "url"),
                               "cancel both without acquisition")
                    record("Status/format/category/search filters, priority order, select all and cancel")

                    local_txt = scratch / "QA original.txt"
                    marker = "Original browser smoke test document"
                    local_txt.write_text(marker + "\nSecond line.\n", encoding="utf-8")
                    page.locator("#import").click()
                    expect(page.locator("#importArea")).to_be_visible()
                    page.locator("#importFile").set_input_files(
                        [str(local_txt), str(demo_files["pdf"])])
                    page.locator("#jobCategory").fill("Original QA imports")
                    page.locator("input[name=fmt][value=pdf]").uncheck()
                    page.locator("input[name=fmt][value=docx]").check()
                    page.locator("input[name=fmt][value=txt]").check()
                    expect(page.locator("#authorized")).to_have_count(0)
                    page.locator("#addPaused").check()
                    page.locator("#submitAdd").click()
                    expect(page.locator("#addDialog")).not_to_be_visible()
                    current = await_jobs(lambda js: len(js) == 5 and
                                         sum(j["status"] == "Paused" for j in js) == 2,
                                         "bulk local import in paused state")
                    imported = [j for j in current if j["category"] == "Original QA imports"]
                    assert len(imported) == 2 and all(j["sourceType"] == "local" for j in imported)
                    page.locator("#pauseAll").click()
                    await_settings({"globalPaused": True})
                    page.locator("#resumeAll").click()
                    await_settings({"globalPaused": False})
                    current = await_jobs(lambda js: sum(j["status"] == "Completed" for j in js) == 3,
                                         "bulk local import conversions")
                    for job in current:
                        if job["category"] == "Original QA imports":
                            verify_outputs(job, {"docx", "txt"},
                                           marker if job["source"].endswith(".txt")
                                           else "Original sample content.")
                    assert all(j["attempt"] == 0 for j in current if j["sourceType"] == "url")
                    expect(page.locator("#completeMetric")).to_have_text("3")
                    record("Global pause/resume processes two imported documents, with genuine output contents")

                    page.locator("#statusNav [data-key=all]").click()
                    expect(page.locator("#rows tr")).to_have_count(5)
                    page.locator(f"#rows tr[data-id='{demo['id']}']").click()
                    page.locator("[data-tab=general]").click()
                    page.screenshot(path=str(out / "02-english.png"))
                    page.locator("[data-tab=speed]").click()
                    expect(page.locator("#speedCanvas")).to_be_visible()
                    page.locator("[data-tab=log]").click()
                    expect(page.locator("#detailBody .log-row").first).to_be_visible()
                    page.locator("[data-tab=files]").click()
                    expect(page.locator("#detailBody .file-row")).to_have_count(3)
                    with page.expect_download() as download:
                        page.locator("#menuExport").click()
                    exported = out / "queue-export.json"
                    download.value.save_as(str(exported))
                    assert len(json.loads(exported.read_text(encoding="utf-8"))) == 5
                    record("Details, files, log, speed chart and queue export function")

                    page.locator("#lang").click()
                    expect(page.locator("html")).to_have_attribute("lang", "ar")
                    expect(page.locator("html")).to_have_attribute("dir", "rtl")
                    expect(page.locator("#viewTitle")).to_have_text(re.compile("[\u0600-\u06ff]"))
                    await_settings({"language": "ar"})
                    page.screenshot(path=str(out / "03-arabic.png"))
                    page.locator("#theme").click()
                    expect(page.locator("body")).to_have_class(re.compile(r"\bdark\b"))
                    await_settings({"theme": "dark"})
                    # The class alone does not prove the palette is readable.
                    contrast = page.evaluate("""() => {
                      const rgb = text => text.match(/\\d+/g).slice(0, 3).map(Number);
                      const luminance = c => c.map(x => {const v=x/255;
                        return v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4;
                      }).reduce((a,v,i)=>a+v*[0.2126,0.7152,0.0722][i],0);
                      const ratio = (fg,bg) => {const a=luminance(rgb(fg)),b=luminance(rgb(bg));
                        return (Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);};
                      const body=getComputedStyle(document.body);
                      const row=getComputedStyle(document.querySelector('#rows tr'));
                      const menu=getComputedStyle(document.querySelector('.menu'));
                      const menuText=getComputedStyle(document.querySelector('.menu button'));
                      return {body:ratio(body.color,body.backgroundColor),
                        row:ratio(row.color,body.backgroundColor),
                        menu:ratio(menuText.color,menu.backgroundColor)};
                    }""")
                    assert all(value >= 4.5 for value in contrast.values()), contrast
                    report["dark_contrast"] = contrast
                    record("Dark theme foreground and canvas contrast pass regression check")
                    page.screenshot(path=str(out / "04-arabic-dark.png"))
                    page.reload(wait_until="domcontentloaded")
                    expect(page.locator("html")).to_have_attribute("lang", "ar")
                    expect(page.locator("body")).to_have_class(re.compile(r"\bdark\b"))
                    expect(page.locator("#rows tr")).to_have_count(5)
                    record("Arabic RTL and dark theme render and persist through reload")

                    # Exercise the actual installed application's explicit alternate-edition UI.
                    page.locator("#add").click()
                    page.locator("#links").fill("https://www.scribd.com/document/202897220/The-Constitution-of-the-United-States-With-Amendments")
                    page.locator("#useOfficial").check()
                    expect(page.locator("#officialPreview")).to_contain_text("Congress.gov")
                    expect(page.locator("#officialPreview a")).to_have_attribute("href", re.compile(r"https://constitution\.congress\.gov/"))
                    expect(page.locator("#authorized")).to_have_count(0)
                    page.locator("#addPaused").check()
                    page.locator("#submitAdd").click()
                    await_jobs(lambda js: len(js)==6 and any(j.get("sourceType")=="official" for j in js), "official edition enqueued")
                    official=next(j for j in jobs() if j.get("sourceType")=="official")
                    assert official["status"]=="Paused" and not official["identityVerified"] and not official["official"]["exactScribdFile"]
                    page.locator(f"#rows tr[data-id='{official['id']}']").click()
                    page.locator("[data-tab=general]").click()
                    expect(page.locator("#detailBody")).to_contain_text("Congress.gov")
                    expect(page.locator("#detailBody")).to_contain_text("constitution.congress.gov")
                    expect(page.locator("[data-open=official]")).to_be_visible()
                    page.screenshot(path=str(out / "05-official-edition.png"))
                    page.locator("[data-action=remove]").first.click()
                    await_jobs(lambda js: len(js)==5, "remove paused official QA job")
                    record("Explicit official edition preview, provenance and queue metadata verified")
                    page.locator("#add").click()
                    page.locator("#links").fill("https://www.scribd.com/document/807251946/1706-03762v1")
                    for fmt in ("pdf","docx","pptx","txt"):
                        page.locator(f"input[name=fmt][value={fmt}]").check()
                    page.locator("#useOfficial").check()
                    expect(page.locator("#officialPreview")).to_be_visible()
                    expect(page.locator("#authorized")).to_have_count(0)
                    page.locator("#addPaused").check()
                    page.locator("#submitAdd").click()
                    await_jobs(lambda js: len(js)==6 and any(j.get("official",{}).get("matchScope")=="pending" for j in js), "dynamic official discovery enqueued")
                    pending=next(j for j in jobs() if j.get("official",{}).get("matchScope")=="pending")
                    assert pending["status"]=="Paused" and not pending["identityVerified"] and not pending["official"]["url"]
                    page.locator(f"#rows tr[data-id='{pending['id']}']").click()
                    page.locator("[data-tab=general]").click()
                    expect(page.locator("[data-open=official]")).to_have_count(0)
                    page.screenshot(path=str(out / "06-auto-discovery-pending.png"))
                    page.locator("[data-action=resume]").first.click()
                    wait_until(lambda: find_job(pending['id'])["status"] in {"Unavailable","Completed"}, "actual discovery result",timeout=75)
                    found=find_job(pending['id'])
                    if found["status"]=="Unavailable":
                        assert not found["outputs"] and not found["identityVerified"]
                        match=[i for i,c in enumerate(found["candidates"]) if c.get("identifier")=="1706.03762v1" and c.get("title")=="Attention Is All You Need" and c.get("canConfirm")]
                        assert len(match)==1, found
                        expect(page.locator(f"[data-open=confirm-{match[0]}]")).to_be_visible()
                        expect(page.locator("#detailBody")).to_contain_text("Attention Is All You Need")
                        page.screenshot(path=str(out / "07-discovery-confirmation.png"))
                        page.locator(f"[data-open=confirm-{match[0]}]").click()
                        wait_until(lambda: find_job(pending['id'])["status"]=="Completed", "confirmed official PDF",timeout=100)
                    found=find_job(pending['id'])
                    assert found["identityVerified"] and found["official"]["identifier"]=="1706.03762v1"
                    assert not found["official"]["exactScribdFile"] and found["official"]["identityBasis"]!="identifier_from_link"
                    assert set(o["format"] for o in found["outputs"])=={"pdf","docx","pptx","txt"}
                    for output in found["outputs"]:
                        assert Path(output["path"]).is_file() and Path(output["path"]).stat().st_size>0
                    expect(page.locator("[data-open=official]")).to_be_visible()
                    page.screenshot(path=str(out / "08-discovery-verified.png"))
                    page.locator("[data-action=remove]").first.click()
                    await_jobs(lambda js: len(js)==5, "remove completed search job")
                    record("Installed UI discovers an uncatalogued arXiv record, requires confirmation when uncorroborated, and saves the verified PDF")

                    # Verify the real file-picker, page ordering, API and generated PDF
                    # using two synthetic, user-owned images; no remote page extraction.
                    old_jpg = scratch / "QA-first-chosen.jpg"
                    new_png = scratch / "QA-second-chosen.png"
                    with Image.new("RGB", (35, 60), "blue") as image:
                        image.save(old_jpg, "JPEG")
                    with Image.new("RGBA", (52, 30), (255, 0, 0, 255)) as image:
                        image.save(new_png, "PNG")
                    page.locator("#images").click()
                    expect(page.locator("#imageDialog")).to_be_visible()
                    page.locator("#imageFiles").set_input_files([str(old_jpg), str(new_png)])
                    expect(page.locator("#imageList .image-row")).to_have_count(2)
                    expect(page.locator("#imageList .image-row").first).to_contain_text(old_jpg.name)
                    page.locator("#imageList .image-row").first.locator(".image-actions button").nth(1).click()
                    expect(page.locator("#imageList .image-row").first).to_contain_text(new_png.name)
                    page.locator("#imageTitle").fill("Original ordered image QA")
                    page.locator("#imageAuthorized").check()
                    page.locator("#imagePaused").uncheck()
                    page.screenshot(path=str(out / "09-local-images.png"))
                    page.locator("#imageSubmit").click()
                    expect(page.locator("#imageDialog")).not_to_be_visible()
                    current = await_jobs(lambda js: len(js) == 6 and
                                         any(j["category"] == "Local images" and j["status"] == "Completed" for j in js),
                                         "actual local snapshot PDF import")
                    image_job = next(j for j in current if j["category"] == "Local images")
                    assert image_job["sourceType"] == "local" and image_job["formats"] == ["pdf"], image_job
                    image_pdf = verify_outputs(image_job, {"pdf"}, "")["pdf"]
                    reader = PdfReader(str(image_pdf))
                    assert len(reader.pages) == 2
                    assert all(not pdf_page.extract_text() and len(pdf_page.images) == 1 for pdf_page in reader.pages)
                    first_image, second_image = [pdf_page.images[0].image for pdf_page in reader.pages]
                    assert first_image.size == (52, 30) and second_image.size == (35, 60)
                    r, g, b = first_image.convert("RGB").getpixel((5, 5))
                    assert r > 240 and g < 20 and b < 20
                    r, g, b = second_image.convert("RGB").getpixel((5, 5))
                    assert r < 20 and g < 20 and b > 240
                    report["local_images"] = {"verified": True, "pages": 2, "order": [new_png.name, old_jpg.name],
                                              "dimensions": [list(first_image.size), list(second_image.size)],
                                              "no_extractable_text": True}
                    page.locator(f"#rows tr[data-id='{image_job['id']}']").click()
                    page.locator("[data-tab=files]").click()
                    expect(page.locator("#detailBody .file-row")).to_have_count(1)
                    page.locator("[data-action=remove]").first.click()
                    await_jobs(lambda js: len(js) == 5, "remove completed image QA job")
                    record("Installed UI imports two local images, respects reordered pages, and saves an image-only PDF")

                    # Real RSS preview via the installed engine. Queue only a paused
                    # episode, and do not redownload any MP3; media_live separately
                    # verifies actual public spoken-word audio acquisition.
                    historical_url = ("https://www.everand.com/podcast/731670963/"
                                      "Sunday-Pick-How-to-care-for-the-people-who-take-care-of-us-w-Ai-jen-Poo")
                    show_url = "https://www.everand.com/podcast-show/414106971/TED-Talks-Daily"
                    historical_title = "Sunday Pick: How to care for the people who take care of us (w/ Ai-jen Poo)"
                    def pod_norm(value):
                        return " ".join(re.findall(r"\w+", value.casefold()))

                    page.locator("#podcast").click()
                    expect(page.locator("#podcastDialog")).to_be_visible()
                    page.locator("#podcastUrl").fill(historical_url)
                    historic_preview[0] = True
                    with page.expect_response(lambda r: r.url == url + "/api/podcast-preview" and
                                              r.request.method == "POST", timeout=90_000) as resp:
                        page.locator("#podcastPreviewBtn").click()
                    preview_response = resp.value
                    historical = preview_response.status == 200
                    preview_data = preview_response.json()
                    if not historical:
                        # Do not silently substitute a newer episode for the historic
                        # request. Only the exact fail-closed "not identifiable" case
                        # is accepted; the fallback is a separate show-preview check.
                        assert preview_response.status == 400 and "not identifiable" in preview_data.get("error", ""), preview_data
                        expect(page.locator("#podcastResults")).not_to_be_visible()
                        expect(page.locator("#podcastSubmit")).to_be_disabled()
                        expect(page.locator("#podcastError")).not_to_have_text("")
                        report["historical_podcast_preview"] = {
                            "available": False, "reason": preview_data["error"], "substitute_downloaded": False}
                        record("Historical RSS episode unavailable; installed UI refuses to substitute")
                        page.locator("#podcastUrl").fill(show_url)
                        with page.expect_response(lambda r: r.url == url + "/api/podcast-preview" and
                                                  r.request.method == "POST", timeout=90_000) as resp:
                            page.locator("#podcastPreviewBtn").click()
                        assert resp.value.status == 200, resp.value.json()
                        preview_data = resp.value.json()
                    historic_preview[0] = False
                    assert pod_norm(preview_data["title"]) == "ted talks daily"
                    assert pod_norm(preview_data["publisher"]) in {"ted", "ted talks", "ted talks daily"}
                    assert preview_data["feed"].startswith("https://")
                    assert preview_data["total"] == len(preview_data["episodes"]) > 0
                    if historical:
                        assert preview_data["total"] == 1, preview_data
                        chosen = preview_data["episodes"][0]
                        assert pod_norm(chosen["title"]) == pod_norm(historical_title), chosen
                        assert parsedate_to_datetime(chosen["date"]).date().isoformat() == "2024-05-12"
                        report["historical_podcast_preview"] = {"available": True, "title": chosen["title"],
                                                                "date": chosen["date"], "substitute_downloaded": False}
                    else:
                        # Current spoken-word show item; paused purely to test queue.
                        spoken = re.compile(r"\b(?:how|why|what|which|can|should|science|health|research|earth|climate|work|life|world|brain|technology|future|learn|people)\b", re.I)
                        music = re.compile(r"\b(?:music|song|singer|singing|orchestra|concert|playlist|album|musical|musician|opera|soundtrack|jazz|symphony|choir|guitar|violin|piano)\b", re.I)
                        chosen = next(ep for ep in preview_data["episodes"]
                                      if spoken.search(ep["title"]) and not music.search(ep["title"]))
                    expect(page.locator("#podcastResults")).to_be_visible()
                    expect(page.locator("#podFeedTitle")).to_have_text(preview_data["title"])
                    expect(page.locator("#podFeedLink")).to_have_attribute("href", preview_data["feed"])
                    if preview_data["total"] > 25:
                        expect(page.locator("#podEpisodeList [data-episode]")).to_have_count(25)
                        page.locator("#podNext").click()
                        expect(page.locator("#podPageLabel")).to_contain_text("2 /")
                        page.locator("#podPrev").click()
                    page.locator("#podFilter").fill(chosen["title"])
                    page.locator(f"#podEpisodeList [data-episode='{chosen['index']}']").check()
                    expect(page.locator("#podSelected")).to_contain_text("1 / 100")
                    page.locator("#podcastAuthorized").check()
                    page.locator("#podcastPaused").check()
                    page.screenshot(path=str(out / "10-podcast-preview.png"))
                    page.locator("#podcastSubmit").click()
                    expect(page.locator("#podcastDialog")).not_to_be_visible()
                    current = await_jobs(lambda js: len(js) == 6 and any(j["sourceType"] == "podcast" for j in js),
                                         "actual paused podcast queue item")
                    podcast = next(j for j in current if j["sourceType"] == "podcast")
                    assert podcast["status"] == "Paused" and podcast["attempt"] == 0 and not podcast["outputs"]
                    assert podcast["formats"] == ["mp3"]
                    spec = podcast["podcast"]
                    assert spec["title"] == chosen["title"] and spec["date"] == chosen["date"]
                    assert spec["feed"] == preview_data["feed"] and spec["publisher"] == preview_data["publisher"]
                    assert spec["url"].startswith("https://")
                    page.locator("#formatNav [data-key=mp3]").click()
                    expect(page.locator("#rows tr")).to_have_count(1)
                    page.locator(f"#rows tr[data-id='{podcast['id']}']").click()
                    page.locator("[data-tab=general]").click()
                    expect(page.locator("#detailBody")).to_contain_text(spec["feed"])
                    expect(page.locator("#detailBody")).to_contain_text(spec["publisher"])
                    expect(page.locator("#detailBody")).to_contain_text(spec["url"])
                    expect(page.locator("[data-open=feed]")).to_be_visible()
                    page.screenshot(path=str(out / "11-podcast-details.png"))
                    page.locator("[data-action=remove]").first.click()
                    await_jobs(lambda js: len(js) == 5, "remove paused podcast QA job")
                    page.locator("#statusNav [data-key=all]").click()
                    report["podcast_ui"] = {"verified": True, "source": "historical" if historical else "rolling show",
                                            "title": chosen["title"], "date": chosen["date"], "feed": spec["feed"],
                                            "publisher": spec["publisher"], "preview_total": preview_data["total"],
                                            "selected": 1, "queued_paused": True, "acquisition_attempts": 0}
                    record("Installed UI previews public RSS, selects one specific episode, displays provenance, and queues it paused")

                    # Dynamic Everand show that is not a curated ID: all-episode
                    # action must target the publisher's whole public archive,
                    # regardless of current search or page. Pause all to avoid
                    # repeating the complete archive download in everand_live.py.
                    dynamic_show = "https://www.everand.com/podcast-show/679038712/The-Kids-of-Rutherford-County"
                    page.locator("#podcast").click()
                    expect(page.locator("#podcastDialog")).to_be_visible()
                    page.locator("#podcastUrl").fill(dynamic_show)
                    with page.expect_response(lambda r: r.url == url + "/api/podcast-preview" and
                                              r.request.method == "POST", timeout=120_000) as resp:
                        page.locator("#podcastPreviewBtn").click()
                    assert resp.value.status == 200, resp.value.json()
                    dynamic_preview = resp.value.json()
                    assert pod_norm(dynamic_preview["title"]) == "the kids of rutherford county"
                    assert pod_norm(dynamic_preview["publisher"]) == "serial productions the new york times"
                    all_count = dynamic_preview.get("bulkTotal", dynamic_preview["total"])
                    assert all_count > 0 and len(dynamic_preview["episodes"]) >= all_count
                    expect(page.locator("#podcastResults")).to_be_visible()
                    expect(page.locator("#podFeedLink")).to_have_attribute("href", dynamic_preview["feed"])
                    page.locator("#podFilter").fill("qa-no-matching-episode-zzxxyy")
                    expect(page.locator("#podEpisodeList [data-episode]")).to_have_count(0)
                    page.locator("#podcastAuthorized").check()
                    page.locator("#podcastPaused").check()
                    candidate_confirmation = dynamic_preview.get("identityConfirmationRequired") is True
                    if candidate_confirmation:
                        expect(page.locator("#podIdentityConfirmation")).to_be_visible()
                        expect(page.locator("#podcastSubmitAll")).to_be_disabled()
                        page.locator("#podcastIdentityConfirmed").check()
                    page.screenshot(path=str(out / "12-podcast-all-preview.png"))
                    page.locator("#podcastSubmitAll").click()
                    expect(page.locator("#podcastDialog")).not_to_be_visible(timeout=30_000)
                    current = await_jobs(lambda js: len(js) == 5 + all_count and
                                         sum(j["sourceType"] == "podcast" for j in js) == all_count,
                                         "all eligible podcast episodes enqueued")
                    batch = [j for j in current if j["sourceType"] == "podcast"]
                    assert all(j["status"] == "Paused" and j["attempt"] == 0 and not j["outputs"]
                               and j["podcast"]["feed"] == dynamic_preview["feed"] for j in batch)
                    assert len({j["podcast"]["guid"] for j in batch}) == all_count
                    if candidate_confirmation:
                        assert all(j["podcast"].get("identityConfirmed") is True for j in batch)
                    page.locator("#formatNav [data-key=mp3]").click()
                    expect(page.locator("#selectAll")).to_be_visible()
                    page.locator("#selectAll").check()
                    page.screenshot(path=str(out / "13-podcast-all-queue.png"))
                    page.locator("[data-action=remove]").first.click()
                    await_jobs(lambda js: len(js) == 5, "remove paused all-feed QA jobs")
                    page.locator("#statusNav [data-key=all]").click()
                    report["podcast_all_ui"] = {"verified":True,"source":dynamic_show,
                         "show":dynamic_preview["title"],"publisher":dynamic_preview["publisher"],
                         "feed":dynamic_preview["feed"],"queued":all_count,"attempts":0,
                         "queue_ignored_search_filter":True,"candidate_confirmation":candidate_confirmation}
                    record("Installed UI dynamically resolves an uncatalogued Everand show and queues its full eligible public RSS with one action")

                    # Name-only search through the installed engine. Assert the
                    # real public search response, select a visible candidate,
                    # verify publisher RSS, then queue without entering any URL.
                    name_ui=[]
                    for query,kind,wanted_show,wanted_title,wanted_publisher in (
                        ("Kids of Rutherford County","show","The Kids of Rutherford County","The Kids of Rutherford County","Serial Productions & The New York Times"),
                        ("The Santa Suit update","episode","Planet Money","The Santa Suit (update)","NPR"),
                    ):
                        page.locator("#podcast").click()
                        expect(page.locator("#podcastDialog")).to_be_visible()
                        expect(page.locator("#podcastUrl")).to_have_value("")
                        page.locator("#podcastSearchQuery").fill(query)
                        page.locator("#podcastSearchKind").select_option(kind)
                        page.locator("#podcastSearchSource").select_option("directory")
                        with page.expect_response(lambda r:r.url==url+"/api/podcast-search" and
                                                  r.request.method=="POST",timeout=120_000) as search_resp:
                            page.locator("#podcastSearchBtn").click()
                        assert search_resp.value.status==200,search_resp.value.json()
                        search_data=search_resp.value.json()
                        assert search_data["query"]==query and search_data["results"]
                        matches=[r for r in search_data["results"] if r["kind"]==kind
                                 and pod_norm(r["title"])==pod_norm(wanted_title)
                                 and (not r.get("show") or pod_norm(r["show"])==pod_norm(wanted_show))
                                 and (not r.get("publisher") or pod_norm(r["publisher"])==pod_norm(wanted_publisher))]
                        assert matches,search_data
                        chosen_name=matches[0]
                        expect(page.locator("#podcastSearchResults")).to_be_visible()
                        choose_button=page.locator(f'button[data-pod-result="{chosen_name["index"]}"]')
                        expect(choose_button).to_be_visible()
                        page.screenshot(path=str(out / f"14-name-search-{kind}.png"))
                        with page.expect_response(lambda r:r.url==url+"/api/podcast-search-preview" and
                                                  r.request.method=="POST",timeout=120_000) as search_preview_resp:
                            choose_button.click()
                        assert search_preview_resp.value.status==200,search_preview_resp.value.json()
                        name_preview=search_preview_resp.value.json()
                        assert pod_norm(name_preview["title"])==pod_norm(wanted_show)
                        assert pod_norm(name_preview["publisher"])==pod_norm(wanted_publisher)
                        assert name_preview["total"]>0
                        expect(page.locator("#podcastResults")).to_be_visible()
                        expect(page.locator("#podFeedLink")).to_have_attribute("href",name_preview["feed"])
                        expect(page.locator("#podcastUrl")).to_have_value("")
                        if kind=="episode":
                            assert name_preview["total"]==1
                            assert pod_norm(name_preview["episodes"][0]["title"])==pod_norm(wanted_title)
                            assert parsedate_to_datetime(name_preview["episodes"][0]["date"]).date().isoformat()=="2026-12-23"
                        page.locator("#podcastAuthorized").check()
                        page.locator("#podcastPaused").check()
                        if name_preview.get("identityConfirmationRequired"):
                            expect(page.locator("#podcastSubmitAll")).to_be_disabled()
                            page.locator("#podcastIdentityConfirmed").check()
                        page.screenshot(path=str(out / f"15-name-preview-{kind}.png"))
                        page.locator("#podcastSubmitAll").click()
                        expect(page.locator("#podcastDialog")).not_to_be_visible(timeout=30_000)
                        n=name_preview["total"]
                        added=await_jobs(lambda js:len(js)==5+n and sum(j["sourceType"]=="podcast" for j in js)==n,
                                         "name-search queue completed")
                        new=[j for j in added if j["sourceType"]=="podcast"]
                        assert all(j["status"]=="Paused" and j["attempt"]==0 and j["podcast"]["feed"]==name_preview["feed"] for j in new)
                        name_ui.append({"query":query,"kind":kind,"title":wanted_title,"resultCount":len(search_data["results"]),
                                        "provider":chosen_name.get("provider"),"everandVerified":chosen_name.get("everandVerified",False),
                                        "queued":n,"verified":True,"urlEntered":False})
                        page.locator("#formatNav [data-key=mp3]").click()
                        page.locator("#selectAll").check()
                        page.locator("[data-action=remove]").first.click()
                        await_jobs(lambda js:len(js)==5,"remove name-search QA jobs")
                        page.locator("#statusNav [data-key=all]").click()
                    report["podcast_name_ui"]={"verified":True,"cases":name_ui}
                    record("Installed UI independently searches show and episode names, verifies their public RSS and queues with no URL input")

                    # Installed application direct catalogue only: never accept a
                    # directory result as proof of an Everand listing.
                    page.locator("#podcast").click()
                    expect(page.locator("#podcastDialog")).to_be_visible()
                    page.locator("#podcastSearchQuery").fill("Science Vs")
                    page.locator("#podcastSearchKind").select_option("all")
                    page.locator("#podcastSearchSource").select_option("everand")
                    with page.expect_response(lambda r:r.url==url+"/api/podcast-search" and
                                              r.request.method=="POST",timeout=120_000) as direct_resp:
                        page.locator("#podcastSearchBtn").click()
                    direct=direct_resp.value.json()
                    assert direct_resp.value.status==200 and direct["source"]=="everand" and direct["page"]==1
                    assert all(r["provider"]=="Everand" and r["everandListed"] for r in direct["results"])
                    expect(page.locator("#podcastUrl")).to_have_value("")
                    direct_ui={"verified":True,"directVerified":bool(direct["results"]),
                               "status":direct["everandSearchStatus"],"diagnostic":direct["catalogueStatus"],
                               "resultCount":len(direct["results"]),"page2Verified":False}
                    page.screenshot(path=str(out/"16-direct-catalogue.png"))
                    if direct.get("hasNext") and direct["results"]:
                        expect(page.locator("#podcastSearchNext")).to_be_enabled()
                        with page.expect_response(lambda r:r.url==url+"/api/podcast-search" and
                                                  r.request.method=="POST",timeout=120_000) as next_resp:
                            page.locator("#podcastSearchNext").click()
                        nxt=next_resp.value.json()
                        assert next_resp.value.status==200 and nxt["page"]==2
                        assert all(r["provider"]=="Everand" and r["everandListed"] for r in nxt["results"])
                        direct_ui["page2Verified"]=bool(nxt["results"]) and {r["sourceUrl"] for r in nxt["results"]}!={r["sourceUrl"] for r in direct["results"]}
                        direct_ui["page2Status"]=nxt["everandSearchStatus"]
                        page.screenshot(path=str(out/"17-direct-catalogue-page2.png"))
                    else:
                        assert direct["everandSearchStatus"] in ("unavailable","empty","public-listings-observed")
                    page.locator("#podcastDialog").press("Escape")
                    expect(page.locator("#podcastDialog")).not_to_be_visible()
                    report["podcast_catalogue_ui"]=direct_ui
                    record("Installed UI exercises direct-only public catalogue and paging when accessible; no-directory fallback and honest unavailable status")

                    assert errors == [], f"Browser errors: {errors}"
                    record("No JavaScript or browser console errors before shutdown")
                    shutting_down[0] = True
                    page.locator("#menuExit").click()
                    assert proc.wait(timeout=30) == 0, "Engine did not exit successfully"
                    persisted = json.loads((data / "queue.json").read_text(encoding="utf-8"))
                    assert len(persisted["jobs"]) == 5
                    assert persisted["settings"]["language"] == "ar"
                    assert persisted["settings"]["theme"] == "dark"
                    record("UI Exit shuts down the process successfully and persists queue/settings")
                except Exception:
                    page.screenshot(path=str(out / "failure.png"))
                    raise
                finally:
                    context.close()
                    browser.close()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, help="Optional path to frozen/installed app executable")
    parser.add_argument("--chromium", type=Path, help="Optional path to a Chromium executable")
    parser.add_argument("--screenshots", type=Path, default=Path("qa/browser"))
    args = parser.parse_args()
    out = args.screenshots.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {"status": "failed", "mode": "exe" if args.exe else "source",
              "steps": [], "files": [], "browser_errors": []}
    try:
        with tempfile.TemporaryDirectory(prefix="fsd-browser-") as temp:
            run_test(args, Path(temp), out, report)
        report["status"] = "passed"
    except Exception:
        report["failure"] = traceback.format_exc()
        print(report["failure"], file=sys.stderr)
    finally:
        (out / "browser-smoke.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print("Evidence:", out / "browser-smoke.json")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
