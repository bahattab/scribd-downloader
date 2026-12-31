# Third-party components
The distributed executable bundles Python, pypdf, python-docx, lxml, typing_extensions, Tcl/Tk and the PyInstaller bootloader. Individual license notices shipped with installed package metadata are collected into third-party-licenses by the builder. See https://www.python.org/downloads/ ; https://github.com/py-pdf/pypdf ; https://github.com/python-openxml/python-docx ; https://lxml.de/ ; https://github.com/python/typing_extensions ; https://www.tcl-lang.org/ ; https://pyinstaller.org/ (GPL with bootloader exception). Windows setup uses Inno Setup, https://jrsoftware.org/isinfo.php. REA and Playwright are QA tools, not bundled dependencies. qBittorrent is a functional reference and is not bundled or used as an engine.

0.6.6 also bundles Pillow (https://github.com/python-pillow/Pillow) and TinyTag (https://github.com/tinytag/tinytag); license notices are collected by the builder. Mutagen (https://github.com/quodlibet/mutagen) is an independent QA-only verifier and is not bundled. Of the reference downloader repositories, only the two listed under "Page engine" contributed to the code.

0.6.9 bundles websockets (https://github.com/python-websockets/websockets) for the local loopback-only connection to a fresh installed Chromium browser. The browser itself is not redistributed; its normal sandbox is retained. Package license notices are collected by the builder.

## Tesseract OCR (Windows release 0.6.15)

Tesseract OCR 5.5.0 (Apache-2.0): https://github.com/tesseract-ocr/tesseract/tree/5.5.0 — Windows x64 upstream UB Mannheim installer, SHA-256 pinned to the published checksum from https://community.chocolatey.org/packages/tesseract/5.5.0.20241111 . The installer asset is at https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.0 .

English and Arabic LSTM language data from tessdata_fast (Apache-2.0), pinned source commit https://github.com/tesseract-ocr/tessdata_fast/tree/65727574dfcd264acbb0c3e07860e4e9e9b22185 . The Windows release keeps the original project/model licenses, the upstream runtime dependency notices and source provenance in its `ocr/` directory. No proprietary OCR service is used.


## Document conversion (0.7.1)

LibreOffice and its Microsoft runtime files, which 0.7.0 contained, are no longer distributed. The app starts Microsoft Office, LibreOffice, Edge or Chrome only when they are already installed; none of them is included, and their makers do not endorse this app.

- PDFium through pypdfium2 (BSD-3-Clause and Apache-2.0, with PDFium's dependency licenses in the package): https://github.com/pypdfium2-team/pypdfium2
- python-pptx (MIT): https://github.com/scanny/python-pptx , with XlsxWriter (BSD-2-Clause): https://github.com/jmcnamara/XlsxWriter
- mammoth (BSD-2-Clause): https://github.com/mwilliamson/python-mammoth , with cobble (its package metadata states the 2-Clause BSD license and includes no license file): https://github.com/mwilliamson/python-cobble
- pywin32 (PSF license, with component licenses in the package; Windows only): https://github.com/mhammond/pywin32

## Page engine (0.7.0)

`viewer_engine.py` ports the page loading, printing and merging sequence of https://github.com/themrsami/scribd-downloader (its README states the MIT license; the repository has no license file), as carried in this repository's 0.5.0 release. The SlideShare slide approach follows https://github.com/luigi8bits/scribd-dl (MIT, Copyright (c) 2024 ray.yukawai).
