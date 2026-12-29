"""Windows installed-engine regression for queue editing and actual native clipboard.

Example:
  python tests/queue_edit_smoke.py --exe dist/FreeScribdDownloader.exe --report qa/queue-edit.json

Run in an isolated Windows QA desktop/CI session: the test temporarily
writes synthetic clipboard text, restores prior plain text (or empty
clipboard), and refuses non-text clipboard contents without replacing them.
It never logs or saves original clipboard data. It uses real authenticated UI requests and local
engine/queue state, not route mocks or synthetic browser clipboard APIs.
Synthetic external links are queued PAUSED; only the app's original local
demo is converted (PDF, DOCX, TXT).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from urllib.request import ProxyHandler, Request, build_opener

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
LINKS = (
    "https://example.org/qa-native-clipboard-one.pdf",
    "https://example.org/qa-native-clipboard-two.docx",
)
NEW_LINK = "https://example.org/qa-edited-source.txt"
CLIPBOARD_FIXTURE = "\r\n".join((
    "Isolated regression fixture (plain text and repeated links).",
    LINKS[0],
    LINKS[1],
    LINKS[0],
    "ftp://example.org/ignored.txt",
))
NO_LINKS = "Isolated queue-edit regression fixture: no links."
MANUAL_LINK = "https://example.org/qa-manual-entry.pdf"
OPENER = build_opener(ProxyHandler({}))


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until(fn, label, timeout=40):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(.15)
    raise AssertionError(f"Timed out: {label}")


def powershell(script, *, env=None):
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", script],
        env=env, check=True, capture_output=True, timeout=60,
    )


def backup_native_clipboard():
    """Keep existing plain text in memory; reject complex data safely.

    No original clipboard bytes are persisted or included in any QA output.
    Rich content cannot be guaranteed to round-trip through text methods.
    """
    script = """
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
$data = [System.Windows.Forms.Clipboard]::GetDataObject()
if ($null -eq $data -or $data.GetFormats($false).Count -eq 0) {
    Write-Output 'empty'
    exit 0
}
$other = @($data.GetFormats($false) | Where-Object { $_ -notin @('UnicodeText','Text','OEMText','Locale') })
if ($other.Count -gt 0 -or -not [System.Windows.Forms.Clipboard]::ContainsText()) {
    throw 'QA requires a plain-text or empty clipboard; complex clipboard was not changed.'
}
$original = [System.Windows.Forms.Clipboard]::GetText()
Write-Output ('text:' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($original)))
"""
    captured = powershell(script).stdout.decode("ascii", errors="strict").strip()
    if captured == "empty":
        return None
    if captured.startswith("text:"):
        return base64.b64decode(captured.removeprefix("text:"), validate=True).decode("utf-8")
    raise RuntimeError("Could not preserve original Windows clipboard; no data changed.")


def restore_native_clipboard(original):
    if original:
        set_native_clipboard(original)
    else:
        powershell("""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Clipboard]::Clear()
""")


def set_native_clipboard(text):
    """Write/read back the actual Windows clipboard; never use a browser mock.

    The process prints no clipboard contents. The same OS clipboard is read
    by the app via its native Windows clipboard endpoint on clicking Add.
    """
    if os.name != "nt":
        raise RuntimeError("Native Windows clipboard regression requires a Windows runner.")
    env = os.environ.copy()
    env["FSD_QA_CLIPBOARD_FIXTURE"] = text
    script = """
$ErrorActionPreference='Stop'
Set-Clipboard -Value $env:FSD_QA_CLIPBOARD_FIXTURE
$actual = Get-Clipboard -Raw
if ($null -eq $actual -or
    ($actual -replace "`r`n","`n").TrimEnd([char[]]"`r`n") -cne
    ($env:FSD_QA_CLIPBOARD_FIXTURE -replace "`r`n","`n").TrimEnd([char[]]"`r`n")) {
    throw 'Native clipboard read-back of QA fixture failed.'
}
"""
    powershell(script, env=env)


class Engine:
    def __init__(self, args, scratch, screenshots, launch_number, *, preserve_profile=False):
        self.preserve_profile = preserve_profile
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.data = scratch / "state"
        self.log = (screenshots / f"engine-{launch_number}.log").open("wb")
        env = os.environ.copy()
        # Keep the app's own data directory isolated. Live visible-Chrome QA
        # must also preserve the genuine Windows environment so Chrome can
        # start normally; the app allocates its own fresh Chrome profile.
        if not preserve_profile:
            env.update(HOME=str(scratch), USERPROFILE=str(scratch))
        cmd = [str(args.exe.resolve())] if args.exe else [sys.executable, str(ROOT / "app.py")]
        cmd += ["--data-dir", str(self.data), "--port", str(self.port), "--no-browser"]
        try:
            self.proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=self.log, stderr=subprocess.STDOUT)
            self.health = wait_until(self._health, "engine health")
        except BaseException:
            self.close()
            raise

    def api(self, path):
        with OPENER.open(self.url + path, timeout=4) as response:
            return json.load(response)

    def _health(self):
        if self.proc.poll() is not None:
            raise AssertionError(f"Engine exited before health: {self.proc.returncode}")
        try:
            result = self.api("/api/health")
            return result if result.get("status") == "ok" else None
        except (OSError, ValueError):
            return None

    def state(self):
        return self.api("/api/state")

    def job(self, job_id):
        return next((j for j in self.state()["jobs"] if j["id"] == job_id), None)

    def await_job(self, job_id, predicate, label, timeout=40):
        def check():
            job = self.job(job_id)
            return job if job and predicate(job) else None
        return wait_until(check, label, timeout=timeout)

    def close(self):
        proc = getattr(self, "proc", None)
        if proc is not None and proc.poll() is None and self.preserve_profile:
            # The app owns a real browser process; allow its shutdown
            # handler to clean up its isolated Chrome before terminating.
            try:
                token = self.api("/api/session")["token"]
                request = Request(self.url + "/api/shutdown", data=b"{}",
                                  headers={"Origin": self.url, "X-FSD-Token": token,
                                           "Content-Type": "application/json"})
                with OPENER.open(request, timeout=4) as response:
                    response.read()
                proc.wait(timeout=15)
            except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
                pass
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
        self.log.close()


def run_test(args, scratch, screenshots, report):
    folder_a = scratch / "chosen-add-folder"
    folder_b = scratch / "chosen-edit-folder"
    folder_a.mkdir()
    folder_b.mkdir()
    errors = report["browser_errors"]
    request_paths = []

    def record(message):
        report["steps"].append(message)
        print("PASS:", message, flush=True)

    def observe_page(page, engine):
        page.set_default_timeout(15_000)
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("request", lambda req: request_paths.append(req.url[len(engine.url):].split("?")[0])
                if req.method == "POST" and req.url.startswith(engine.url + "/api/") else None)
        page.on("dialog", lambda dialog: dialog.accept())
        page.goto(engine.url, wait_until="domcontentloaded")
        expect(page.locator("#statusNav [data-key=all]")).to_be_visible()
        if page.locator("html").get_attribute("lang") != "en":
            page.locator("#lang").click()
        expect(page.locator("html")).to_have_attribute("lang", "en")
        wait_until(lambda: engine.state()["settings"].get("language") == "en", "English settings")

    def expect_api(page, engine, path, trigger):
        with page.expect_response(lambda r: r.url == engine.url + path and
                                  r.request.method == "POST", timeout=20_000) as response:
            trigger()
        status = response.value.status
        value = response.value.json()
        assert status == 200, (path, status, value)
        return value

    def close_add(page):
        page.locator("[data-close=addDialog]").last.click()
        expect(page.locator("#addDialog")).not_to_be_visible()

    def edit_save(page, engine):
        response = expect_api(page, engine, "/api/edit-job", page.locator("#editSubmit").click)
        expect(page.locator("#editDialog")).not_to_be_visible()
        return response

    def screenshots_on_error(page, name):
        try:
            page.screenshot(path=str(screenshots / name), timeout=5000)
        except Exception:
            pass

    def select_checks(page, prefix, selected):
        for fmt in ("pdf", "docx", "pptx", "txt"):
            locator = page.locator(f'input[name="{prefix}"][value="{fmt}"]')
            if fmt in selected:
                locator.check()
            else:
                locator.uncheck()

    def snapshot_outputs(job):
        assert job["status"] == "Completed", job
        assert {x["format"] for x in job["outputs"]} == {"pdf", "docx", "txt"}, job
        snapshot = []
        for entry in job["outputs"]:
            path = Path(entry["path"])
            content = path.read_bytes()
            assert content and len(content) == entry["bytes"], path
            if entry["format"] == "pdf":
                assert content.startswith(b"%PDF-"), path
            elif entry["format"] == "docx":
                assert content.startswith(b"PK"), path
            elif entry["format"] == "txt":
                assert "Original sample content" in content.decode("utf-8-sig"), path
            snapshot.append({"format": entry["format"], "name": path.name,
                             "bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()})
        return snapshot

    set_native_clipboard(CLIPBOARD_FIXTURE)
    report["native_clipboard_fixture_written_and_read_back"] = True
    record("Synthetic Windows OS clipboard text written and read back without browser clipboard mocks")
    engine = None
    with sync_playwright() as playwright:
        launch = {"headless": True}
        if args.chromium:
            launch["executable_path"] = str(args.chromium.resolve())
        browser = playwright.chromium.launch(**launch)
        try:
            # Phase one: fresh engine, actual UI Add, persisted folder.
            engine = Engine(args, scratch, screenshots, 1)
            report["health"] = engine.health
            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            page = context.new_page()
            try:
                observe_page(page, engine)
                expect(page.locator("#empty")).to_be_visible()
                clipboard = expect_api(page, engine, "/api/clipboard-links", page.locator("#add").click)
                expect(page.locator("#addDialog")).to_be_visible()
                expect(page.locator("#links")).to_have_value("\n".join(LINKS))
                assert clipboard.get("links") == list(LINKS), clipboard
                expect(page.locator("#authorized")).to_have_count(0)
                assert not engine.state()["jobs"] and request_paths.count("/api/add") == 0
                page.screenshot(path=str(screenshots / "01-auto-clipboard.png"))
                record("Opening Add auto-imports and deduplicates two valid native clipboard links, excludes unrelated text, and never auto-submits; the document permission checkbox is absent")

                page.locator("#jobCategory").fill("Initial queue category")
                page.locator("#jobFolder").fill(str(folder_a))
                select_checks(page, "fmt", {"pdf"})
                page.locator("#addPaused").check()
                additions = expect_api(page, engine, "/api/add", page.locator("#submitAdd").click)
                expect(page.locator("#addDialog")).not_to_be_visible()
                assert len(additions["ids"]) == 2 and additions["duplicates"] == 0, additions
                jobs = wait_until(lambda: engine.state()["jobs"] if len(engine.state()["jobs"]) == 2 else None,
                                  "two queued synthetic documents")
                by_source = {j["source"]: j for j in jobs}
                assert set(by_source) == set(LINKS), by_source
                first_id = by_source[LINKS[0]]["id"]
                second_id = by_source[LINKS[1]]["id"]
                assert all(j["status"] == "Paused" and j["attempt"] == 0 and not j["outputs"]
                           and Path(j["folder"]).resolve() == folder_a.resolve()
                           and j["formats"] == ["pdf"] for j in jobs), jobs
                expect(page.locator("#rows tr")).to_have_count(2)
                record("Real authenticated UI adds two paused documents using the chosen existing save directory; neither link is acquired")

                # Hold the actual API response just long enough for manual
                # user input; forward the unchanged real native-read response.
                # This deterministically exercises asynchronous late response,
                # without substituting any generated clipboard data.
                held = {"used": False}

                def late_clipboard(route):
                    response = route.fetch()
                    assert response.status == 200 and response.json().get("links") == list(LINKS)
                    expect(page.locator("#addDialog")).to_be_visible()
                    page.locator("#links").fill(MANUAL_LINK)
                    held["used"] = True
                    route.fulfill(response=response)

                native_path = engine.url + "/api/clipboard-links"
                page.route(native_path, late_clipboard)
                try:
                    expect_api(page, engine, "/api/clipboard-links", page.locator("#add").click)
                    assert held["used"], "Clipboard response was not delayed"
                    expect(page.locator("#links")).to_have_value(MANUAL_LINK)
                    page.wait_for_timeout(250)
                    expect(page.locator("#links")).to_have_value(MANUAL_LINK)
                    assert len(engine.state()["jobs"]) == 2 and request_paths.count("/api/add") == 1
                    page.locator("#links").fill("")
                    close_add(page)
                finally:
                    page.unroute(native_path, late_clipboard)
                record("Delayed genuine clipboard response does not overwrite manual user entry or submit a new task")

                set_native_clipboard(NO_LINKS)
                expect_api(page, engine, "/api/clipboard-links", page.locator("#add").click)
                expect(page.locator("#jobFolder")).to_have_value(str(folder_a.resolve()))
                expect(page.locator("#authorized")).to_have_count(0)
                expect(page.locator("#links")).to_have_value("")
                page.screenshot(path=str(screenshots / "02-last-folder-reopen.png"))
                close_add(page)
                record("Opening Add again remembers the last successful folder and does not import unrelated clipboard text")

                page.locator("#menuExit").click()
                assert engine.proc.wait(timeout=30) == 0, "First engine did not shut down cleanly"
            except BaseException:
                screenshots_on_error(page, "failure-phase1.png")
                raise
            finally:
                context.close()
                engine.close()
                engine = None

            # Phase two: genuinely fresh process and browser context, same queue data.
            engine = Engine(args, scratch, screenshots, 2)
            report["restart_health"] = engine.health
            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            page = context.new_page()
            try:
                observe_page(page, engine)
                expect(page.locator("#rows tr")).to_have_count(2)
                expect_api(page, engine, "/api/clipboard-links", page.locator("#add").click)
                expect(page.locator("#jobFolder")).to_have_value(str(folder_a.resolve()))
                expect(page.locator("#authorized")).to_have_count(0)
                close_add(page)
                record("After an actual engine shutdown/restart and fresh browser context, the last save folder persists and the permission checkbox stays absent")

                first = page.locator(f'#rows tr[data-id="{first_id}"]')
                second = page.locator(f'#rows tr[data-id="{second_id}"]')
                first.dblclick()
                expect(page.locator("#editDialog")).to_be_visible()
                expect(page.locator("#editTitle")).to_have_value(by_source[LINKS[0]]["title"])
                expect(page.locator("#editSource")).to_have_value(LINKS[0])
                expect(page.locator("#editCategory")).to_have_value("Initial queue category")
                expect(page.locator("#editFolder")).to_have_value(str(folder_a.resolve()))
                page.locator("#editTitle").fill("Edited queue document")
                page.locator("#editCategory").fill("Updated queue category")
                page.locator("#editSource").fill(NEW_LINK)
                page.locator("#editFolder").fill(str(folder_b))
                select_checks(page, "editFmt", {"docx", "txt"})
                expect(page.locator("#editAuthorized")).to_be_visible()
                expect(page.locator("#editAuthorized")).not_to_be_checked()
                page.screenshot(path=str(screenshots / "03-edit-material-confirmation.png"))
                # If UI uses a required checkbox rather than a disabled Save,
                # physically try the unconfirmed action. Neither style may POST.
                old_request_count = request_paths.count("/api/edit-job")
                if page.locator("#editSubmit").is_enabled():
                    page.locator("#editSubmit").click()
                    page.wait_for_timeout(300)
                assert request_paths.count("/api/edit-job") == old_request_count
                expect(page.locator("#editDialog")).to_be_visible()
                assert engine.job(first_id)["source"] == LINKS[0], "Unconfirmed material edit changed the queue"
                page.locator("#editAuthorized").check()
                edit_save(page, engine)
                edited = engine.await_job(first_id, lambda j: j["source"] == NEW_LINK,
                                          "authorized material edit")
                assert (edited["title"], edited["category"], edited["status"]) == (
                    "Edited queue document", "Updated queue category", "Paused"), edited
                assert Path(edited["folder"]).resolve() == folder_b.resolve()
                assert set(edited["formats"]) == {"docx", "txt"}
                assert edited["attempt"] == 0 and not edited["outputs"]
                expect(first).to_contain_text("Edited queue document")
                record("Double-click opens editor; a changed URL/folder/formats demands explicit authorization before real queue update")
                expect_api(page, engine, "/api/clipboard-links", page.locator("#add").click)
                expect(page.locator("#jobFolder")).to_have_value(str(folder_b.resolve()))
                close_add(page)
                record("A successful authorized folder edit becomes the next Add dialog's last save directory")

                first.click()
                second.click(button="right")
                expect(page.locator("#jobContextMenu")).to_be_visible()
                expect(page.locator("#contextEdit")).to_be_enabled()
                page.screenshot(path=str(screenshots / "04-context-edit.png"))
                page.locator("#contextEdit").click()
                expect(page.locator("#editDialog")).to_be_visible()
                expect(page.locator("#editSource")).to_have_value(LINKS[1])
                page.locator("#editTitle").fill("Context edited document")
                page.locator("#editCategory").fill("Context edited category")
                edit_save(page, engine)
                other = engine.await_job(second_id, lambda j: j["title"] == "Context edited document",
                                         "metadata-only right-click edit")
                assert other["category"] == "Context edited category" and other["source"] == LINKS[1]
                assert other["status"] == "Paused" and other["attempt"] == 0 and not other["outputs"]
                assert engine.job(first_id)["source"] == NEW_LINK
                expect(second).to_contain_text("Context edited document")
                record("Right-click Edit affects the clicked row, not the previously selected row, and metadata-only changes require no new authorization")

                # Actual local original conversion, never a remote URL.
                before = {j["id"] for j in engine.state()["jobs"]}
                demo_response = expect_api(page, engine, "/api/demo", page.locator("#menuDemo").click)
                assert len(demo_response["ids"]) == 1, demo_response
                demo_id = demo_response["ids"][0]
                assert demo_id not in before
                demo = engine.await_job(demo_id, lambda j: j["status"] == "Completed",
                                        "local demonstration conversion")
                assert demo["sourceType"] == "local"
                output_snapshot = snapshot_outputs(demo)
                outputs_before = demo["outputs"]
                demo_row = page.locator(f'#rows tr[data-id="{demo_id}"]')
                demo_row.dblclick()
                expect(page.locator("#editDialog")).to_be_visible()
                assert not page.locator("#editSource").is_editable()
                assert not page.locator("#editFolder").is_editable()
                for fmt in ("pdf", "docx", "pptx", "txt"):
                    expect(page.locator(f'input[name="editFmt"][value="{fmt}"]')).to_be_disabled()
                expect(page.locator("#editAuthorized")).not_to_be_visible()
                page.locator("#editTitle").fill("Completed original metadata edit")
                page.locator("#editCategory").fill("Verified completed original")
                page.screenshot(path=str(screenshots / "05-completed-metadata-edit.png"))
                edit_save(page, engine)
                completed = engine.await_job(demo_id, lambda j: j["title"] == "Completed original metadata edit",
                                             "completed metadata persisted")
                assert completed["category"] == "Verified completed original"
                assert completed["status"] == "Completed"
                assert completed["source"] == demo["source"] and completed["folder"] == demo["folder"]
                assert completed["formats"] == demo["formats"] and completed["outputs"] == outputs_before
                assert snapshot_outputs(completed) == output_snapshot
                report["completed_outputs"] = output_snapshot
                record("Completed local document permits title/category only; all PDF, DOCX and TXT bytes, paths and source remain unchanged")

                assert errors == [], errors
                page.screenshot(path=str(screenshots / "06-queue-final.png"))
                page.locator("#menuExit").click()
                assert engine.proc.wait(timeout=30) == 0, "Second engine did not shut down cleanly"
                persisted = json.loads((engine.data / "queue.json").read_text(encoding="utf-8"))
                by_id = {j["id"]: j for j in persisted["jobs"]}
                assert by_id[first_id]["source"] == NEW_LINK
                assert by_id[first_id]["title"] == "Edited queue document"
                assert by_id[second_id]["title"] == "Context edited document"
                assert by_id[demo_id]["title"] == "Completed original metadata edit"
                assert all(by_id[j]["status"] == "Paused" and by_id[j]["attempt"] == 0 and not by_id[j]["outputs"]
                           for j in (first_id, second_id))
                assert by_id[demo_id]["outputs"] == outputs_before
                report["remote_acquisition_attempts"] = 0
                assert Path(persisted["settings"]["folder"]).resolve() == folder_b.resolve()
                report["clean_engine_shutdowns"] = 2
                report["persisted_jobs"] = len(by_id)
                record("Edits and the changed folder persist to disk after a clean second shutdown; synthetic URLs remain paused and unattempted")
            except BaseException:
                screenshots_on_error(page, "failure-phase2.png")
                raise
            finally:
                context.close()
                engine.close()
                engine = None

            # Phase three: restart again to establish the material folder edit
            # persists in a fresh engine/browser, not only a cached front end.
            engine = Engine(args, scratch, screenshots, 3)
            context = browser.new_context(viewport={"width": 1440, "height": 1000})
            page = context.new_page()
            try:
                observe_page(page, engine)
                expect(page.locator("#rows tr")).to_have_count(3)
                expect_api(page, engine, "/api/clipboard-links", page.locator("#add").click)
                expect(page.locator("#jobFolder")).to_have_value(str(folder_b.resolve()))
                expect(page.locator("#authorized")).to_have_count(0)
                close_add(page)
                assert Path(engine.state()["settings"]["folder"]).resolve() == folder_b.resolve()
                assert engine.job(first_id)["source"] == NEW_LINK
                assert snapshot_outputs(engine.job(demo_id)) == output_snapshot
                assert errors == [], errors
                page.locator("#menuExit").click()
                assert engine.proc.wait(timeout=30) == 0, "Third engine did not shut down cleanly"
                report["clean_engine_shutdowns"] = 3
                record("Fresh third engine and browser context retain the edited last folder, edited tasks and original output hashes")
            except BaseException:
                screenshots_on_error(page, "failure-phase3.png")
                raise
            finally:
                context.close()
                engine.close()
                engine = None
        finally:
            if engine is not None:
                engine.close()
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, help="Path to frozen Windows executable (omit for source QA)")
    parser.add_argument("--chromium", type=Path, help="Optional installed Chromium binary")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    report_path = args.report.resolve()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    screenshots = (args.screenshots or (report_path.parent / (report_path.stem + "-screenshots"))).resolve()
    screenshots.mkdir(parents=True, exist_ok=True)
    report = {"ok": False, "status": "failed", "mode": "exe" if args.exe else "source", "platform": sys.platform,
              "steps": [], "browser_errors": [], "native_clipboard_fixture_written_and_read_back": False}
    clipboard_backup = None
    clipboard_preserved = False
    try:
        if os.name != "nt":
            raise RuntimeError("This native clipboard/installed UI smoke test requires an actual Windows CI desktop session.")
        if args.exe and not args.exe.is_file():
            raise FileNotFoundError(args.exe)
        clipboard_backup = backup_native_clipboard()
        clipboard_preserved = True
        with tempfile.TemporaryDirectory(prefix="fsd-queue-edit-") as temp:
            run_test(args, Path(temp).resolve(), screenshots, report)
        report["status"] = "passed"
    except BaseException:
        report["failure"] = traceback.format_exc()
        print(report["failure"], file=sys.stderr)
    finally:
        # Restore even if fixture setup itself failed after changing the
        # clipboard. Never persist or print the previous plain text.
        if clipboard_preserved:
            try:
                restore_native_clipboard(clipboard_backup)
                report["original_native_clipboard_restored"] = True
            except Exception as exc:
                report["original_native_clipboard_restored"] = False
                report["clipboard_cleanup_error"] = type(exc).__name__
                report["status"] = "failed"
        report["ok"] = report["status"] == "passed"
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("Evidence:", report_path, flush=True)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
