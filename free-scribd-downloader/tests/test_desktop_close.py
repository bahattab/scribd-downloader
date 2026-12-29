"""Regression test for desktop lifetime, not a download or public-site test.

The standard suite uses real source-engine subprocesses and HTTP sockets;
the optional --browser mode also closes actual Chromium pages.
"""
from __future__ import annotations
import argparse
import http.client
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desktop_runtime import DesktopLeases, MAX_DESKTOP_CONNECTIONS, verified_endpoint, pe_subsystem
from manager import TransferManager, ManagerClosed
from converters import stop_owned_office_process

# Replace only external browser dispatch for the controlled test subprocess.
# The real app.main/queue, server and lifecycle run unmodified. The transfer
# acquirer is a cancellable deterministic fixture: no network/site is used.
TEST_ENGINE = """
import app,time
from manager import TransferManager
def fixture_acquirer(source,check,progress,rate):
    while True:
        check()
        time.sleep(.05)
def fixture_manager(base):
    return TransferManager(base,acquirer=fixture_acquirer)
app.launch=lambda url:True
app.TransferManager=fixture_manager
raise SystemExit(app.main())
"""


def wait_for(predicate, timeout=12):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        value=predicate()
        if value:return value
        time.sleep(.05)
    raise AssertionError('Condition was not reached before deadline')


class Harness:
    def __init__(self, root):
        self.root=Path(root)/'state'
        self.proc=subprocess.Popen([sys.executable,'-c',TEST_ENGINE,'--data-dir',str(self.root)],
                                   cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        try:
            self.url=wait_for(lambda:verified_endpoint(self.root))
            self.port=int(self.url.rstrip('/').split(':')[-1])
            self.origin=self.url.rstrip('/')
            self.token=self.json('GET','/api/session')[1]['token']
        except BaseException:
            self.close()
            raise

    def _headers(self):
        return {'Content-Type':'application/json','Origin':self.origin,'X-FSD-Token':self.token}

    def json(self, method, path, data=None, headers=None):
        client=http.client.HTTPConnection('127.0.0.1',self.port,timeout=5)
        try:
            client.request(method,path,body=None if data is None else json.dumps(data),
                           headers=self._headers() if headers is None and data is not None else headers or {})
            response=client.getresponse()
            return response.status,json.loads(response.read())
        finally:client.close()

    def lease(self):
        client=http.client.HTTPConnection('127.0.0.1',self.port,timeout=5)
        client.request('POST','/api/desktop-lease',body='{}',headers=self._headers())
        response=client.getresponse()
        assert response.status==200 and response.read(2)==b'.\n'
        return client,response

    def wait_lease(self):
        return wait_for(lambda: 'desktop-window-connected' in
                        (self.root/'runtime.log').read_text(encoding='utf-8'))

    def assert_exit(self):
        started=time.monotonic()
        assert self.proc.wait(timeout=12)==0, 'Engine did not shut down normally'
        assert not (self.root/'runtime.json').exists(), 'Runtime endpoint not removed'
        log=(self.root/'runtime.log').read_text(encoding='utf-8')
        assert 'last-desktop-window-closed' in log and 'engine-stopped' in log
        return time.monotonic()-started

    def close(self):
        if self.proc.poll() is None:
            try:self.json('POST','/api/shutdown',{})
            except Exception:pass
            try:self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=10)


def close_lease(pair):
    client,response=pair
    response.close();client.close()


class DesktopCloseTests(unittest.TestCase):
    def test_lease_clock_limits_and_grace(self):
        now=[0.]
        lease=DesktopLeases(startup=8,grace=3,clock=lambda:now[0])
        now[0]=7
        self.assertFalse(lease.expired())
        for _ in range(MAX_DESKTOP_CONNECTIONS):self.assertTrue(lease.acquire())
        self.assertFalse(lease.acquire())
        now[0]=1000
        self.assertFalse(lease.expired(),'An open minimized UI must not time out')
        for _ in range(MAX_DESKTOP_CONNECTIONS):lease.release()
        now[0]=1002
        self.assertFalse(lease.expired())
        self.assertTrue(lease.acquire())
        now[0]=1005
        self.assertFalse(lease.expired(),'Reload claimed a new lease')
        lease.release()
        now[0]=1008
        self.assertTrue(lease.expired())
        self.assertFalse(lease.acquire())
        now[0]=0
        missing=DesktopLeases(startup=2,clock=lambda:now[0])
        now[0]=3
        self.assertTrue(missing.expired(),'No window was launched')

    def test_post_close_mutations_cannot_change_saved_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)/'state'
            manager=TransferManager(base,default_folder=Path(folder))
            try:
                ident=manager.add(['https://example.org/file.pdf'],['pdf'],'Test',folder,True,True)['ids'][0]
                manager.begin_close()
                saved=manager.file.read_bytes()
                for call in (
                    lambda: manager.add(['https://example.org/new.pdf'],['pdf'],'Test',folder,True,True),
                    lambda: manager.edit_job({'id':ident,'title':'Changed'}),
                    lambda: manager.action('remove',[ident]),
                    lambda: manager.action('resume',[ident]),
                    lambda: manager.update_settings({'workers':3}),
                    lambda: manager._store_search_result({'results':[]}),
                ):
                    with self.assertRaises(ManagerClosed):call()
                self.assertEqual(manager.file.read_bytes(),saved)
                self.assertFalse(manager.podcast_searches)
            finally:manager.close()

    @unittest.skipUnless(sys.platform.startswith('linux'), 'Linux process groups')
    def test_owned_converter_tree_cleanup(self):
        code='import subprocess,sys,time; p=subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"]);print(p.pid,flush=True);time.sleep(60)'
        unrelated=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
        proc=subprocess.Popen([sys.executable,'-c',code],stdout=subprocess.PIPE,text=True,start_new_session=True)
        try:
            child=int(proc.stdout.readline())
            stop_owned_office_process(proc)
            self.assertIsNotNone(proc.poll())
            def gone():
                try:return Path(f'/proc/{child}/stat').read_text().split(') ',1)[1][0]=='Z'
                except FileNotFoundError:return True
            wait_for(gone,timeout=3)
            self.assertIsNone(unrelated.poll(),'Unrelated process must survive')
        finally:
            stop_owned_office_process(proc)
            proc.stdout.close()
            unrelated.kill();unrelated.wait(timeout=2)

    def test_real_engine_last_connection_closes_and_pauses_job(self):
        with tempfile.TemporaryDirectory() as folder:
            app=Harness(folder)
            try:
                self.assertEqual(app.json('POST','/api/desktop-lease',{},headers={'Content-Type':'application/json'})[0],403)
                first=app.lease()
                second=app.lease()
                app.wait_lease()
                out=Path(folder)/'out';out.mkdir()
                result=app.json('POST','/api/add',{'urls':['https://example.org/test.pdf'],'formats':['pdf'],'category':'Test',
                                 'folder':str(out),'authorized':True})
                self.assertEqual(result[0],200,result)
                ident=result[1]['ids'][0]
                def active():
                    return next((j for j in app.json('GET','/api/state')[1]['jobs']
                                 if j['id']==ident and j['status']=='Resolving'),None)
                wait_for(active)
                close_lease(first)
                # An additional live UI, even with no polling, keeps the engine alive.
                time.sleep(4.5)
                self.assertIsNone(app.proc.poll())
                close_lease(second)
                time.sleep(.25)
                reloaded=app.lease()
                time.sleep(4.5)
                self.assertIsNone(app.proc.poll(),'Reload grace should keep replacement UI usable')
                close_lease(reloaded)
                elapsed=app.assert_exit()
                self.assertLess(elapsed,8)
                queue=json.loads((app.root/'queue.json').read_text(encoding='utf-8'))
                job=next(j for j in queue['jobs'] if j['id']==ident)
                self.assertEqual(job['status'],'Paused')
                self.assertEqual(job['speed'],0)
                self.assertFalse(job['outputs'])
            finally:app.close()


def exercise_browser():
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as folder:
        app=Harness(folder)
        try:
            with sync_playwright() as p:
                opts={'headless':True}
                if os.environ.get('FSD_TEST_CHROMIUM'):opts['executable_path']=os.environ['FSD_TEST_CHROMIUM']
                if os.name!='nt' and hasattr(os,'geteuid') and os.geteuid()==0:opts['args']=['--no-sandbox']
                browser=p.chromium.launch(**opts)
                try:
                    context=browser.new_context()
                    page=context.new_page()
                    page.goto(app.url,wait_until='domcontentloaded')
                    app.wait_lease()
                    page.reload(wait_until='domcontentloaded')
                    # Leave a different page active to test backgrounding the UI.
                    other=context.new_page()
                    other.goto('about:blank')
                    other.bring_to_front()
                    time.sleep(5)
                    assert app.proc.poll() is None,'Reload or background UI stopped the application'
                    page.close()
                    elapsed=app.assert_exit()
                    assert other.evaluate('1+1')==2,'Unrelated browser page must remain open'
                    assert elapsed<8,f'Close was too slow: {elapsed:.2f}s'
                    return {'ok':True,'closeSeconds':round(elapsed,3),'reload':True,'background':True,
                            'unrelatedPageKept':True,'engineStopped':True,'runtimeRemoved':True}
                finally:browser.close()
        finally:app.close()


def exercise_windows_exe(exe):
    """Interactive native Windows smoke test; never close an existing window."""
    if os.name!='nt':raise RuntimeError('The packaged Windows GUI test requires an interactive Windows desktop.')
    import ctypes
    from ctypes import wintypes
    user=ctypes.WinDLL('user32',use_last_error=True)
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
    user.EnumWindows.argtypes=[callback_type,wintypes.LPARAM]
    user.GetClassNameW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.GetWindowTextW.argtypes=[wintypes.HWND,wintypes.LPWSTR,ctypes.c_int]
    user.PostMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
    def matching():
        hits=set()
        @callback_type
        def collect(hwnd,_):
            title=ctypes.create_unicode_buffer(256);class_name=ctypes.create_unicode_buffer(256)
            user.GetWindowTextW(hwnd,title,len(title));user.GetClassNameW(hwnd,class_name,len(class_name))
            if class_name.value=='Chrome_WidgetWin_1' and title.value in ('Free Scribd Downloader','Free Scribd Downloader - Microsoft Edge'):
                hits.add(hwnd)
            return True
        user.EnumWindows(collect,0)
        return hits
    assert pe_subsystem(exe)==2,'EXE must use Windows GUI subsystem'
    before=matching()
    with tempfile.TemporaryDirectory() as folder:
        base=Path(folder)/'state'
        proc=subprocess.Popen([str(exe.resolve()),'--data-dir',str(base)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            url=wait_for(lambda:verified_endpoint(base),timeout=60)
            wait_for(lambda:'desktop-window-connected' in (base/'runtime.log').read_text(encoding='utf-8'),timeout=60)
            windows=wait_for(lambda:matching()-before,timeout=15)
            assert len(windows)==1,'Cannot unambiguously identify a newly created application window.'
            start=time.monotonic()
            assert user.PostMessageW(next(iter(windows)),0x0010,0,0),'Unable to close application window'
            assert proc.wait(timeout=15)==0
            elapsed=time.monotonic()-start
            assert not (base/'runtime.json').exists()
            log=(base/'runtime.log').read_text(encoding='utf-8')
            assert 'last-desktop-window-closed' in log and 'engine-stopped' in log
            return {'ok':True,'guiSubsystem':True,'nativeWindowClosed':True,'engineStopped':True,
                    'runtimeRemoved':True,'closeSeconds':round(elapsed,3)}
        finally:
            if proc.poll() is None:
                # Only stop the test executable we created; never a shared
                # system browser or pre-existing application.
                proc.kill();proc.wait(timeout=10)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--browser',action='store_true')
    parser.add_argument('--exe',type=Path)
    parser.add_argument('--report',type=Path)
    options,rest=parser.parse_known_args()
    if options.browser or options.exe:
        data=exercise_windows_exe(options.exe) if options.exe else exercise_browser()
        encoded=json.dumps(data,indent=2)+'\n'
        if options.report:options.report.write_text(encoded,encoding='utf-8')
        print(encoded,end='')
    else:unittest.main(argv=[sys.argv[0],*rest])
