import importlib.util
import json
import os
from pathlib import Path
import sys
import pytest

ROOT=Path(__file__).resolve().parents[2]/'build/oneclick/app'
sys.path.insert(0,str(ROOT/'deploy/oneclick'))
import engine
import portable_pg


def values():
    return {'dashboard':'https://app.pages.dev','api':'https://api.example.com','username':'owner',
            'password':'Good-Example-Password-987','confirmation':'Good-Example-Password-987','token':'synthetic-token',
            'host':'127.0.0.1','ssh_port':'22','ssh_user':'root','ssh_password':'synthetic-ssh','email':'admin@example.com'}


def test_checks_password_and_addresses_before_install():
    data=values();data['confirmation']='wrong'
    with pytest.raises(ValueError):engine.validate(data,'windows')
    data=values();data['api']='http://public.example.com'
    with pytest.raises(ValueError):engine.validate(data,'windows')
    data=values();data['host']='server; rm -rf /'
    with pytest.raises(ValueError):engine.validate(data,'vps')
    data=values();data['token']='cloudflared --token secret'
    with pytest.raises(ValueError):engine.validate(data,'windows')


def test_vps_inputs_do_not_retain_confirmation():
    data=engine.validate(values(),'vps')
    assert 'confirmation' not in data
    assert data['ssh_port']==22


def test_private_pg_chooses_a_free_port():
    import socket
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=portable_pg.free_port(sock.getsockname()[1])
        assert port!=sock.getsockname()[1]


def test_private_file_replaces_atomically(tmp_path):
    path=tmp_path/'credential.json'
    engine.base.secret_file(path,json.dumps({'credential':'synthetic-one'}))
    engine.base.secret_file(path,json.dumps({'credential':'synthetic-two'}))
    assert json.loads(path.read_text())['credential']=='synthetic-two'
    assert not path.with_suffix('.json.tmp').exists()
    if os.name!='nt':assert path.stat().st_mode&0o777==0o600


def test_stale_background_metadata_cannot_identify_other_process():
    import background
    import psutil
    process=psutil.Process()
    assert not background.same_process({'pid':process.pid,'created':process.create_time()})
    assert not background.same_process({'pid':process.pid,'created':process.create_time()-100})
    assert not background.same_process({})


@pytest.mark.skipif(os.name!='nt',reason='Windows GUI')
def test_vps_gui_keeps_install_button_visible():
    import tkinter as tk
    import wizard
    root=tk.Tk()
    try:
        ui=wizard.Wizard(root,'vps')
        root.update()
        assert ui.install.winfo_rooty()+ui.install.winfo_height() < root.winfo_rooty()+root.winfo_height()
        assert 'ssh_password' in ui.fields
    finally:root.destroy()
