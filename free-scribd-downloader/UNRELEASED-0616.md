> سجلّ تاريخيّ لمرشّح 0.6.16 الذي لم يُنشر. حلّ محلّه [الإصدار 0.7.0](CHANGELOG.md).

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

## Authorized temporary Windows QA
- Branch: qa/desktop-close-0616, commit 30329255eae6386ebed578f23c56b8d2c1c6ee6d.
- Run: https://github.com/bahattab/scribd-downloader/actions/runs/52228999921
- Windows source suite: 152 collected, 150 passed, 2 intentionally skipped (Linux process-group test and real user's clipboard). Chromium close: 4.672 seconds; add/import: passed.
- Frozen app self-test and installer build: passed. Test installer measured 42,237,274 bytes; it was never published or uploaded. Its internal version remains 0.6.15.
- Native Windows GUI smoke: passed, actual app window closed, engine exited, runtime removed; measured 4.469 seconds. This exercised the compiled app, not an installation from the installer. Windows-specific real LibreOffice child tree and physical clipboard were not separately exercised.
- QA reports: https://github.com/bahattab/scribd-downloader/actions/runs/52228999921/artifacts/18024850067
- Latest main verified unchanged at 1057b1145087e5844e4b650bd6bafd29655f4ff4. Release gate remains unmet; no v0.6.16 publication.

## 28 December: detailed historic review and offline dependency candidate
- See DOWNLOAD-REVIEW-0616.md for exact legacy/current pipeline evidence and new real anonymous official Download-button experiments. NASA STS-35 triggered a free-trial offer; 24Slides's free-view template triggered sign-up. Anonymous platform complete-original download gate remains blocked.
- Windows Setup candidate adds official LibreOffice 26.8.4.1 x64 (official archived MSI SHA-256 ee44cbdb322e78eb730ccc4f6a3363443f71918b8ac7970dd3297a44da4588db), extracted for app-local conversion together with its verified embedded x64 CRT DLLs and licenses. The version was pinned after actual MSI verification; Python, application libraries, OCR engine and OCR data are already bundled. No external Office executable fallback in the frozen Windows app.
- Local source-mode conversion smoke passed all 8 checks (DOCX/PPTX/TXT -> PDF; actual English/Arabic OCR and DOCX/TXT). Release verification requires installed frozen Windows conversions with app-local paths and outbound-denied test binaries; source-only tests are not proof of installed behavior.
- The ordinary release workflow in this test candidate now enforces a separate true verified-complete-original report for both Scribd and SlideShare before publication. The new direct probe is observational and does not certify a candidate as complete or pass this gate. The existing QA-only branch is authorized for Windows test builds, not release or main updates.

- Independent packaging review: no recursive deletion of an existing Office directory. Installer must refuse an unknown or differently pinned Office directory; existing managed same-pin files may be repaired. Windows firewall checks cover test executable paths, not a disconnected machine. Before public distribution, verify downstream Microsoft CRT redistribution entitlement and retest external converter DLL isolation (PyInstaller process inheritance).

First Windows offline QA attempt: official MSI verified and administrative extraction succeeded; 7-Zip 26.06 auto-opened inner CAB and did not produce a standalone cabinet. Replaced outer extraction with build-only olefile 0.47 and exact CFB stream identity, size, MSI SHA-256 and CAB SHA-256 (0cc9dde6e01e640c8b68620f31f0eb91c6db2adc9d6db2e491ceb7f7547163cd). Two actual local re-extractions matched the 356131633-byte cabinet. New Windows QA must still pass. Windows engine on both cited real samples returned Unavailable/no public anonymous file link; direct gate remains false.

## Completed offline installer QA (28 December)
- Windows run https://github.com/bahattab/scribd-downloader/actions/runs/52233814059 on 19f95912c1ef9e13f6cf43150de8c779e15d3867: all required QA steps successful, 155 source checks (153 passed, 2 intentionally skipped), browser UI/lifecycle, private EXE/installer build, REA artifact inspection, unrelated Office folder preserved, real installation with exact app-local firewall rules and OS-only PATH, all 10 offline conversion checks, native GUI close in 4.375 seconds, uninstallation. Installer size 348,707,758 bytes. App internal version remains 0.6.15. Report/checksum-only artifact https://github.com/bahattab/scribd-downloader/actions/runs/52233814059/artifacts/18025054732. No binary published.
- Public direct acquisition still unavailable for both real platform probe samples (0.453 s Scribd, 0.500 s SlideShare); release gate false. User-provided Research Process (493650750) official Download control also requested document upload or a free trial; no file downloaded. Details in DOWNLOAD-REVIEW-0616.md. No public release before both direct acquisition gates pass and downstream CRT redistribution rights are verified.

## Legacy merger integration (QA branch only)
- Ported the disk-spooled single-page PDF merge from v0.5.0-build.1, with strict individual/final page-count validation. It is shared by remote image and OCR export.
- Normal document items now fall back to this workflow only if the same ordinary HTML response lacks a full-file link and contains a complete explicit public downloadable image manifest (Scribd, SlideShare, or a standalone publisher HTML index). No speculative fetch, embed/viewer rendering or stylesheet modification. Maintains source and page provenance, validates all pages, and records generated PDF rather than original file. OCR uses bundled Arabic and English languages; no new runtime dependencies. HTTP denial and failed original-link retrieval do not enter fallback.
- User-provided Research Process official Print button requires downloading the document first. No original file was obtained, and the release gate stays closed. A new live HTTPS acceptance test verifies automatic fallback using original publicly posted project-owned page fixtures, not platform protected content.

## Unified content search and normal v0.5 viewer print
- New **Search sites** (البحث في المواقع) dialog: keyword/title search across Scribd, SlideShare and Everand concurrently, or one chosen site. Only public displayed catalogue links with recognizable platform IDs; up to 30 ranked matches per site, deduplicated. Ordinary isolated browser rendering is preferred for client-rendered cards; simple HTML is used only when no browser can start. Stops on challenges. An optional site-scoped Bing RSS index provides independent public metadata, and the UI explicitly identifies that provider and incomplete results.
- Multi-select document/presentation references and add them in one batch; Everand podcast show/episode references open the existing public RSS workflow; books and audiobooks are references only. Search results never establish download permission.
- New explicit **0.5 authorized Scribd viewer print** option. Ports the old CDP Page.printToPDF/IO.read/IO.close mechanism without modifying the viewer or overriding any restrictions. Requires an independently available ordinary same-ID original PDF and exact normalized text/order and page count from the viewer-generated PDF. Textless or blocked sources are unavailable. No original or viewer bytes retained on failure.
- Local source regression (169 tests), real Chromium UI smoke (3 sites/6 synthetic records, 2 queued, legacy mode and podcast workflow), and additional actual Chromium dynamic public-card rendering/normal page printing passed. Live local network could not resolve site hosts. GitHub QA checks real anonymous queries (Research Process on Scribd and SlideShare, TED Talks Daily on Everand) and the supplied Scribd document URL; a lack of direct downloads is not a release approval.

Independent live browser observation on 28 December 2026: all three ordinary official search routes returned visible results without sign-in. Scribd returned the user’s exact document ID 493650750 at the top of Research Process; SlideShare displayed presentation results; Everand returned TED Talks Daily plus episodes and books. This validates public search URLs and card shapes, not the installed EXE or download availability.


## Search availability follow-up (unreleased)
- Distinguish failure to start the local browser from navigation/access errors; serialize temporary browser startup and try an alternate installed browser only if navigation has not begun. Stop on challenge or HTTP access restriction.
- Optional independent site-scoped index now falls back to DuckDuckGo's documented public HTML search if Bing RSS returns no matching public references. Show the provider and preserve the unverified download availability flag. Do not follow tracking links, access blocked documents, or solve a challenge.
- Actual Windows source and installed EXE UI probes use three real queries, compare the rendered result counts to the actual HTTP responses, and record independent-index vs official coverage. No route interception or test fixtures in the live probe. A zero result on any site keeps the live gate closed.
- The authorized 0.5-style page export, page-count verification and OCR remain available for complete explicitly offered page images; ordinary printing requires the freely downloadable matching PDF for fidelity verification. No capture of restricted preview pages.


### Windows actual UI QA outcome — 2026-12-28
At candidate commit `3b55e0042b95ef8fe9e0c8b1c4fd370340444074`, [Windows job 52264864814](https://github.com/bahattab/scribd-downloader/actions/runs/52264864814) built 0.6.16, inspected both native binaries with REA, installed, exercised the actual app UI (no intercepted search responses), passed offline conversion (all ten checks), native close (4.5 seconds), and uninstall. Local source suite: 172 tests passed. Windows UI fixture: 3 sites, 6 records, 2 paused bulk jobs.

**Release gate: NOT PASSED.** Both the source and installed EXE live app UI returned zero results for Scribd (Research Process), SlideShare (Research Process), and Everand (TED Talks Daily). Scribd's browser startup was unavailable in the UI test; the ordinary HTML page returned a challenge. SlideShare and Everand stopped at an ordinary search challenge/access restriction. Bing returned no matching records; DuckDuckGo public index reported HTTP 202. Independent standalone Windows ordinary-browser observations also returned zero. This is evidence of the hosted runner's observation, not a claim that every real Windows device or catalogue is unavailable. No challenge was bypassed.

A real HTTPS 0.5-style public-image test using the project's own two-page fixture generated PDF, DOCX and TXT; order, bilingual OCR and declared count verified. The user-supplied Research Process document did not offer a verified unrestricted export. No real platform page capture claimed. The new installer was built for QA only (348,760,082 bytes; SHA-256 `894c92c997e120cb9ce3a5ccda4a4ea2d5181d10a24a94dd08e18116e375a946`). The [QA artifact](https://github.com/bahattab/scribd-downloader/actions/runs/52264864814/artifacts/18037652680) includes reports and hashes, not executable files. A durable evidence summary is preserved in `tests/evidence/content-search-0616-live-summary.json`. No tag/release/main update.


### Ordinary visible Chrome candidate (not yet approved)
- Search dialog defaults to stable installed Google Chrome visible mode; a short-lived signed-out profile is created for each ordinary authorized navigation. All-site mode launches sequentially. Windows native HWND visibility is verified against the owned Chrome process before navigation and before returning results; no existing profile or hidden fallback is used. The background mode remains an explicitly selectable compatibility option, not an automatic challenge retry.
- Ordinary 0.5 authorized viewer PDF print defaults to visible Chrome and verifies native window observation before print; independent page-count and text-order proof remains mandatory. Complete explicitly published page images with OCR do not require an original PDF. No capture of unavailable or restricted pages.
- New Windows QA separates official search relevance/native visibility, local original viewer print fixture, and actual platform capture evidence; release remains prohibited until mandatory live gates pass. A source-only live failure avoids another expensive installer build.
