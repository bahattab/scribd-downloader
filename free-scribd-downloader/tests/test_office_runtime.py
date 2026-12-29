"""Frozen Office selection and prepared-runtime integrity regression tests."""
from __future__ import annotations
import importlib.util
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import documents

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('office_manifest_test',ROOT/'build'/'office_manifest.py')
manifest=importlib.util.module_from_spec(spec);spec.loader.exec_module(manifest)


class OfficeSelectionTests(unittest.TestCase):
    def test_frozen_windows_uses_only_app_local_office(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            exe=root/'FreeScribdDownloader.exe';exe.touch()
            system=root/'SystemOffice';system.mkdir()
            wrong=system/'soffice.exe';wrong.touch()
            with patch.object(documents.sys,'platform','win32'),patch.object(documents.sys,'frozen',True,create=True),patch.object(documents.sys,'executable',str(exe)),patch.object(documents.shutil,'which',return_value=str(wrong)) as search:
                self.assertIsNone(documents.office_binary())
                search.assert_not_called()
                with self.assertRaisesRegex(documents.Unavailable,'Reinstall the complete application'):
                    documents.make_pdf(b'text','txt',lambda:None)
                program=root/'office'/'program';program.mkdir(parents=True)
                (program/'soffice.exe').touch();(program/'soffice.com').touch()
                self.assertTrue(Path(documents.office_binary()).samefile(program/'soffice.com'))
                search.assert_not_called()
                with patch.dict(os.environ,{'PATH':str(system),'UNO_PATH':'x','PYTHONHOME':'y'}):
                    env=documents.office_environment(program/'soffice.com')
                    self.assertNotIn(str(system),env['PATH'])
                    self.assertIn(str(program),env['PATH'])
                    self.assertNotIn('UNO_PATH',env);self.assertNotIn('PYTHONHOME',env)
    def test_source_windows_prefers_prepared_runtime_then_system(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            app=root/'documents.py'
            local=root/'build'/'office-runtime'/'program';local.mkdir(parents=True)
            (local/'soffice.com').touch()
            other=root/'LibreOffice'/'program';other.mkdir(parents=True)
            (other/'soffice.exe').touch()
            with patch.object(documents.sys,'platform','win32'),patch.object(documents.sys,'frozen',False,create=True),patch.object(documents,'__file__',str(app)),patch.dict(os.environ,{'ProgramFiles':str(root)},clear=True),patch.object(documents.shutil,'which',return_value=None):
                self.assertTrue(Path(documents.office_binary()).samefile(local/'soffice.com'))
                (local/'soffice.com').unlink()
                self.assertTrue(Path(documents.office_binary()).samefile(other/'soffice.exe'))
    def test_prepared_manifest_rejects_CHANGED_file_and_mismatched_crt(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            (root/'program').mkdir();(root/'share').mkdir()
            files=('program/soffice.com','program/soffice.exe','program/soffice.bin',
                   'program/bootstrap.ini','program/fundamental.ini','share/sample','OFFICE-PROVENANCE.txt',
                   'program/vcruntime140.dll')
            for name in files:(root/name).write_bytes(b'test')
            (root/'LICENSE.html').write_bytes(b'x'*100001)
            temp_pin={**manifest.PIN,'crtSha256':{'vcruntime140.dll':hashlib.sha256(b'test').hexdigest()}}
            (root/'OFFICE-PIN.json').write_text(json.dumps(temp_pin),encoding='utf-8')
            with patch.object(manifest,'PIN',temp_pin):
                manifest.write_manifest(root)
                self.assertEqual(manifest.verify_manifest(root)['files'],len(files)+2)
                (root/'share/sample').write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'inventory was changed'):manifest.verify_manifest(root)
                (root/'program/vcruntime140.dll').write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'CRT SHA-256 mismatch'):manifest.write_manifest(root)


if __name__=='__main__':
    unittest.main()
