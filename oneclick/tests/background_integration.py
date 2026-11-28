"""Windows regression: installer/panel exit must not terminate API, real DB or worker.

Only the external Cloudflare transport is replaced with a local idle executable;
no Cloudflare or Telegram credentials or messages are used.
"""
import asyncio
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import venv
import httpx
import psutil

assert os.name=='nt'
PACKAGE=Path(__file__).resolve().parents[2]/'build/oneclick/app'

with tempfile.TemporaryDirectory(prefix='devyn-background-') as temporary:
    # Paths with spaces exercise shortcut and process argument quoting.
    os.environ['LOCALAPPDATA']=str(Path(temporary)/'DEVYN test user')
    app=Path(os.environ['LOCALAPPDATA'])/'DEVYN-Full/application'
    shutil.copytree(PACKAGE,app,ignore=shutil.ignore_patterns('__pycache__','build','*.egg-info'))
    sys.path[:0]=[str(app/'deploy/oneclick'),str(app/'deploy/windows-full')]
    import background as bg
    from database import provision
    import portable_pg
    import update_background
    base=bg.base
    # A real Windows profile grants its user access to ancestor directories.
    # Python's private TemporaryDirectory can instead inherit an admin-only ACL.
    portable_pg.grant_current_user_access(Path(temporary))
    venv.EnvBuilder(with_pip=False,system_site_packages=True).create(base.RUNTIME)
    # Model the real install: API/worker are in the private runtime, not merely
    # in the checkout. The updater must replace these imported copies too.
    import app as api_package
    import worker as worker_package
    runtime_packages=base.RUNTIME/'Lib/site-packages'
    for package in (api_package,worker_package):
        shutil.copytree(Path(package.__file__).parent,runtime_packages/package.__name__,dirs_exist_ok=True)
    for relative in ('app/services/jobs.py','worker/forwarding.py'):
        with (runtime_packages/relative).open('a',encoding='utf-8') as stream:
            stream.write('\n# Previous installed runtime version\n')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));api_port=sock.getsockname()[1]
    cfg=base.new_config('https://background.pages.dev','https://api.example.com',portable_pg.free_port(),api_port)
    cfg['portable_postgres']=True
    manager=app/'deploy/oneclick/background.py'
    environment=base.clean_env()
    active=False
    try:
        admin=portable_pg.initialize(base.STATE,cfg['pg_port'])
        asyncio.run(provision(cfg,admin['user'],admin['password']))
        cfg['database_ready']=True;base.save_config(cfg)
        (base.STATE/'media').mkdir(exist_ok=True)
        subprocess.run([str(base.python_exe()),'-m','alembic','upgrade','head'],cwd=app,env=base.api_env(cfg),check=True)
        password='Background-Test-Password-481'
        request={'username':'backgroundadmin','password':password,'platform':'windows','worker_state':str(base.WORKER_CONFIG)}
        subprocess.run([str(base.python_exe()),str(app/'deploy/oneclick/accounts.py')],input=json.dumps(request),
                       text=True,cwd=app,env=base.api_env(cfg),check=True)
        base.secret_file(base.TUNNEL_TOKEN,'ci-only-no-external-tunnel\n')
        base.CLOUDFLARED.parent.mkdir(exist_ok=True)
        source=base.STATE/'ci-tunnel.cs'
        source.write_text('''using System; using System.Threading;
class FakeTunnel { static void Main() { using(var done=new ManualResetEvent(false)) {
Console.CancelKeyPress += (s,e) => { e.Cancel=true; done.Set(); }; done.WaitOne(); } } }
''')
        compiler=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        subprocess.run([str(compiler),'/nologo','/out:'+str(base.CLOUDFLARED),str(source)],check=True)
        # Stop the initialization server; the new supervisor must bring it back itself.
        portable_pg.stop(base.STATE)
        preserved={p:p.read_bytes() for p in (base.CONFIG,base.WORKER_CONFIG,base.TUNNEL_TOKEN,base.STATE/'postgres-admin.json')}
        # The old foreground runner cannot be duplicated or updated while its lock is held.
        with base.runtime_lock():
            try:bg.start()
            except ValueError:pass
            else:raise AssertionError('Started alongside the old foreground runner')
            try:update_background.apply_update()
            except ValueError:pass
            else:raise AssertionError('Updated files while foreground backend held the lock')
        # The updater installs shortcuts and starts from a temporary, exiting command process.
        (app/'deploy/oneclick/control_panel.py').write_text('# Previous installed version\n')
        command="import sys;sys.path.insert(0,sys.argv[1]);import update_background;update_background.apply_update()"
        subprocess.run([str(base.python_exe()),'-X','utf8','-c',command,str(PACKAGE/'deploy/oneclick')],
                       cwd=app,env=environment,check=True,timeout=150)
        active=True
        before=bg.status();assert before['running'] and before['ready'],before
        assert before.get('console_visible') is False,'Backend console is visible'
        assert all(p.read_bytes()==value for p,value in preserved.items()),'Updater changed configuration or credentials'
        assert 'class Panel:' in (app/'deploy/oneclick/control_panel.py').read_text(encoding='utf-8')
        for source,relative in update_background.RUNTIME_PATCHES:
            assert (runtime_packages/relative).read_bytes()==(PACKAGE/source).read_bytes(), 'Runtime code was not updated'
        again=bg.start(True);assert again['pid']==before['pid'],'Duplicate supervisor'
        # Closing the GUI after startup must not send a stop request or own the backend lifetime.
        panel_code="import sys;sys.path.insert(0,sys.argv[1]);import tkinter as tk;from control_panel import Panel;r=tk.Tk();p=Panel(r);r.after(700,r.destroy);r.mainloop()"
        subprocess.run([str(base.python_exe()),'-X','utf8','-c',panel_code,str(app/'deploy/oneclick')],
                       cwd=app,env=environment,check=True,timeout=15)
        time.sleep(2)
        assert bg.status()['pid']==before['pid'] and bg.status()['ready'],'Panel exit killed backend'
        with httpx.Client(base_url=f'http://127.0.0.1:{api_port}',trust_env=False,timeout=10) as client:
            login=client.post('/api/auth/login',json={'username':'backgroundadmin','password':password})
            assert login.status_code==200,login.text
            headers={'Cookie':login.headers['set-cookie'].split(';',1)[0]}
            worker_id=json.loads(preserved[base.WORKER_CONFIG])['id']
            for _ in range(60):
                rows=client.get('/api/workers',headers=headers).json()['items']
                if any(row['id']==worker_id and row['status']=='online' for row in rows):break
                time.sleep(.5)
            else:raise AssertionError('Worker did not stay Online after installer/panel exit')
        children=psutil.Process(before['pid']).children(recursive=True)
        # Verify the actual per-user logon shortcut uses pythonw, then test disabling it.
        check_script=base.STATE/'check-shortcuts.ps1'
        check_script.write_text("$p=Join-Path ([Environment]::GetFolderPath('Startup')) 'DEVYN.lnk'\n"+
            "if (-not (Test-Path $p)) { throw 'Startup shortcut missing' }\n"+
            "$l=(New-Object -ComObject WScript.Shell).CreateShortcut($p)\n"+
            "if (-not $l.TargetPath.EndsWith('pythonw.exe') -or $l.Arguments -notmatch 'start --quiet') { throw 'Wrong startup target' }\n",encoding='utf-8-sig')
        subprocess.run(['powershell.exe','-NoProfile','-File',str(check_script)],check=True)
        bg.install_shortcuts(False)
        assert bg.read_json(base.STATE/'background-settings.json')['autostart'] is False
        # Stop goes through cooperative IPC: worker drains, API/tunnel exit, private PG stops.
        subprocess.run([str(base.python_exe()),'-X','utf8',str(manager),'stop'],env=environment,cwd=app,check=True,timeout=190)
        active=False
        assert not bg.status()['running'] and not base.ready(cfg)
        for process in children:
            try:process.wait(timeout=10)
            except psutil.TimeoutExpired:raise AssertionError(f'Child left running: {process.name()}')
        assert all(p.read_bytes()==value for p,value in preserved.items())
        # Starting a new session ignores a stop request from a prior session.
        base.secret_file(bg.STOP,json.dumps({'id':before['id']}))
        restart=bg.start(True);active=True
        assert restart['id']!=before['id'] and bg.status()['ready']
        # v4 users need no manual console/GUI stop: the updater stops its known
        # supervisor, replaces the runtime, and starts a fresh background session.
        subprocess.run([str(base.python_exe()),'-X','utf8','-c',command,str(PACKAGE/'deploy/oneclick')],
                       cwd=app,env=environment,check=True,timeout=240)
        assert bg.status()['ready'] and bg.status()['id']!=restart['id']
        assert all(p.read_bytes()==value for p,value in preserved.items())
        bg.stop();active=False
        print('PASS: runtime API/worker updated; updater stops/restarts active background; credentials preserved; parent/GUI exit keeps backend Online; hidden console; single supervisor; logon shortcut; graceful restart.')
    except Exception:
        for name in ('background.log','api.log','worker.log'):
            path=base.STATE/'logs'/name
            if path.exists():print(name,path.read_text(encoding='utf-8',errors='replace')[-5000:])
        raise
    finally:
        if bg.status(False)['running']:bg.stop()
        try:portable_pg.stop(base.STATE)
        except subprocess.CalledProcessError:pass
        # Remove only the shortcuts created in this disposable CI user account.
        cleanup="$s=[Environment]::GetFolderPath('Startup');$d=[Environment]::GetFolderPath('Desktop');foreach($p in @((Join-Path $s 'DEVYN.lnk'),(Join-Path $d 'DEVYN.lnk'),(Join-Path $d 'Dung DEVYN.lnk'))) { if(Test-Path $p) { Remove-Item -LiteralPath $p } }"
        subprocess.run(['powershell.exe','-NoProfile','-Command',cleanup],check=True)
