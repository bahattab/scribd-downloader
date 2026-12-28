"""Build and verify platform-native release artifacts.

Run with Python 3.12 and build/requirements.txt installed.
Windows packaging additionally requires Inno Setup 6 (ISCC.exe).
The build fails on a missing compiler, frozen-app self-test failure, or
missing expected artifact. It does not publish anything.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from desktop_runtime import WINDOWS_GUI_SUBSYSTEM, pe_subsystem


ROOT = Path(__file__).resolve().parent
VERSION = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
NAME = "FreeScribdDownloader"
PRODUCT = f"Free-Scribd-Downloader-{VERSION}"
DIST = ROOT / "dist"
RELEASE = ROOT / "release"
WINDOWS = sys.platform == "win32"


def command(args: list[str], timeout: int) -> None:
    print("Running:", subprocess.list2cmdline(args), flush=True)
    subprocess.run(args, cwd=ROOT, timeout=timeout, check=True)


def arch() -> str:
    machine = platform.machine().lower()
    return {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64"}.get(machine, machine)


def find_iscc() -> str:
    candidates = [shutil.which("ISCC.exe")]
    for variable in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if base:
            candidates.append(str(Path(base) / "Inno Setup 6" / "ISCC.exe"))
            candidates.append(str(Path(base) / "Programs" / "Inno Setup 6" / "ISCC.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    raise RuntimeError("Inno Setup 6 (ISCC.exe) is required. Install it from https://jrsoftware.org/isdl.php.")


def build_app(work: Path) -> Path:
    command(
        [
            sys.executable, "-m", "PyInstaller",
            "--noconfirm", "--clean", "--onedir", "--windowed" if WINDOWS else "--console",
            "--name", NAME,
            "--workpath", str(work / "pyinstaller"),
            "--specpath", str(work),
            "--distpath", str(DIST),
            "--add-data", f"{ROOT / 'web'}{os.pathsep}web",
            "--add-data", f"{ROOT / 'tests/fixtures/offline-sample.pptx'}{os.pathsep}offline-fixtures",
            "--add-data", f"{ROOT / 'tests/fixtures/ocr-page-001.png'}{os.pathsep}offline-fixtures",
            "--add-data", f"{ROOT / 'tests/fixtures/ocr-page-002.png'}{os.pathsep}offline-fixtures",
            "--collect-all", "pypdf",
            "--collect-all", "docx",
            "--copy-metadata", "pypdf",
            "--copy-metadata", "python-docx",
            "--copy-metadata", "Pillow",
            "--copy-metadata", "tinytag",
            "--hidden-import", "tkinter.filedialog",
            "--hidden-import", "websockets.sync.client",
            "--copy-metadata", "websockets",
            str(ROOT / "app.py"),
        ],
        1200,
    )
    executable = DIST / NAME / (f"{NAME}.exe" if WINDOWS else NAME)
    if not executable.is_file():
        raise RuntimeError(f"PyInstaller did not produce {executable}")
    if WINDOWS and pe_subsystem(executable) != WINDOWS_GUI_SUBSYSTEM:
        raise RuntimeError("Windows engine is not a GUI-subsystem executable.")
    return executable


def include_ocr_runtime(appdir: Path) -> None:
    """Bundle the pinned runtime prepared by build/prepare_ocr.ps1."""
    if not WINDOWS:
        return
    source = ROOT / "build" / "ocr-runtime"
    required = (
        "tesseract.exe", "tessdata/eng.traineddata", "tessdata/ara.traineddata",
        "tessdata/configs/pdf", "tessdata/configs/txt",
        "LICENSE-tesseract.txt", "LICENSE-tessdata_fast.txt", "OCR-PROVENANCE.txt",
    )
    if any(not (source / file).is_file() for file in required):
        raise RuntimeError("Run build/prepare_ocr.ps1 to prepare the verified English/Arabic OCR runtime.")
    # Re-check the pinned model identities before packaging, even when a
    # developer reruns the builder using an existing prepared directory.
    expected_blobs = {
        "eng.traineddata": "bbef4675053b5b468cdb477053e28b1c698ba08e",
        "ara.traineddata": "c8d129c67821c1592cac46836686b057ecc203dc",
    }
    for name, expected in expected_blobs.items():
        content = (source / "tessdata" / name).read_bytes()
        blob = hashlib.sha1(f"blob {len(content)}\0".encode("ascii") + content).hexdigest()
        if blob != expected:
            raise RuntimeError(f"Prepared OCR model identity mismatch: {name}")
    destination = appdir / "ocr"
    shutil.copytree(source, destination, dirs_exist_ok=True)
    exe = destination / "tesseract.exe"
    data = destination / "tessdata"
    output = subprocess.run(
        [str(exe), "--list-langs", "--tessdata-dir", str(data)],
        cwd=destination, capture_output=True, text=True, check=True, timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if not {"eng", "ara"} <= set(output.stdout.splitlines()):
        raise RuntimeError("The packaged OCR runtime does not provide both required languages.")


def include_office_runtime(appdir: Path) -> None:
    if not WINDOWS:
        return
    source=ROOT/'build'/'office-runtime'
    if not (source/'OFFICE-FILES.json').is_file():
        raise RuntimeError('Run build/prepare_office.ps1 before packaging Windows.')
    verify=runpy.run_path(str(ROOT/'build'/'office_manifest.py'))['verify_manifest']
    verify(source)
    destination=appdir/'office'
    shutil.copytree(source,destination,dirs_exist_ok=True)
    # Verify copied bytes too. Build must fail rather than ship an incomplete
    # offline runtime or silently fall back to a machine Office installation.
    verify(destination)


def verify_app(executable: Path, report: Path) -> None:
    # The application creates an isolated queue for this test; the report
    # must indicate success and the frozen process must exit successfully.
    command([str(executable), "--self-test", str(report)], 180)
    result = json.loads(report.read_text(encoding="utf-8-sig"))
    if result.get("ok") is not True:
        raise RuntimeError("Frozen application failed self-test.")
    if WINDOWS and (pe_subsystem(executable) != WINDOWS_GUI_SUBSYSTEM
                    or result.get("desktop_engine", {}).get("windowless") is not True):
        raise RuntimeError("Frozen Windows engine did not verify as windowless.")
    print("Frozen executable self-test passed.", flush=True)


def include_documentation(appdir: Path) -> None:
    for name in ("README.md", "CHANGELOG.md", "LICENSE", "THIRD-PARTY-NOTICES.md", "PRIVACY.md"):
        source = ROOT / name
        if source.is_file():
            shutil.copy2(source, appdir / name)
    shutil.copytree(ROOT / "browser-extension", appdir / "browser-extension", ignore=shutil.ignore_patterns("tests", "__pycache__"), dirs_exist_ok=True)
    # Collect the distributable licenses found in the installed dependency
    # metadata. Preserve each relative path to avoid filename collisions.
    licenses = appdir / "third-party-licenses"
    dependencies = ("pypdf", "python-docx", "lxml", "typing_extensions", "pyinstaller", "Pillow", "tinytag", "websockets")
    versions = {"python": platform.python_version()}
    # CPython distributions place their license at the installation root
    # (Windows) or in the standard library (many Unix distributions).
    for base in (Path(sys.base_prefix), Path(sysconfig.get_path("stdlib"))):
        for filename in ("LICENSE.txt", "LICENSE"):
            source = base / filename
            if source.is_file():
                destination = licenses / "python" / filename
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
                break
    for dependency in dependencies:
        distribution = importlib.metadata.distribution(dependency)
        versions[dependency] = distribution.version
        for item in distribution.files or []:
            lower = item.name.lower()
            if ".." in item.parts or item.is_absolute():
                continue
            if not (lower.startswith(("license", "copying", "notice")) or "licenses" in item.parts):
                continue
            source = Path(distribution.locate_file(item))
            if source.is_file():
                destination = licenses / dependency / item
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
    (appdir / "build-versions.json").write_text(
        json.dumps(versions, indent=2) + "\n", encoding="utf-8"
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build() -> None:
    system = "Windows" if WINDOWS else ("macOS" if sys.platform == "darwin" else "Linux")
    target = f"{system}-{arch()}"
    iscc = find_iscc() if WINDOWS else None
    if WINDOWS and target != "Windows-x64":
        raise RuntimeError("The Windows installer currently supports x64-compatible systems.")
    RELEASE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fsd-build-", dir=ROOT) as temporary:
        work = Path(temporary)
        stage = work / "release"
        stage.mkdir()
        executable = build_app(work)
        report = stage / f"{PRODUCT}-{target}-self-test.json"
        include_ocr_runtime(executable.parent)
        include_office_runtime(executable.parent)
        verify_app(executable, report)
        offline_report = None
        if WINDOWS:
            offline_report=stage/f"{PRODUCT}-{target}-offline-self-test.json"
            command([sys.executable,str(ROOT/'tests'/'offline_windows_smoke.py'),'--exe',str(executable),'--report',str(offline_report)],240)
        include_documentation(executable.parent)

        archive = Path(
            shutil.make_archive(
                str(stage / f"{PRODUCT}-{target}"),
                "zip" if WINDOWS else "gztar",
                root_dir=executable.parent.parent,
                base_dir=executable.parent.name,
            )
        )
        artifacts = [archive]
        if iscc:
            installer = stage / f"{PRODUCT}-Windows-Setup.exe"
            command(
                [
                    iscc,
                    f"/DAppVersion={VERSION}",
                    f"/O{stage}",
                    str(ROOT / "build" / "windows-installer.iss"),
                ],
                1200,
            )
            if not installer.is_file() or installer.stat().st_size < 1024:
                raise RuntimeError(f"Inno Setup did not produce {installer.name}")
            artifacts.append(installer)

        # Publish locally only after every required build step has succeeded.
        # Checksums cover the binary/archive rather than the smoke-test report.
        checksum_files = []
        for artifact in artifacts:
            checksum = artifact.with_name(artifact.name + ".sha256")
            checksum.write_text(f"{sha256(artifact)}  {artifact.name}\n", encoding="ascii")
            checksum_files.append(checksum)
        for artifact in [*artifacts, *checksum_files, report]+([offline_report] if offline_report else []):
            destination = RELEASE / artifact.name
            os.replace(artifact, destination)
            print(f"Created {destination.relative_to(ROOT)} ({destination.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
