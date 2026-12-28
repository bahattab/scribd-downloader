# Unreleased 0.6.16 candidate (not a published release)

Base: v0.6.15 / 1057b1145087e5844e4b650bd6bafd29655f4ff4.

User acceptance gate: do not publish a release or replace the existing Windows installer until a real, authorized anonymous direct complete download from BOTH Scribd and SlideShare succeeds. That gate has not been met.

## Document-add UI
- Removed the redundant permission checkbox from Add Links / Import documents.
- The explicit Add to queue action submits the existing authorization field as true; a short non-interactive permitted-use note is shown.
- No clipboard event submits a transfer. The backend still rejects false/missing authorization. Independent podcast and image-specific permission controls remain unchanged.
- Actual Chromium smoke test: two paused links; local original TXT imported and converted to TXT and DOCX; explicit false API request rejected; no browser errors. See qa/add-without-checkbox.json.

## Public-download research
- Nine supplied GitHub repositories were source-reviewed; additional public repositories were researched. No third-party downloader scripts executed and no hidden or restricted rendering resources were acquired.
- Official SlideShare API retirement: https://support.scribd.com/hc/en-us/articles/53231623793684-Slideshare-API-errors-the-public-API-has-been-retired
- Official SlideShare direct download requirement: https://support.scribd.com/hc/en-us/articles/4405462601364-Signing-in-to-Slideshare-with-Scribd
- Scribd publisher free-access option: https://support.scribd.com/hc/en-us/articles/210134746-Making-your-documents-freely-available-on-Scribd (no assurance of anonymous device download).
- New ordinary anonymous GET of uploader-advertised free SlideShare template returned HTTP 200 text/html, 776240 bytes; no direct file offered. REA 6.7.0 inspected the redacted metadata-only observation. This is not a successful download.
- v0.5.0-build.1 source commit b643a60177f6265d70677f8f177e063d17ba3ed7 was compared for desktop lifecycle. Its README did not attest all live document downloads.

## Desktop lifecycle regression
- Compared v0.5 native Tk window-close and owned child shutdown handlers with the v0.6.15 browser-app launcher. The latter had menu Exit handling but no equivalent automatic window-close path.
- Added authenticated loopback streaming UI lease, last-window shutdown, reload grace (4 seconds), a 60-second initial startup grace, and no keyboard/mouse/activity heartbeat dependency. Explicit headless/no-browser usage is unaffected.
- On shutdown, downloads are paused and persisted. Persistent queue mutations are rejected after shutdown begins; owned children are cleaned up without terminating unrelated browsers. Pythonw and hidden converter launches avoid an extra visible console.
- Linux Chromium and source-engine tests cover reload/background, final window closure, pause persistence, unrelated browser/process isolation, and owned converter process cleanup. A native Windows EXE smoke-test harness is included, but it has not yet been executed on interactive Windows.
- No release, branch, or installer was published. Existing v0.6.15 is unchanged. The actual authorized direct-download acceptance gate remains unmet.

Integrated local result: 152/152 Python tests passed; real Chromium closed engine in 4.616 seconds, confirmed reload and background survival, unrelated page kept, and runtime metadata removed. Add/import UI regression passed. The user subsequently authorized a temporary GitHub QA-only branch; main and release tags must remain unchanged.
