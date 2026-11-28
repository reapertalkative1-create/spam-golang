"""Exercise the fresh install with a random password and an empty worker."""
import argparse
import uuid
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

def finish_form(window, root):
    deadline=time.monotonic()+900
    while window.running and time.monotonic()<deadline:
        root.update()
        time.sleep(.1)
    assert not window.running, 'Installer did not finish'

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('tree',type=Path)
    args=parser.parse_args()
    scripts=(args.tree/'app/deploy/oneclick').resolve()
    sys.path.insert(0,str(scripts))
    password=secrets.token_urlsafe(30)
    values={'install_id':uuid.uuid4().hex,'password':password,'dashboard':'','token':''}
    if os.name=='nt':
        import tkinter as tk
        from unittest.mock import patch
        from wizard import Wizard
        from access import WebPending, verify
        from engine import base
        root=tk.Tk()
        window=Wizard(root,False)
        root.update()
        assert window.button['text']=='Cài đặt'
        window.fields['password'].set(password)
        window.fields['confirm'].set(password)
        with patch('wizard.install_windows',side_effect=ValueError('Lỗi kiểm thử khi cài thư viện.')), patch('wizard.messagebox.showerror'):
            window.button.invoke()
            finish_form(window,root)
            window.copy.invoke()
            assert window.status.get()==root.clipboard_get()=='Lỗi kiểm thử khi cài thư viện.'
        with patch('wizard.messagebox.showerror') as error, patch('wizard.webbrowser.open') as browser:
            window.button.invoke()
            finish_form(window,root)
            if error.call_args:
                raise RuntimeError(error.call_args.args[1])
            assert window.result=='http://localhost:8788'
            browser.assert_called_once_with(window.result)
            assert window.fields['password'].get()==''
        values['install_id']=base.read_config()['install_id']
        # Reopen after local installation. Use a harmless program that exits immediately
        # in place of the connector so the test never contacts a Cloudflare account.
        reopened=Wizard(tk.Toplevel(root),False)
        assert reopened.local_ready and reopened.online.get()
        reopened.fields['dashboard'].set('https://exam\u200bple.org')
        reopened.fields['token'].set('fixture-only-synthetic-token')
        def fake_connector():
            base.CLOUDFLARED.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(Path(os.environ['SystemRoot'])/'System32/where.exe',base.CLOUDFLARED)
        with patch.object(base,'download_cloudflared',side_effect=fake_connector), patch('wizard.install_windows') as reinstall, patch('wizard.verify',side_effect=WebPending('Kiểm tra Tunnel')) as public:
            reopened.button.invoke()
            finish_form(reopened,root)
            public.assert_called_once_with('https://example.org',values['install_id'])
            assert reopened.button['text']=='Kết nối lại' and reopened.result=='http://localhost:8788'
            reopened.fields['dashboard'].set('https://example.net')
            reopened.button.invoke()
            finish_form(reopened,root)
            public.assert_called_with('https://example.net',values['install_id'])
            reinstall.assert_not_called()
        for _ in range(5):
            verify(reopened.result,values['install_id'])
            time.sleep(1)
        root.destroy()
    else:
        values['dashboard']='http://localhost:8788'
        with tempfile.NamedTemporaryFile('w',delete=False) as req:
            json.dump(values,req)
        subprocess.run([sys.executable,str(scripts/'ubuntu.py'),req.name],check=True)
    address='http://localhost:8788'
    def get(path):
        with urllib.request.urlopen(address+path,timeout=10) as response:
            return response.read()
    from access import verify
    verify(address,values['install_id'])
    assert json.loads(get('/health/ready'))['database']=='up'
    index=get('/').decode()
    asset=re.search(r'<script[^>]+src="(/assets/[^"]+)"',index).group(1)
    assert get(asset) and index==get('/work-clusters').decode()
    with urllib.request.urlopen(urllib.request.Request(address+'/api/auth/login',
        data=json.dumps({'username':'admin','password':password}).encode(),
        headers={'Content-Type':'application/json'})) as response:
        cookie=response.headers['Set-Cookie'].split(';')[0]
        assert json.load(response)['user']['username']=='admin'
    with urllib.request.urlopen(urllib.request.Request(address+'/api/workers',headers={'Cookie':cookie})) as response:
        workers=json.load(response)['items']
        assert len(workers)==1 and workers[0]['status']=='online'
    if os.name=='nt':
        import engine
        base=engine.base
        manager=base.STATE/'application/deploy/oneclick/background.py'
        env=base.clean_env()
        for action in (['stop'],['start','--wait'],['stop']):
            subprocess.run([base.python_exe(),manager,*action],env=env,check=True)
    print('PASS fresh installation, dashboard assets, login, worker online',flush=True)

if __name__=='__main__':
    main()
