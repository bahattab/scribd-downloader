# 0.7.0 verification scope

`tests/page_engine_live.py` drives the real app window: it searches Scribd and SlideShare for "Research Process", queues a result from each, and checks that the PDF has as many non-empty pages as the site reports and that DOCX and TXT contain its text. It runs on the source and on the installed EXE, and both sites must pass before a release. `tests/test_viewer_engine.py` covers page order, a missing page, refused documents and human checks with local fixtures. It replaces the tests of the 0.6.16 viewer print, which was removed. Two sites and a few documents were tested; that does not prove that every document works.

# 0.6.15 verification scope

Required gates: source unit tests (including real local OCR, English and Arabic models present), real anonymous public project-owned HTML index and reverse-ordered numbered PNG pages (English and Arabic), validation of searchable PDFs and recognized text sidecars in DOCX/TXT; refusal of a missing page; installed Windows GUI test using only the index URL; previously published 0.6.14 image-only, clipboard, category and platform regression checks; REA packaged-app/installer artifact inspection, installation and uninstall. Platform direct-discovery probes are reported separately; failure or absence of a public complete index is not claimed as successful platform download. The independent test images are not representations of any protected viewer or book.

# 0.6.14 verification scope

New image-page tests validate byte decoding, order, expected count, source and redirect boundaries, no incomplete output, actual public HTTPS PNG/JPEG on original project-owned fixtures, and installed image-dialog submission. They do not claim full Scribd/SlideShare file availability. The browser extension projection is tested against a synthetic public-anchor fixture, not a live platform download.

In addition to the existing installed Windows and live-download checks, publication requires an installed GUI category combobox smoke test. It creates paused synthetic documents with English/Arabic categories, selects existing categories with mouse and keyboard, edits a category, changes both selected tasks in bulk, removes all tasks and restarts the engine to demonstrate history retention. No synthetic source is downloaded. Server unit tests verify validation, atomic rollback and persistence.

# 0.6.13 verification scope

Publication requires the existing installed Windows and live download checks, plus the native clipboard auto-open smoke. The latter uses the Windows OS clipboard and installed EXE with real authenticated loopback UI, exercises new copies, heterogeneous input, deduplication, unrelated text, deferred dialogs, manual draft preservation, opt-out/re-enable and persistence, and checks no download/preview occurs without the user's action. The UI is browser-rendered; the Windows foreground policy is not guaranteed.

# 0.6.12 verification scope

The Windows release requires the queue editing/clipboard browser smoke tests, alongside previous public media/document, browser handoff and windowless lifecycle checks. The new optional publisher RSS diagnostic reads the multilingual observation fixture via explicit UTF-8; publication includes the actual positive or negative report. The 0.6.11 installed smoke and windowless checks passed; that build's supplementary Windows live RSS diagnostic failed before HTTP due to default Windows encoding (local actual HTTPS experiment succeeded). This is corrected here.

# 0.6.11 verification scope

- Actual public signed-out Chrome search, 40 visible listings for Science Vs, using the same read-only extractor; see tests/evidence/everand-browser-handoff-observation.json. This is a live observation, not proof of worldwide coverage/free downloads.
- Local backend: 105 Python tests and five JS tests succeeded. The separately recorded real publisher RSS matched Science Vs, 356 eligible episodes queued, one 5,024,103-byte MP3 independently verified (207.1 seconds). Test used the environment HTTPS proxy only, not shipped; REA 6.7.0 inspected four redacted HTTP observations.
- Backend integration and extension fixture replay, strict pairing and public-card schema; exact live DOM evidence and local transport fixture are distinct.
- Windows EXE GUI subsystem=2 and no attached console verified at frozen and installed self-tests (release requires positive reports); normal engine startup, duplicate lock and graceful shutdown checked separately.
- Current release workflow is the authoritative source of build/test results. No claim of passing a test until the corresponding report succeeds.

# v0.6.10 verification

The additional ordinary Chromium diagnostic on Windows observed exactly `Client Challenge` as the public document title on both the direct search and public podcasts landing route (HTTP 200, zero visible articles). This is not a successful catalogue response. The independent cloud browser normal public search remained accessible, including the all-language filter, distinct pages and Arabic results. The correction explicitly detects the challenge and validates the first-page canonical URL observed without page=1; no access bypass is attempted. The release includes the redacted diagnostic and separate live projection evidence.

# v0.6.9 verification

Source suite: 87 tests passed during development; source self-test 7/7; JavaScript syntax and isolated UI state checks passed. The source suite exercises direct pagination without title-only dropping, language URL validation, independent directory page bounds, browser state/diagnostics, and selection safety. The local environment lacks a working Chromium executable; the separate ordinary public browser observation records real manual public search pages, all-language filter and Arabic results (see `tests/evidence/everand-catalogue-v069-observation.json`). It does not establish the packaged renderer's live availability.

GitHub Actions tests the actual application direct-only renderer, including page 1/2, fresh show and episode names and Arabic results, with observed status/diagnostics written to `podcast-catalogue-live.json`. An inaccessible catalogue must never be reported as an empty successful result or replaced silently by directory candidates in direct-only mode. The installed GUI exercises direct-only mode independently of the existing real directory-to-RSS MP3 download tests; publication notes disclose actual direct coverage. A user-directed search is bounded to one public page; no mass crawl or subscriber audio acquisition. All-language search improves coverage but does not guarantee global completeness.

# Verification strategy — 0.6.8

Source unit/integration tests and isolated loopback self-test must pass. The Windows Actions workflow builds executables, installs the setup silently, exercises the installed binary and runs Chromium UI smoke tests. Independent real HTTPS single and bulk queue tests verify output bytes and PDF/DOCX/TXT readers. Scribd public-domain single/bulk probes report availability separately; a successful download from a different host is not a Scribd success. A fresh anonymous Chromium context observes official visible Download controls and records only limited redacted first-party top-level navigation metadata, inspected using REA. No account, guessed endpoints, preview extraction or access-control bypass. The installer is unsigned.

0.6.4: [Independent official-source preflight](https://github.com/bahattab/scribd-downloader/actions/runs/52107766474) passed: one independent and two concurrent HTTPS publisher PDF requests; expected page counts, identity text markers and PDF/DOCX/TXT validated. The curated mode pins the verified publisher PDFs, not Scribd upload bytes. The release is gated on a fresh integrated single and bulk queue test.

0.6.5: [Live discovery QA](https://github.com/bahattab/scribd-downloader/actions/runs/52137727124) tests three uncatalogued publications, a summary, an editable-URL identifier and a title-only discovery. No files are saved for unconfirmed candidates; documented fixture identity is confirmed explicitly during the test before using real official metadata/PDF downloads. Distinguish original upload identity from verified publisher PDF.

0.6.6: public RSS preview, exact historical title/date, single and two concurrent public spoken-word MP3 downloads verified independently through Mutagen (QA-only), with file digests and runtime TinyTag duration checks, safe unavailable handling for presentation references, and a two-page image-only PDF verified with PdfReader. [Media preflight](https://github.com/bahattab/scribd-downloader/actions/runs/52139954579) is separate from publication; a release requires fresh media results in media-live.json. Audio is publisher RSS content, not Everand player bytes.

0.6.7: everand_live.py uses uncatalogued public Everand pages for a real show and episode search. It records actual successful final public responses in a redacted HAR for REA (no body or credentials), verifies full available small public archive MP3 files using a second parser, tests large all-episode queue pause/persistence/deduplication and checks unknown/nonexistent URLs cannot queue without independently explicit candidate identity confirmation. When public page metadata is missing, the test independently checks expected show, publisher, episode title and date against prior public catalogue observations, verifies the confirmation gate, and reports this separately from direct catalogue verification. The release requires passing source tests, actual public network data, installed-app all-episode UI and artifact inspection.

Development environment, 2026-12-27: actual anonymous public catalogue retrieval through the environment's managed HTTPS transport, candidate-free direct catalogue matches for four shows and two episode URLs, full two-episode public Rutherford archive and two individual MP3 transfers verified with Mutagen and SHA-256. The first Windows preflight exposed missing catalogue metadata; this is why the candidate confirmation path was added. The [development result](tests/evidence/everand-catalogue-live.json) records the original successful direct catalogue run, separately from the Windows acceptance report. Large feeds were queued paused only, not downloaded in full.

0.6.8: Name-only tests submit show/episode strings through the actual search and preview workflow, independently select the expected public titles and publisher RSS, enforce identity confirmation, verify real MP3 bytes with Mutagen/SHA-256, and test a large paused queue. Installed Windows Chromium UI must search both a show and an episode without a URL; reports and redacted REA transport evidence are release requirements. Independent catalogue observation is recorded separately from production directory candidates.
