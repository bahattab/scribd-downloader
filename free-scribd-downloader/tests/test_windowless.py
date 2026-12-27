"""Exercise desktop runtime discovery, logging, and the real engine lifecycle.

Run source tests: python -m unittest discover -s tests -p test_windowless.py
Run packaged Windows lifecycle: python tests/test_windowless.py --exe dist/FreeScribdDownloader/FreeScribdDownloader.exe --report qa/windowless-lifecycle.json
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
from pathlib import Path
import secrets
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import make_server
from desktop_runtime import (LOG_NAME, RUNTIME_FILE, RuntimeLog,
                             WINDOWS_GUI_SUBSYSTEM, pe_subsystem,
                             prove, verified_endpoint, write_endpoint)


def request_json(port, method, path, body=None, headers=None):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        client.request(method, path, body=body, headers=headers or {})
        response = client.getresponse()
        return response.status, json.loads(response.read())
    finally:
        client.close()


def exercise_lifecycle(exe=None):
    """The subprocesses and requests are real; no browser or network services."""
    if exe is not None:
        assert pe_subsystem(exe) == WINDOWS_GUI_SUBSYSTEM
    checks = {}
    with tempfile.TemporaryDirectory(prefix="fsd-windowless-") as temporary:
        base = Path(temporary) / "state"
        prefix = [str(exe.resolve())] if exe else [sys.executable, str(ROOT / "app.py")]
        command = prefix + ["--data-dir", str(base), "--no-browser"]
        env = os.environ.copy()
        env.update(HOME=temporary, USERPROFILE=temporary)
        process = subprocess.Popen(command, cwd=ROOT, env=env,
                                   stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 90
            endpoint = None
            while time.monotonic() < deadline:
                assert process.poll() is None, "Engine exited prematurely"
                endpoint = verified_endpoint(base)
                if endpoint:
                    break
                time.sleep(.1)
            assert endpoint, "Runtime endpoint was not established"
            port = int(endpoint.removeprefix("http://127.0.0.1:").rstrip("/"))
            assert request_json(port, "GET", "/api/health")[1]["status"] == "ok"
            checks["verified_loopback_engine"] = True
            duplicate = subprocess.run(command, cwd=ROOT, env=env,
                                       stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, timeout=90)
            assert duplicate.returncode == 2, f"Duplicate status: {duplicate.returncode}"
            assert verified_endpoint(base) == endpoint
            checks["single_queue_writer"] = True
            if exe is None:
                # Exercise the second desktop-click path against the real
                # other process, substituting only the external browser launch.
                from app import main
                with patch("sys.argv", ["app.py", "--data-dir", str(base)]), \
                     patch("app.launch", return_value=True) as launch:
                    assert main() == 0
                    launch.assert_called_once_with(endpoint)
                checks["duplicate_desktop_reopens_verified_engine"] = True
            _, session = request_json(port, "GET", "/api/session")
            headers = {"Content-Type": "application/json",
                       "Origin": endpoint.rstrip("/"), "X-FSD-Token": session["token"]}
            status, body = request_json(port, "POST", "/api/shutdown", b"{}", headers)
            assert status == 200 and body == {"ok": True}
            assert process.wait(timeout=30) == 0
            checks["graceful_exit"] = True
            assert not (base / RUNTIME_FILE).exists()
            assert verified_endpoint(base) is None
            checks["runtime_metadata_removed"] = True
            content = (base / LOG_NAME).read_text(encoding="utf-8")
            assert "engine-ready" in content and "engine-stopped" in content
            checks["diagnostics_persisted"] = True
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=30)
    return checks


class DesktopRuntimeTests(unittest.TestCase):
    def test_pe_subsystem(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.exe"
            for magic in (0x10B, 0x20B):
                for subsystem in (2, 3):
                    content = bytearray(512)
                    content[:2] = b"MZ"
                    struct.pack_into("<I", content, 60, 128)
                    content[128:132] = b"PE\0\0"
                    struct.pack_into("<H", content, 148, 224)
                    struct.pack_into("<H", content, 152, magic)
                    struct.pack_into("<H", content, 220, subsystem)
                    path.write_bytes(content)
                    with self.subTest(magic=magic, subsystem=subsystem):
                        self.assertEqual(pe_subsystem(path), subsystem)
            path.write_bytes(b"MZ")
            with self.assertRaises(ValueError):
                pe_subsystem(path)

    def test_verified_endpoint_rejects_stale_metadata(self):
        secret = secrets.token_hex(32)
        server = make_server(SimpleNamespace(_store_search_result=lambda value: None),
                             runtime_secret=secret)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        port = server.server_port
        try:
            with tempfile.TemporaryDirectory() as folder:
                base = Path(folder)
                write_endpoint(base, port, secret)
                self.assertEqual(verified_endpoint(base), f"http://127.0.0.1:{port}/")
                write_endpoint(base, port, secrets.token_hex(32))
                self.assertIsNone(verified_endpoint(base))
                (base / RUNTIME_FILE).write_text('{"port":true,"secret":"x"}')
                self.assertIsNone(verified_endpoint(base))
                (base / RUNTIME_FILE).write_bytes(b" " * 513)
                self.assertIsNone(verified_endpoint(base))
            challenge = secrets.token_hex(16)
            path = "/api/runtime-proof"
            self.assertEqual(request_json(port, "GET", path,
                             headers={"X-FSD-Challenge": challenge}),
                             (200, {"proof": prove(secret, challenge)}))
            self.assertEqual(request_json(port, "GET", path)[0], 403)
            self.assertEqual(request_json(port, "GET", path,
                             headers={"X-FSD-Challenge": challenge,
                                      "Sec-Fetch-Site": "cross-site"})[0], 403)
        finally:
            server.shutdown()
            worker.join(5)
            server.server_close()

    def test_rotating_log_has_no_exception_messages(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            log = RuntimeLog(base)
            try:
                for _ in range(1800):
                    log.event("engine-testing", ValueError("private.example/secret"))
            finally:
                log.close()
            artifacts = list(base.glob("runtime.log*"))
            self.assertEqual(len(artifacts), 2)
            self.assertTrue(all(path.stat().st_size <= 65536 for path in artifacts))
            contents = "".join(path.read_text(encoding="utf-8") for path in artifacts)
            self.assertIn("error=ValueError", contents)
            self.assertNotIn("private.example", contents)

    def test_real_source_engine_lifecycle(self):
        self.assertTrue(all(exercise_lifecycle().values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--report", type=Path)
    options, rest = parser.parse_known_args()
    if options.exe:
        result = {"ok": False, "checks": {}}
        try:
            result["pe_subsystem"] = pe_subsystem(options.exe)
            result["checks"] = exercise_lifecycle(options.exe)
            result["ok"] = result["pe_subsystem"] == WINDOWS_GUI_SUBSYSTEM and all(result["checks"].values())
        finally:
            if options.report:
                options.report.parent.mkdir(parents=True, exist_ok=True)
                options.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["ok"] else 1)
    unittest.main(argv=[sys.argv[0], *rest])
