"""Rehearse API restart and PostgreSQL loss on a new local-only test cluster."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]

def wait_status(url, status):
    until = time.monotonic()+15
    while time.monotonic()<until:
        try:
            with urlopen(url, timeout=3) as response:
                if response.status==status:
                    return json.load(response)
        except HTTPError as e:
            if e.code==status:return json.load(e)
        except (URLError, OSError):
            pass
        time.sleep(.1)
    raise RuntimeError(f'{url} did not return {status}')

def main():
    binary=Path(sys.argv[1]).resolve()
    bindir=Path(os.environ.get('PG_BINDIR') or subprocess.check_output(['pg_config','--bindir'],text=True).strip())
    with tempfile.TemporaryDirectory(prefix='devyn-lifecycle-') as tmp, ExitStack() as stack:
        data=Path(tmp)/'pgdata'
        def pg(*args):
            subprocess.run([bindir/args[0],*args[1:]],check=True,stdout=subprocess.DEVNULL)
        pg('initdb','-D',str(data),'-U','fixture','-A','trust','--no-locale','-E','UTF8')
        pg_port=port()
        addr='127.0.0.1:'+str(port())
        opts=f"-h '' -p {pg_port} -k {tmp}"
        def start_db():
            pg('pg_ctl','-D',str(data),'-l',str(Path(tmp)/'postgres.log'),'-o',opts,'start','-w')
        def stop_db():
            if (data/'postmaster.pid').exists():
                pg('pg_ctl','-D',str(data),'stop','-m','fast','-w')
        stack.callback(stop_db)
        env={**os.environ,'TFCC_DATABASE_URL':f'postgresql://fixture@/postgres?host={tmp}&port={pg_port}'}
        env.pop('DEVYN_LEGACY_ORIGIN',None)
        def start_api():
            return subprocess.Popen([str(binary),'-listen',addr],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def stop_api(proc):
            if proc.poll() is None:
                proc.terminate()
                proc.wait(12)
        start_db()
        proc=start_api()
        stack.callback(stop_api,proc)
        live,ready=[f'http://{addr}/health/{name}' for name in ('live','ready')]
        assert wait_status(ready,200)['database']=='up'
        duplicate=start_api()
        stack.callback(stop_api,duplicate)
        assert duplicate.wait(8)!=0
        stop_db()
        assert wait_status(ready,503)['database']=='down'
        assert wait_status(live,200)['status']=='ok'
        start_db()
        assert wait_status(ready,200)['database']=='up'
        stop_api(proc)
        assert proc.returncode==0
        second=start_api()
        stack.callback(stop_api,second)
        assert wait_status(ready,200)['database']=='up'
        stop_api(second)
        assert second.returncode==0
        print('PASS database outage/recovery, liveness, single listener, graceful stop and restart')
if __name__=='__main__':main()
