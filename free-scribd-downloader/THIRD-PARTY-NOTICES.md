# Third-party components
The distributed executable bundles Python, pypdf, python-docx, lxml, typing_extensions, Tcl/Tk and the PyInstaller bootloader. Individual license notices shipped with installed package metadata are collected into third-party-licenses by the builder. See https://www.python.org/downloads/ ; https://github.com/py-pdf/pypdf ; https://github.com/python-openxml/python-docx ; https://lxml.de/ ; https://github.com/python/typing_extensions ; https://www.tcl-lang.org/ ; https://pyinstaller.org/ (GPL with bootloader exception). Windows setup uses Inno Setup, https://jrsoftware.org/isinfo.php. The optional LibreOffice converter is not bundled. REA and Playwright are QA tools, not bundled dependencies. qBittorrent is a functional reference and is not bundled or used as an engine.

0.6.6 also bundles Pillow (https://github.com/python-pillow/Pillow) and TinyTag (https://github.com/tinytag/tinytag); license notices are collected by the builder. Mutagen (https://github.com/quodlibet/mutagen) is an independent QA-only verifier and is not bundled. The reference downloader repositories are functional research only, not bundled code.

0.6.9 bundles websockets (https://github.com/python-websockets/websockets) for the local loopback-only connection to a fresh installed Chromium browser. The browser itself is not redistributed; its normal sandbox is retained. Package license notices are collected by the builder.

## Tesseract OCR (Windows release 0.6.15)

Tesseract OCR 5.5.0 (Apache-2.0): https://github.com/tesseract-ocr/tesseract/tree/5.5.0 — Windows x64 upstream UB Mannheim installer, SHA-256 pinned to the published checksum from https://community.chocolatey.org/packages/tesseract/5.5.0.20241111 . The installer asset is at https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.0 .

English and Arabic LSTM language data from tessdata_fast (Apache-2.0), pinned source commit https://github.com/tesseract-ocr/tessdata_fast/tree/65727574dfcd264acbb0c3e07860e4e9e9b22185 . The Windows release keeps the original project/model licenses, the upstream runtime dependency notices and source provenance in its `ocr/` directory. No proprietary OCR service is used.
