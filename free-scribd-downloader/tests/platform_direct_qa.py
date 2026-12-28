"""Real current-engine anonymous acquisition observations; no release side effects.

Two rights-cleared/author-advertised test documents. Use exactly the application's
ordinary public acquisition path, no cookies, login, hidden URLs, or substitutes.
No fetched contents are retained. A returned candidate is not certified to be
the complete original platform document without separate identity evidence.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import io
import json
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from documents import acquire, NoPublicDownloadLink, Unavailable
from image_discovery import image_manifest_from_response

CASES = (
    {
        "platform": "Scribd",
        "url": "https://www.scribd.com/doc/106122197/Space-Shuttle-Mission-STS-35",
        "basis": "NASA government press kit",
        "expectedPages": 53,
        "reference": "https://www.nasa.gov/wp-content/uploads/2023/05/sts-035-press-kit.pdf",
    },
    {
        "platform": "SlideShare",
        "url": "https://www.slideshare.net/slideshow/powerpoint-background-template-free-download/132527802",
        "basis": "Publisher 24Slides explicitly advertises free template",
        "expectedPages": 32,
        "reference": "https://www.slideshare.net/24Slides",
    },
    {
        "platform": "Scribd",
        "url": "https://www.scribd.com/document/493650750/Research-Process",
        "basis": "User-supplied prior-version reference; not verified free to download",
        "expectedPages": 11,
        "reference": "https://www.scribd.com/document/493650750/Research-Process",
    },
)


def probe(case):
    result = dict(case, acquisition="not completed", completeOriginalVerified=False)
    started = time.monotonic()
    try:
        payload, kind, title = acquire(case["url"], lambda: None, lambda *_: None)
        result.update(acquisition="candidate returned", kind=kind, bytes=len(payload),
                      sha256=hashlib.sha256(payload).hexdigest(), title=title)
        if kind == "pdf":
            from pypdf import PdfReader
            result["candidatePages"] = len(PdfReader(io.BytesIO(payload)).pages)
        elif kind == "pptx":
            import re
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                result["candidatePages"] = sum(bool(re.fullmatch(r"ppt/slides/slide\d+\.xml", n)) for n in archive.namelist())
        result["note"] = "Candidate needs independent matching and origin verification. No content retained."
    except NoPublicDownloadLink as exc:
        result.update(acquisition="unavailable", reason=str(exc)[:400], error=type(exc).__name__)
        # Inspect exactly the already received ordinary response. Probe does
        # not acquire image bytes or count an assembled PDF as a platform original.
        try:
            manifest=image_manifest_from_response(exc.source,exc.final,exc.html,exc.mime,lambda:None)
            result.update(publicPageManifest="complete offered index",publicPageCount=manifest["pageCount"])
        except Unavailable as index_error:
            result.update(publicPageManifest="unavailable",publicPageReason=str(index_error)[:400])
    except Exception as exc:
        result.update(acquisition="unavailable", reason=str(exc)[:400], error=type(exc).__name__)
    result["elapsedSeconds"] = round(time.monotonic() - started, 3)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(probe, CASES))
    report = {"probeCompleted": True, "anonymous": True,
              "candidateContentsRetained": False, "releaseGatePassed": False,
              "scope": "current application acquire() public HTTPS and same-response explicit page manifest check; no viewer or page bytes",
              "results": results}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
