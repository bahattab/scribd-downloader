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
