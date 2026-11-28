"""Unattended VPS setup after the user supplies fields through the installer."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[2]

def main(request_path):
    if os.geteuid()!=0: raise SystemExit('Can quyen root.')
    request=json.loads(Path(request_path).read_text())
    Path(request_path).unlink()  # Admin password remains only in memory/stdin.
    subprocess.run(['bash',str(ROOT/'setup-vps.sh'),'--api-host',urlsplit(request['api']).hostname,
        '--dashboard-origin',request['dashboard'],'--email',request['email']],cwd=ROOT,check=True)
    target=Path('/opt/devyn/app/deploy/oneclick')
    shutil.copytree(ROOT/'deploy/oneclick',target,dirs_exist_ok=True)
    sys.path.insert(0,'/opt/devyn/app/deploy/ubuntu')
    from manage import read_env
    env=dict(os.environ);env.update(read_env())
    worker_env=Path('/etc/devyn/worker.env')
    existing=read_env(worker_env).get('TFCC_WORKER_CREDENTIAL','') if worker_env.exists() else ''
    data={'username':request['username'],'password':request['password'],'platform':'linux',
          'worker_state':'/etc/devyn/worker.json','existing_credential':existing}
    subprocess.run(['/opt/devyn/venv/bin/python',str(target/'accounts.py')],cwd='/opt/devyn/app',env=env,
                   input=json.dumps(data),text=True,check=True)
    credential=json.loads(Path('/etc/devyn/worker.json').read_text())['credential']
    # The worker configuration helper accepts its secret via stdin, never argv.
    subprocess.run(['/opt/devyn/venv/bin/python',str(target/'worker_service.py')],input=credential,
                   text=True,check=True)
    subprocess.run(['/opt/devyn/venv/bin/python',str(target/'accounts.py'),'--wait-online'],
                   env=env,input=json.dumps({'worker_state':'/etc/devyn/worker.json'}),text=True,check=True)
    subprocess.run(['systemctl','is-active','--quiet','devyn-api','devyn-worker'],check=True)
    print('DEVYN da cai xong: API + PostgreSQL + worker 24/7. Mo dashboard de dang nhap.')

if __name__=='__main__':
    main(sys.argv[1])
