# 0.7.1

- Remove LibreOffice from the installer. PDF conversion uses the first converter that works: installed Microsoft Word or PowerPoint, installed LibreOffice, then Edge or Chrome for DOCX and TXT with a notice that the formatting is simplified. PPTX to PDF without Office or LibreOffice stops with a message that says what to install.
- Add PPTX as an output format. PDF, DOCX, PPTX and TXT can each be converted to the other three. Picture pages of a PDF become picture slides.
- Fix extracted text: words split over several Word or PowerPoint runs stay whole, table rows stay on one line, slides follow the presentation order, and Arabic and Hebrew lines of a PDF are read in the right order.
- Write Arabic paragraphs from right to left in DOCX and PPTX files.
- Refuse Office files with DDE fields, in addition to macros and external resources.
- Scribd export no longer fails when the browser stops answering: a new browser continues with the first missing page, with more time for each step. The viewer's statistics, payment and advertising scripts are not loaded, and the export no longer waits for them.
- Upgrading from 0.7.0 deletes the old bundled conversion runtime. A folder that the app did not create is left alone.

# 0.7.0

- Restore the 0.5 Scribd page engine: public embed viewer, the viewer's own page loader in batches of ten, one PDF sheet per page, merge only when complete. It now runs over the DevTools protocol with the installed Edge or Chrome; Selenium and ChromeDriver are not needed. Text stays selectable.
- Add SlideShare slide export: every listed slide, in order, at the largest listed size, plus the published transcript for DOCX and TXT.
- Use the page engine automatically when a page offers no original file. HTTP refusals, human checks and documents the site does not display still stop the job, and an incomplete document is never saved.
- Fix Search sites for Scribd and SlideShare by reading the search services that the sites' own pages use. Results show page count and publisher. The browser is now only a fallback.
- Bundle the LibreOffice runtime in the Windows package for DOCX, PPTX and TXT to PDF conversion.
- Remove the 0.6.16 candidate's viewer print, which failed on ordinary documents, and its QA-only screens.
- Release gate: the installed app must search both sites and download one complete document from each. If a site blocks GitHub's servers, the owner's recorded result for that version is required instead. It replaces a gate that was hard-coded to fail.

# 0.6.15

- Add Links: optional automatic discovery of explicitly downloadable, numbered public image pages from ordinary Scribd/SlideShare document HTML or public publisher HTML index. Strict declared-count, order, duplicate, source, access, and redirect checks.
- Local Tesseract OCR (English, Arabic, or bilingual) for discovered images and manually supplied public image links. Searchable PDF, recognized UTF-8 text and DOCX. All pages validated before any output; reject empty text-only output. Preserve original bytes fingerprint to reject changed-source partial retries.
- Windows bundled OCR runtime and model provenance checks; independent actual project-owned HTTP fixture download, OCR and installed GUI tests. No guarantee that any particular platform document exposes permitted downloadable images.
- All existing clipboard, category, document, and podcast workflows retained.

# 0.6.14

- Ordered direct public PNG/JPEG image-page acquisition and image-only PDF merge (1–500 links), optional expected count, all-or-nothing requested pages, per-page progress, native clipboard review, no restricted source capture.
- Public Link Companion 1.1.0: supported document/presentation/podcast reference handoff and visible explicit external file links; no viewer or hidden session data. Additional Scribd presentation and explicit external SlideShare file routing.

- Editable category combobox in Add, Edit, and bulk category dialog, with visible disclosure, text filtering, arrow/Enter/Escape keyboard controls and Arabic/RTL support.
- Remember up to 200 successfully used category names locally, even after deleting transfers; include all currently used categories as well. Save changes atomically and retain existing queue semantics.
- Require installed GUI category creation, mouse/keyboard selection, bulk reassignment and history persistence smoke test before publication.

# 0.6.13

- Windows native clipboard change detection while the application UI is open; recognizable document and podcast links automatically open the corresponding review dialog, without auto-submission or network acquisition.
- Bounded deduplication and deferred review when another dialog is open; preserve manual draft text. Detect only newly copied content, with a persistent default-on preference and manual Add/Paste fallback.
- Best-effort Windows desktop restore/activation; foreground focus remains subject to operating-system policy. No clipboard content is persisted, logged or monitored after the UI closes.
- Require real Windows clipboard-driven installed GUI smoke evidence before publication.

# 0.6.12

- Persist the last successful save directory for subsequent documents, podcast queues and local imports (including after restart).
- User-requested default checked document permission box; explicit Add still required. Separate identity/permission confirmations for podcast/official selection remain unaffected.
- Opening Add Links on Windows detects supported HTTPS URLs in current clipboard once; no background capture, credential collection or auto-submission.
- Transfer editor via double-click and right-click action. Inactive metadata, eligible not-yet-downloaded URL/folder/format changes with explicit authorization; preserve completed files and verified podcast/source provenance.
- Fix UTF-8 fixture read/write in the supplementary live publisher-RSS diagnostic; required installed Windows GUI tests for the new controls.

# 0.6.11

- Optional Chrome/Edge companion with activeTab: user opens a public Everand search in a normal signed-out browser and transfers visible public catalogue cards, one page per explicit action, to the local app. No challenge bypass, credentials, cookies, background crawl or private APIs.
- Short-lived one-use pairing code; strict query/page/filter and extension-origin checks; browser-reported metadata is clearly labelled and independently checked against publisher RSS before explicit identity and permission confirmation.
- Package the extension with the Windows installer and portable ZIP. Build engine as a GUI-subsystem executable with no attached console. Existing queue reopens safely from a second desktop click, Exit shuts down cleanly, and bounded local diagnostics are retained.
- Test exact live extractor on 40 public listings; test the browser-to-loopback integration with a recorded public-page fixture and Windows engine lifecycle separately. Live public catalogue availability depends on the user's browser and Everand.

# 0.6.10

- Recognize Everand's observed HTTP-200 Client Challenge interstitial and stop promptly without retrying a challenge or attempting access bypass.
- Accept the first-page URL normalization observed when the ordinary public all-language filter clears the explicit page=1 parameter; preserve strict query, content type, language and page checks.
- Record bounded, redacted browser state/count diagnostics (not private requests) and distinguish an access challenge from empty results or a generic timeout.
- Windows-hosted public catalogue access remains limited by the site challenge. Independent anonymous public browser evidence and verified publisher-RSS downloads are reported separately.

# 0.6.9

- Replace premature headless DOM dump with real-time, bounded anonymous browser rendering of public search cards; separate empty catalogue, inaccessible browser, and independently listed directory candidates.
- Search across the observed public all-language filter, preserve every visible podcast card in the page, and support direct pagination and page jump (1–1,000); no unattended catalogue crawling.
- Add explicit catalogue-only and directory-only modes plus opt-in visible anonymous browser. Keep current publisher RSS, permission and identity checks before download; catalogue listing does not establish free downloadable audio.
- Expand the bounded independent public directory to up to 200 metadata rows per kind and paginate candidates; retain the earlier URL and bulk queue workflow.

# 0.6.8

- Search public podcast names directly (shows, episodes, or both), with no URL entry.
- Public catalogue/source status, matched publisher RSS and exact episode title/date; expiring server-side search tickets and independent identity confirmation.
- Actual name-only live download and installed user-interface verification; REA capture inspection and publication checks.
- Preserve URL search, all-episode queue, public-source restrictions, and both languages.

# 0.6.7

- Automatic public Everand podcast-show and episode publisher-feed discovery; public identity corroboration, unique publisher-RSS candidates requiring explicit identity confirmation when public page metadata is missing, and rejection of ambiguous or conflicting matches.
- One-click all-eligible-episodes queue across the available RSS, with count/declared size, authorization and deduplication, and paused persistence for large archives.
- Live uncatalogued public show/episode discovery and full available small archive acquisition; independent MP3 verification, REA redacted network evidence and installed UI release gates.

# 0.6.6

- Public RSS MP3 episode preview, selection, single/bulk queue, source and hash verification.
- TED Talks Daily Everand show and exact public episode title/date mapping; general public RSS URLs.
- SlideShare public presentation reference support and Scribd embed-to-document normalization; no preview harvesting.
- Local authorized PNG/JPEG to ordered image-only PDF.
- Bilingual media dialogs, MP3 filter, source details, guarded media API and new live QA release gate.

# 0.6.5

- Discover non-catalogued Scribd works via public publication metadata, exact-version arXiv and PLOS official records, title lookup (Crossref and Library of Congress), and DOI open-access lookup (Europe PMC).
- Treat editable URL slugs and title-only results as unconfirmed suggestions; require explicit confirmation when original public citation metadata cannot corroborate identity.
- Verify identifiers, title, author, source URL, and PDF SHA-256 before conversion; expose provenance, and reject conflicting metadata or changed bytes when resuming outputs.
- Retain reviewed 0.6.4 editions and fail closed for unknown/unavailable records.

# 0.6.4

- Opt-in curated alternative official publisher editions for two identified public-domain works, not the original Scribd uploads.
- Show publisher, direct source link, differing page counts and verification status; pin the independently tested official PDF SHA-256.
- Reject unknown IDs atomically and changed publisher files, without guessing sources.
- Require real single and bulk queue verification and all three formats before release.

# 0.6.3

- Improve anonymous public document resolution: explicit file MIME/download attributes, localized Scribd document hosts and visible public download anchors.
- Classify unavailable controls, sign-in/non-document redirects and markup returned in place of a file; never guess private endpoints.
- Independent single and actual bulk live download tests, with separate Scribd outcome reporting.
- Bilingual messages for Scribd availability and REA runtime evidence.

# 0.6.2

- Fix inherited foreground and canvas colors in the dark theme, discovered in the installed-app screenshots.
- Regression-test dark-theme foreground and text contrast.

# 0.6.1

- Native Windows x64 installer and portable build, with SHA-256 checksums.
- Isolated bundled executable self-test of HTTP API, queue and all output formats.
- Automated browser smoke checks and direct HTTPS download probe.
- Public-domain Scribd probe; records restrictions rather than bypassing them.

# 0.6.0 — 2026-12-27
- New standalone document transfer manager, persistent local queue and task history.
- Bulk URL and local file import; PDF/DOCX/TXT outputs; PPTX source support.
- Concurrent workers, priority, pause/restart, retry, cancel, filtering, categories and transfer details.
- Actual byte/speed tracking; bilingual light/dark UI and local JSON queue export.
- Explicit public download-link acquisition instead of embedded viewer rendering; no credentials, no BitTorrent dependency.
- Windows setup/start/build scripts; Unix startup script; automated backend tests.
