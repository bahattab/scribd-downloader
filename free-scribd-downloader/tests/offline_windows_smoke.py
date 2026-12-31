"""Run the installed/portable Windows binary with no non-OS executable PATH.

Use --block-network on an elevated disposable Windows QA runner to also deny
outbound traffic to the exact executable paths. Always remove created rules.
This is not an assertion that the whole machine was disconnected.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from converters import _browsers, libreoffice

def run(exe: Path, report: Path, block_network: bool, expect: str | None):
    if sys.platform!='win32':raise RuntimeError('This acceptance test requires Windows.')
    exe=exe.resolve(strict=True)
    root=exe.parent
    binaries=[exe,root/'ocr'/'tesseract.exe',*map(Path,_browsers())]
    if libreoffice():binaries+=[Path(libreoffice()).parent/name for name in ('soffice.com','soffice.exe','soffice.bin')]
    if not all(path.is_file() for path in binaries):raise RuntimeError('Application-local executable prerequisites missing.')
    system=Path(os.environ['SystemRoot'])
    netsh=system/'System32'/'netsh.exe'
    env=os.environ.copy()
    env['PATH']=str(system/'System32')+os.pathsep+str(system)
    # Poison ambient OCR setting; the bundled models must be used anyway.
    env['TESSDATA_PREFIX']=str(root/'NONEXISTENT-TEST-DATA')
    result={'ok':False,'noExternalPath':True,'outboundBlocked':False}
    rules=[]
    try:
        if block_network:
            import ctypes
            if not ctypes.windll.shell32.IsUserAnAdmin():
                raise RuntimeError('Firewall QA requires elevated disposable Windows runner.')
            runner=os.environ.get('RUNNER_TEMP')
            if not runner or not root.is_relative_to(Path(runner).resolve(strict=True)):
                raise RuntimeError('Firewall QA may only target a private installation under RUNNER_TEMP.')
            powershell=system/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
            subprocess.run([str(powershell),'-NoProfile','-NonInteractive','-Command',
                            "if (@(Get-NetFirewallProfile | Where-Object { -not $_.Enabled }).Count) { exit 1 }"],
                           capture_output=True,check=True,timeout=30)
            group='FSD-Offline-QA-'+uuid.uuid4().hex
            # Unique rule name: never replace or remove someone else's rule.
            for binary in binaries:
                name=group+'-'+uuid.uuid4().hex
                # Add rule only on disposable elevated runner. Any error
                # prevents this test from claiming outbound blocking.
                subprocess.run([str(netsh),'advfirewall','firewall','add','rule','name='+name,
                                'dir=out','action=block','program='+str(binary),'enable=yes','profile=any'],
                               capture_output=True,check=True,timeout=30)
                rules.append(name)
                # Confirm the exact rule and executable filter are present in the
                # effective policy store rather than trusting netsh's exit alone.
                rule_env=os.environ.copy()
                rule_env['FSD_QA_RULE']=name
                rule_env['FSD_QA_PROGRAM']=str(binary)
                verify=(
                    "$ErrorActionPreference='Stop'; "
                    "$r=@(Get-NetFirewallRule -PolicyStore ActiveStore -DisplayName $env:FSD_QA_RULE); "
                    "if ($r.Count -ne 1 -or $r[0].Enabled -ne 'True' -or "
                    "$r[0].Action -ne 'Block' -or $r[0].Direction -ne 'Outbound') { exit 1 }; "
                    "$f=@($r[0] | Get-NetFirewallApplicationFilter); "
                    "if ($f.Count -ne 1 -or $f[0].Program -ne $env:FSD_QA_PROGRAM) { exit 1 }"
                )
                subprocess.run([str(powershell),'-NoProfile','-NonInteractive','-Command',verify],
                               env=rule_env,capture_output=True,check=True,timeout=30)
            result['activeStoreExactExecutableRulesVerified']=True
            result['outboundBlocked']=True
            result['windowsFirewallProfilesEnabled']=True
        with tempfile.TemporaryDirectory(prefix='fsd-offline-qa-') as directory:
            local_report=Path(directory)/'app-report.json'
            process=subprocess.run([str(exe),'--offline-self-test',str(local_report)],cwd=directory,
                                   env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                   timeout=400)
            result['exitCode']=process.returncode
            if local_report.is_file():result['app']=json.loads(local_report.read_text(encoding='utf-8'))
            app=result.get('app',{})
            checks=app.get('checks',{})
            expected={'bundledOcr','comBinding','docxPdf','docxNote','pptxPdf','txtPdf','matrix','ocrLanguages',
                      'ocrEnglish','ocrArabicMixed','ocrImagePreserved','ocrDocxTxt'}
            result['noBundledOffice']=not (root/'office').exists()
            used=app.get('converters',{})
            wanted={'browser':{'docx':['browser'],'txt':['browser'],'pptx':[]},
                    'libreoffice':{'docx':['libreoffice','browser'],'txt':['libreoffice','browser'],'pptx':['libreoffice']}}
            result['expectedConverters']=expect
            result['ok']=(process.returncode==0 and result['noBundledOffice'] and (expect is None or used==wanted[expect]) and app.get('ok') is True and app.get('frozenWindows') is True
                          and set(checks)==expected and all(v is True for v in checks.values())
                          and app.get('remoteAcquisition') is False and (not block_network or result['outboundBlocked']))
    except Exception as exc:
        result['error']=type(exc).__name__
    finally:
        removed=True
        for name in rules:
            try:
                subprocess.run([str(netsh),'advfirewall','firewall','delete','rule','name='+name],
                               capture_output=True,check=True,timeout=30)
            except Exception:
                removed=False
        result['temporaryRulesRemoved']=removed
        result['ok']=result['ok'] and removed
        report.parent.mkdir(parents=True,exist_ok=True)
        report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(result,indent=2))
    return 0 if result['ok'] else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--exe',required=True,type=Path)
    parser.add_argument('--report',required=True,type=Path)
    parser.add_argument('--block-network',action='store_true')
    parser.add_argument('--expect',choices=('browser','libreoffice'),help='converters that must be found on this computer')
    args=parser.parse_args()
    raise SystemExit(run(args.exe,args.report,args.block_network,args.expect))
