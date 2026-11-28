"""CI-only reproduction of Windows process/token initialization, without a running DB."""
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path[:0]=['build/oneclick/app/deploy/oneclick','build/oneclick/app/deploy/windows-full']
import portable_pg

with tempfile.TemporaryDirectory(prefix='devyn-loader-',ignore_cleanup_errors=True) as temporary:
    state=Path(temporary)
    binary=portable_pg.install(state)
    env=dict(os.environ,PATH=str(binary)+os.pathsep+os.environ['PATH'])
    for label,flags in [('console',0),('no-window',subprocess.CREATE_NO_WINDOW),('new-console',subprocess.CREATE_NEW_CONSOLE)]:
        result=subprocess.run([str(binary/'initdb.exe'),'-D',str(state/label),'-U','ci_test',
                               '--encoding=UTF8','--locale=C','--auth=trust'],
                              creationflags=flags,env=env,cwd=binary,capture_output=True,text=True)
        print(label,hex(result.returncode),result.stdout,result.stderr,flush=True)
    sid=list(csv.reader(subprocess.check_output(['whoami','/user','/fo','csv','/nh'],text=True).splitlines()))[0][1]
    subprocess.run(['icacls',str(state),'/grant',f'*{sid}:(OI)(CI)F','/T','/Q'],check=True)
    result=subprocess.run([str(binary/'initdb.exe'),'-D',str(state/'explicit-user-acl'),'-U','ci_test',
                           '--encoding=UTF8','--locale=C','--auth=trust'],
                          env=env,cwd=binary,capture_output=True,text=True)
    print('explicit-user-acl',hex(result.returncode),result.stdout,result.stderr,flush=True)
