# Third-party components
The distributed executable bundles Python, pypdf, python-docx, lxml, typing_extensions, Tcl/Tk and the PyInstaller bootloader. Individual license notices shipped with installed package metadata are collected into third-party-licenses by the builder. See https://www.python.org/downloads/ ; https://github.com/py-pdf/pypdf ; https://github.com/python-openxml/python-docx ; https://lxml.de/ ; https://github.com/python/typing_extensions ; https://www.tcl-lang.org/ ; https://pyinstaller.org/ (GPL with bootloader exception). Windows setup uses Inno Setup, https://jrsoftware.org/isinfo.php. The proposed offline Windows package bundles the official LibreOffice conversion runtime as described below. REA and Playwright are QA tools, not bundled dependencies. qBittorrent is a functional reference and is not bundled or used as an engine.

0.6.6 also bundles Pillow (https://github.com/python-pillow/Pillow) and TinyTag (https://github.com/tinytag/tinytag); license notices are collected by the builder. Mutagen (https://github.com/quodlibet/mutagen) is an independent QA-only verifier and is not bundled. Of the reference downloader repositories, only the two listed under "Page engine" contributed to the code.

0.6.9 bundles websockets (https://github.com/python-websockets/websockets) for the local loopback-only connection to a fresh installed Chromium browser. The browser itself is not redistributed; its normal sandbox is retained. Package license notices are collected by the builder.

## Tesseract OCR (Windows release 0.6.15)

Tesseract OCR 5.5.0 (Apache-2.0): https://github.com/tesseract-ocr/tesseract/tree/5.5.0 — Windows x64 upstream UB Mannheim installer, SHA-256 pinned to the published checksum from https://community.chocolatey.org/packages/tesseract/5.5.0.20241111 . The installer asset is at https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.0 .

English and Arabic LSTM language data from tessdata_fast (Apache-2.0), pinned source commit https://github.com/tesseract-ocr/tessdata_fast/tree/65727574dfcd264acbb0c3e07860e4e9e9b22185 . The Windows release keeps the original project/model licenses, the upstream runtime dependency notices and source provenance in its `ocr/` directory. No proprietary OCR service is used.


## LibreOffice (proposed offline Windows package)

LibreOffice 26.8.4.1 x64, distributed by The Document Foundation under MPL 2.0 with additional component licenses in the original installation. https://www.libreoffice.org/licenses/ . Original corresponding source (including auxiliary source archives): https://downloadarchive.documentfoundation.org/libreoffice/old/26.8.4.1/src/ . Exact upstream executable MSI and officially published SHA-256: https://downloadarchive.documentfoundation.org/libreoffice/old/26.8.4.1/win/x86_64/LibreOffice_26.8.4.1_Win_x86-64.msi and https://downloadarchive.documentfoundation.org/libreoffice/old/26.8.4.1/win/x86_64/LibreOffice_26.8.4.1_Win_x86-64.msi.sha256 . The audited hash is ee44cbdb322e78eb730ccc4f6a3363443f71918b8ac7970dd3297a44da4588db.

The builder administratively extracts the original MSI, keeps its complete application tree and license/readme files, and relocates its exact x64 Microsoft Visual C++ runtime DLLs from the same verified cabinet to `office/program/`. No Microsoft runtime file is obtained from the host installation. Individual hash pins and original provenance are included as `office/OFFICE-PIN.json` and `office/OFFICE-PROVENANCE.txt`. Microsoft documentation: https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files . Neither LibreOffice nor Microsoft endorses this separate downloader; conversions run locally with isolated temporary profiles. No browser binary is redistributed.

**Pre-publication review:** the exact Microsoft CRT files are verified from the official LibreOffice MSI for the private QA build. Microsoft redistribution rights depend on the applicable Visual Studio license and redistributable-file terms; downstream redistribution entitlement must be verified before publishing any installer containing those files. See https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files#redistributable-files-and-licensing .

## Page engine (0.7.0)

`viewer_engine.py` ports the page loading, printing and merging sequence of https://github.com/themrsami/scribd-downloader (its README states the MIT license; the repository has no license file), as carried in this repository's 0.5.0 release. The SlideShare slide approach follows https://github.com/luigi8bits/scribd-dl (MIT, Copyright (c) 2024 ray.yukawai).
