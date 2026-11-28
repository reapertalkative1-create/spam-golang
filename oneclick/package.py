import hashlib
from pathlib import Path
import runpy
import shutil
import zipfile

ROOT=Path(__file__).resolve().parents[1]
VERSION='2026.11.25-restart5'

def prepare(destination=None):
    destination=Path(destination or ROOT/'build/oneclick')
    app=destination/'app'
    runpy.run_path(str(ROOT/'native-full/package.py'))['prepare'](app)
    shutil.copytree(ROOT/'oneclick/overlay',app,dirs_exist_ok=True)
    (app/'APP_VERSION').write_text(VERSION+'\n')
    launcher=app/'deploy/windows-full/launcher.py'
    code=launcher.read_text()
    replacements={
        'def serve():':'def _serve_api_worker_tunnel(stop_requested=None):',
        '        while not ready(config):':'        while not ready(config):\n            if stop_requested and stop_requested(): return',
        '        while True:':'        while not (stop_requested and stop_requested()):',
    }
    for old,new in replacements.items():
        assert code.count(old)==1, f'Launcher template changed: {old}'
        code=code.replace(old,new,1)
    wrapper='''\ndef serve(stop_requested=None):
    config = read_config()
    portable = bool(config.get("portable_postgres"))
    if portable:
        sys.path.insert(0, str(ROOT / "deploy/oneclick"))
        import portable_pg
        portable_pg.start(STATE, config["pg_port"])
    try:
        _serve_api_worker_tunnel(stop_requested)
    finally:
        if portable:
            portable_pg.stop(STATE)

'''
    code=code.replace('\ndef main() -> int:',wrapper+'\ndef main() -> int:')
    launcher.write_text(code)
    shutil.copy2(ROOT/'oneclick/windows/bootstrap.ps1',destination/'bootstrap.ps1')
    for filename,mode in [('CAI_WINDOWS.cmd','windows'),('CAI_VPS.cmd','vps')]:
        (destination/filename).write_bytes(('@echo off\r\npowershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0bootstrap.ps1" -Mode '+mode+'\r\n').encode())
    (destination/'CAP_NHAT_CHAY_NEN.cmd').write_bytes(b'@echo off\r\npowershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0bootstrap.ps1" -UpdateBackground\r\n')
    shutil.copy2(destination/'CAP_NHAT_CHAY_NEN.cmd',destination/'CAP_NHAT_WINDOWS.cmd')
    guide=ROOT/'HUONG_DAN_1_CLICK.md'
    if guide.exists():shutil.copy2(guide,destination/'HUONG_DAN_1_CLICK.md')
    shutil.copy2(ROOT/'HUONG_DAN_CHAY_NEN.md',destination/'HUONG_DAN_CHAY_NEN.md')
    shutil.copy2(ROOT/'HUONG_DAN_CAP_NHAT_V5.md',destination/'HUONG_DAN_CAP_NHAT_V5.md')
    return destination

def build():
    source=prepare();output=ROOT/'release-oneclick';output.mkdir(exist_ok=True)
    for name,omit in [('DEVYN_1CLICK_WINDOWS.zip',{'CAI_VPS.cmd'}),
                      ('DEVYN_1CLICK_VPS.zip',{'CAI_WINDOWS.cmd','CAP_NHAT_CHAY_NEN.cmd','CAP_NHAT_WINDOWS.cmd'}),
                      ('DEVYN_CAP_NHAT_WINDOWS.zip',{'CAI_WINDOWS.cmd','CAI_VPS.cmd'})]:
        with zipfile.ZipFile(output/name,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
            for path in sorted(source.rglob('*')):
                if not path.is_file() or path.is_symlink():continue
                relative=path.relative_to(source)
                if path.name in omit or any(part in {'__pycache__','build','.pytest_cache','tests'} or part.endswith('.egg-info') for part in relative.parts):continue
                if name=='DEVYN_CAP_NHAT_WINDOWS.zip' and relative.parts[0]=='app':
                    if not (relative.as_posix().startswith('app/deploy/oneclick/') or relative.as_posix() in
                            {'app/deploy/windows-full/launcher.py','app/APP_VERSION',
                             'app/apps/api/app/services/jobs.py',
                             'app/workers/telegram-worker/worker/forwarding.py'}):continue
                if path.suffix in {'.pyc','.db','.log'}:continue
                archive.write(path,relative.as_posix())
        with zipfile.ZipFile(output/name) as archive:
            assert archive.testzip() is None
            assert 'app/deploy/oneclick/wizard.py' in archive.namelist()
            assert 'bootstrap.ps1' in archive.namelist()
        digest=hashlib.sha256((output/name).read_bytes()).hexdigest()
        (output/(name+'.sha256')).write_text(digest+'  '+name+'\n')
        print(name,digest)

if __name__=='__main__':
    import sys
    build() if 'build' in sys.argv else prepare()
