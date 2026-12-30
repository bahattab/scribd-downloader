"""Regression tests for remembered destinations, transfer edits and clipboard privacy."""
import http.client
import json
import os
from pathlib import Path
import tempfile
import threading
import select
import socket
import time
import unittest
from unittest.mock import patch

from app import make_server
from clipboard_links import extract_clipboard_links, windows_clipboard_links, MAX_CLIPBOARD_BYTES
from manager import TransferManager, fixture_pdf


class TransferEditingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()  # Windows may expose a short 8.3 temporary path.
        self.default = self.root / "default"
        self.other = self.root / "chosen"
        self.third = self.root / "third"
        for folder in (self.default, self.other, self.third):
            folder.mkdir()
        self.manager = self.create_manager()

    def create_manager(self):
        return TransferManager(self.root / "state", acquirer=lambda *args: (fixture_pdf(), "pdf", "Resolved title"),
                               default_folder=self.default)

    def tearDown(self):
        self.manager.close()
        self.temp.cleanup()

    def add(self, urls, folder=None, formats=None, **kwargs):
        return self.manager.add(urls, formats or ["pdf"], "Research", str(folder or self.default),
                                True, True, **kwargs)["ids"]

    def job(self, identifier):
        return next(j for j in self.manager.snapshot()["jobs"] if j["id"] == identifier)

    def settings_folder(self):
        return self.manager.snapshot()["settings"]["folder"]

    def test_category_history_creation_edit_bulk_and_restart(self):
        a=self.add(["https://example.org/one.pdf"])[0]
        b=self.manager.add(["https://example.org/two.pdf"],["pdf"],"بحث ميداني",str(self.default),True,True)["ids"][0]
        self.assertEqual(self.manager.snapshot()["settings"]["categoryHistory"],["Research","بحث ميداني"])
        self.manager.edit_job({"id":a,"category":"New category"})
        self.manager.action("category",[a,b],"Research")
        self.assertEqual(self.manager.snapshot()["settings"]["categoryHistory"],["بحث ميداني","New category","Research"])
        self.assertEqual(self.job(a)["category"],"Research")
        self.assertEqual(self.job(b)["category"],"Research")
        self.manager.action("remove",[a,b])
        self.manager.close()
        self.manager=self.create_manager()
        self.assertEqual(self.manager.snapshot()["jobs"],[])
        self.assertEqual(self.manager.snapshot()["settings"]["categoryHistory"],["بحث ميداني","New category","Research"])

    def test_category_history_rolls_back_and_validates(self):
        a=self.add(["https://example.org/one.pdf"])[0]
        baseline=self.manager.snapshot()["settings"]["categoryHistory"]
        with patch.object(self.manager,"save",side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                self.manager.action("category",[a],"Do not save")
            with self.assertRaises(OSError):
                self.manager.edit_job({"id":a,"category":"Do not save"})
        self.assertEqual(self.job(a)["category"],"Research")
        self.assertEqual(self.manager.snapshot()["settings"]["categoryHistory"],baseline)
        with self.assertRaises(ValueError):
            self.manager.action("category",[a],"bad\ncategory")
        self.manager.action("category",[],"Unused choice")
        self.assertEqual(self.manager.snapshot()["settings"]["categoryHistory"],baseline)

    def test_document_folder_persists_only_when_a_job_is_created(self):
        self.add(["https://example.org/one.pdf"], self.other)
        self.assertEqual(self.settings_folder(), str(self.other))
        self.assertEqual(self.add(["https://example.org/one.pdf"], self.third), [])
        self.assertEqual(self.settings_folder(), str(self.other))
        with self.assertRaises(ValueError):
            self.manager.add(["https://example.org/two.pdf"], ["pdf"], "", str(self.third), False, True)
        with self.assertRaises(ValueError):
            self.add(["https://example.org/two.pdf"], self.root / "missing")
        self.assertEqual(self.settings_folder(), str(self.other))
        self.manager.close()
        self.manager = self.create_manager()
        self.assertEqual(self.settings_folder(), str(self.other))
        self.other.rmdir()
        self.manager.close()
        self.manager = self.create_manager()
        self.assertEqual(self.settings_folder(), str(self.default))
        self.assertEqual(self.manager.snapshot()["settings"]["preferredFolder"], str(self.other))
        self.other.mkdir()
        self.manager.close()
        self.manager = self.create_manager()
        self.assertEqual(self.settings_folder(), str(self.other))

    def test_atomic_add_failure_rolls_back_folder_and_import(self):
        before = self.manager.file.read_bytes()
        with patch.object(self.manager, "save", side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                self.add([], self.other, local=("Original.pdf", fixture_pdf()))
        self.assertEqual(self.settings_folder(), str(self.default))
        self.assertEqual(self.manager.snapshot()["jobs"], [])
        self.assertEqual(self.manager.snapshot()["logs"], [])
        self.assertEqual(list(self.manager.uploads.iterdir()), [])
        self.assertEqual(self.manager.file.read_bytes(), before)
        self.add([], self.other, local=("Original.pdf", fixture_pdf()))
        self.assertEqual(self.settings_folder(), str(self.other))

    def test_podcast_folder_remember_and_duplicate_preserve(self):
        fixture={"title":"Spoken word test","publisher":"Example Publisher",
                 "source":"https://www.everand.com/podcast-show/1",
                 "feed":"https://example.org/feed.xml","mappingNote":"fixture",
                 "episodes":[{"title":"Talk","guid":"1","url":"https://example.org/talk.mp3",
                              "length":100,"date":"Tue, 01 Dec 2026 08:00:00 GMT","bulkEligible":True}]}
        with patch("manager.list_feed", return_value=fixture):
            ticket=self.manager.preview_podcasts(fixture["source"])["ticket"]
        before=self.manager.file.read_bytes()
        with patch.object(self.manager,"save",side_effect=OSError("disk failure")),self.assertRaises(OSError):
            self.manager.add_podcasts(ticket,[0],str(self.other),True,True)
        self.assertEqual(self.settings_folder(),str(self.default))
        self.assertEqual(self.manager.file.read_bytes(),before)
        result=self.manager.add_podcasts(ticket,[0],str(self.other),True,True)
        self.assertEqual(self.settings_folder(),str(self.other))
        repeat=self.manager.add_podcasts(ticket,[0],str(self.third),True,True)
        self.assertEqual(repeat,{"ids":[],"duplicates":1})
        self.assertEqual(self.settings_folder(),str(self.other))
        identifier=result["ids"][0]
        with self.assertRaises(ValueError):
            self.manager.edit_job({"id":identifier,"source":"https://example.org/different.mp3","authorized":True})
        with self.assertRaises(ValueError):
            self.manager.edit_job({"id":identifier,"formats":["pdf"],"authorized":True})
        self.assertEqual(self.manager.edit_job({"id":identifier,"title":"New display name","authorized":False})["job"]["title"],"New display name")

    def test_material_changes_reset_and_manual_title_survives_download(self):
        identifier=self.add(["https://example.org/first.pdf"])[0]
        original=self.job(identifier)
        with self.assertRaises(ValueError):
            self.manager.edit_job({"id":identifier,"source":"https://example.org/new.pdf","authorized":False})
        self.assertEqual(self.job(identifier),original)
        changed=self.manager.edit_job({"id":identifier,"source":"https://example.org/new.pdf#fragment",
            "folder":str(self.other),"category":"Updated","title":"Personal title","formats":["pdf","txt"],"authorized":True})["job"]
        self.assertEqual(changed["source"],"https://example.org/new.pdf")
        self.assertEqual(changed["title"],"Personal title")
        self.assertEqual(changed["category"],"Updated")
        self.assertEqual(changed["folder"],str(self.other))
        self.assertEqual(self.settings_folder(),str(self.other))
        self.assertEqual(changed["status"],"Paused")
        self.assertTrue(changed["customTitle"])
        self.manager.close()
        self.manager=self.create_manager()
        self.manager.action("resume",[identifier])
        deadline=time.monotonic()+10
        while time.monotonic()<deadline:
            result=self.job(identifier)
            if result["status"]=="Completed":break
            time.sleep(.1)
        self.assertEqual(result["status"],"Completed",result)
        self.assertEqual(result["title"],"Personal title")
        files={o["format"]:Path(o["path"]) for o in result["outputs"]}
        self.assertEqual(set(files),{"pdf","txt"})
        self.assertTrue(all(p.name.startswith("Personal title.") and p.parent==self.other and p.exists() for p in files.values()))
        for edit in ({"source":"https://example.org/third.pdf"},{"folder":str(self.third)},{"formats":["pdf"]}):
            with self.assertRaises(ValueError):
                self.manager.edit_job({"id":identifier,"authorized":True,**edit})
        changed=self.manager.edit_job({"id":identifier,"title":"Label after completion","category":"Archived","authorized":False})["job"]
        self.assertEqual(changed["outputs"],result["outputs"])
        self.assertEqual(changed["title"],"Label after completion")
        self.assertTrue(all(p.exists() for p in files.values()))

    def test_edit_validation_duplicate_active_and_disk_failure(self):
        a,b=self.add(["https://example.org/a.pdf","https://example.org/b.pdf"])
        original=self.job(a)
        invalid=({"source":"https://example.org/b.pdf"}, {"source":"https://127.0.0.1/file.pdf"},
                 {"source":"https://host.internal/file.pdf"}, {"folder":str(self.root/"missing")},
                 {"formats":["mp3"]},{"title":""},{"sourceType":"podcast"})
        for edit in invalid:
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                self.manager.edit_job({"id":a,"authorized":True,**edit})
            self.assertEqual(self.job(a),original)
        with patch.object(self.manager,"save",side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                self.manager.edit_job({"id":a,"title":"Unsaved title","folder":str(self.other),"authorized":True})
        self.assertEqual(self.job(a),original)
        self.assertEqual(self.settings_folder(),str(self.default))
        with self.manager.lock:
            job=next(j for j in self.manager.jobs if j["id"]==a)
            job["status"]="Downloading"
        with self.assertRaises(ValueError):
            self.manager.edit_job({"id":a,"title":"Active title"})
        with self.manager.lock:job["status"]="Paused"

    def test_official_revalidation_and_local_source_lock(self):
        old="https://www.scribd.com/document/12345678/Old-Title"
        updated="https://www.scribd.com/document/87654321/New-Title"
        identifier=self.add([old],official=True)[0]
        with self.manager.lock:
            job=next(j for j in self.manager.jobs if j["id"]==identifier)
            job.update(identityVerified=True,candidates=[{"title":"old"}],confirmation={"old":True},attempt=7,formatErrors={"pdf":"old"})
        changed=self.manager.edit_job({"id":identifier,"source":updated,"authorized":True})["job"]
        self.assertEqual(changed["official"]["id"],"87654321")
        self.assertFalse(changed["identityVerified"])
        self.assertEqual(changed["candidates"],[])
        self.assertNotIn("confirmation",changed)
        self.assertEqual(changed["attempt"],0)
        self.assertEqual(changed["formatErrors"],{})
        self.assertIn("New Title",changed["title"])
        local=self.add([],local=("Original.pdf",fixture_pdf()))[0]
        with self.assertRaises(ValueError):
            self.manager.edit_job({"id":local,"source":updated,"authorized":True})
        with self.assertRaises(ValueError):
            self.manager.edit_job({"id":identifier,"source":"https://example.org/wrong.pdf","authorized":True})

    def test_http_requires_same_origin_token_before_clipboard_or_edit(self):
        identifier=self.add(["https://example.org/a.pdf"])[0]
        server=make_server(self.manager)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        conn=http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
        origin=f"http://127.0.0.1:{server.server_port}"
        def request(method,path,payload=None,headers=None):
            conn.request(method,path,json.dumps(payload) if payload is not None else None,headers or {})
            response=conn.getresponse()
            return response.status,json.loads(response.read())
        try:
            _,session=request("GET","/api/session")
            headers={"Origin":origin,"X-FSD-Token":session["token"],"Content-Type":"application/json"}
            with patch("app.windows_clipboard_links",return_value=["https://example.org/a.pdf"]) as clipboard:
                self.assertEqual(request("POST","/api/clipboard-links",{})[0],403)
                clipboard.assert_not_called()
                self.assertEqual(request("POST","/api/clipboard-links",{},headers),(200,{"links":["https://example.org/a.pdf"]}))
                clipboard.assert_called_once()
                self.assertEqual(request("POST","/api/clipboard-links",{"secret":"x"},headers)[0],400)
            with patch("app.watch_clipboard",return_value={"supported":True,"cursor":8,"entries":[]}) as watch:
                self.assertEqual(request("POST","/api/clipboard-watch",{"cursor":None})[0],403)
                watch.assert_not_called()
                self.assertEqual(request("POST","/api/clipboard-watch",{"cursor":True},headers)[0],400)
                self.assertEqual(request("POST","/api/clipboard-watch",{"cursor":None},headers)[0],200)
                watch.assert_called_once()
            self.assertEqual(request("POST","/api/settings",{"clipboardMonitor":"false"},headers)[0],400)
            self.assertEqual(request("POST","/api/settings",{"clipboardMonitor":False},headers)[1]["clipboardMonitor"],False)
            self.assertFalse(json.loads(self.manager.file.read_text(encoding="utf-8"))["settings"]["clipboardMonitor"])
            self.assertEqual(request("POST","/api/edit-job",{"id":identifier,"title":"No token"})[0],403)
            status,body=request("POST","/api/edit-job",{"id":identifier,"title":"Valid"},headers)
            self.assertEqual(status,200)
            self.assertEqual(body["job"]["title"],"Valid")
        finally:
            conn.close();server.shutdown();server.server_close();worker.join(5)

    def test_refusal_waits_until_the_body_is_read(self):
        server=make_server(self.manager);worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            with socket.create_connection(("127.0.0.1",server.server_port),timeout=5) as client:
                client.sendall(b"POST /api/edit-job HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 4000\r\n\r\n")
                # Answering first and closing with unread data cancels the reply on Windows.
                self.assertEqual(select.select([client],[],[],.4)[0],[])
                client.sendall(b"x"*4000)
                reply=b""
                while part:=client.recv(4096):reply+=part
            self.assertIn(b" 403 ",reply.split(b"\r\n")[0]);self.assertTrue(reply.endswith(b"}"))
        finally:server.shutdown();server.server_close();worker.join(5)


class ClipboardTests(unittest.TestCase):
    def test_filters_plaintext_duplicates_and_unsafe_links(self):
        content=("Private note. (https://example.org/paper.pdf)\n"
                 "https://example.org/paper.pdf#fragment\n"
                 "<https://www.scribd.com/embeds/123/content>\n"
                 "https://example.org/path(test).\n"
                 "http://example.org/file file:///tmp/file https://127.0.0.1/file.pdf "
                 "https://host.internal/file https://printer.local/file https://user:pass@example.org/file.pdf "
                 "https://www.scribd.com/login https://example.org:99/file")
        self.assertEqual(extract_clipboard_links(content),["https://example.org/paper.pdf",
                         "https://www.scribd.com/document/123","https://example.org/path(test)"])
        self.assertEqual(extract_clipboard_links("Password and non-URL content"),[])
        self.assertEqual(extract_clipboard_links("a"*(MAX_CLIPBOARD_BYTES//2+1)),[])
        self.assertEqual(len(extract_clipboard_links("\n".join(f"https://example.org/{i}.pdf" for i in range(200)))),100)

    @unittest.skipIf(os.name=="nt","Do not read the real clipboard in automated tests")
    def test_native_clipboard_graceful_on_other_systems(self):
        self.assertEqual(windows_clipboard_links(),[])


if __name__=="__main__":
    unittest.main()
