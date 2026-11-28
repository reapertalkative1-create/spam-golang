"""Assemble preview installers from the same reviewed inputs used by the API tests."""
from pathlib import Path
import shutil
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT/'build/gui-setup'
BASE = ROOT/'build/go-compat/app'


def edit(path, old, new, count=1):
    source = path.read_text(encoding='utf-8')
    if source.count(old) != count:
        raise ValueError(f'{path.name}: unexpected installer template')
    path.write_text(source.replace(old,new),encoding='utf-8')


def prepare(mode):
    work = OUT/mode
    if work.exists():
        shutil.rmtree(work)
    app = work/'app'
    ignore = shutil.ignore_patterns('__pycache__','*.pyc','*.egg-info','build','.pytest_cache')
    for directory in ('apps/api','workers/telegram-worker','migrations','deploy/windows-full','deploy/oneclick'):
        shutil.copytree(BASE/directory,app/directory,ignore=ignore)
    scripts = app/'deploy/oneclick'
    for name in ('access','diagnostics','go_runtime','initialize','windows_install','ubuntu','wizard'):
        shutil.copy2(HERE/(name+'.py'),scripts/(name+'.py'))
    for path in (app/'deploy/windows-full').glob('*.cmd'):
        path.unlink()
    # The embedded v5 libraries still address their state in child processes.
    # Isolate the preview at assembly time so even a fresh interpreter uses it.
    launcher = app/'deploy/windows-full/launcher.py'
    edit(launcher,'"DEVYN-Full"','"DEVYN-GO-ThuNghiem"')
    background=scripts/'background.py'
    edit(background,'base.serve(stop_requested=requested)','from go_runtime import serve\n                    serve(stop_requested=requested)')
    edit(background,"'DEVYN.lnk'","'DEVYN GO.lnk'",2)
    edit(background,"'Dung DEVYN.lnk'","'Dung DEVYN GO.lnk'")
    panel=scripts/'control_panel.py'
    edit(panel,"bg.base.read_config()['dashboard_url']","bg.base.read_config()['display_url']")
    edit(panel,'root.title(\'DEVYN —','root.title(\'DEVYN GO —')
    engine=scripts/'engine.py'
    edit(engine, "raise RuntimeError('Buoc cai dat that bai. Xem dong loi phia tren; co the chay lai de tiep tuc.')",
         "raise subprocess.CalledProcessError(process.returncode, Path(arguments[0]).name)")
    edit(engine,'def install_vps(values, progress, confirm_host):','def install_vps(values, progress, confirm_host, *, request_keys):')
    edit(engine,"for key in ('dashboard','api','email','username','password')","for key in request_keys")
    edit(engine,"        check_web(values,progress)", "        # The wizard checks the instance ID and offers a retry if DNS is still updating.")
    edit(engine, "progress(text)\n        if stdout.channel", """if re.fullmatch(r'DEVYN_SETUP_ID=[a-f0-9]{32}',text):
                values['install_id']=text.split('=',1)[1]
            else:
                progress(text)
        if stdout.channel""")
    edit(engine, 'Cai VPS chua hoan tat. Kiem tra DNS ten mien, cong 80/443 va thong bao tren; co the chay lai.',
         'Cài VPS chưa hoàn tất. Kiểm tra quyền sudo, kết nối Internet và địa chỉ VPS rồi thử lại.')
    edit(engine,"progress('3/4 - Tu cai API, PostgreSQL, HTTPS, admin va worker (co the mat vai phut)...')",
         "progress('3/4 · Đang cài DEVYN GO trên VPS…')")
    # Keep only entry points used by this installer in the private application tree.
    for unused in ('vps_install.py','update_background.py','worker_service.py'):
        (scripts/unused).unlink(missing_ok=True)
    (scripts/'vps_entry.sh').write_text("""#!/bin/bash
set -eu
. /etc/os-release
if [[ $ID != ubuntu || $VERSION_ID != 24.04 ]]; then echo 'Cần Ubuntu 24.04.' >&2; exit 1; fi
export DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1
if [[ ! -x /usr/bin/python3 ]]; then
  apt-get update
  apt-get install -y python3
fi
exec /usr/bin/python3 "$(dirname "$0")/ubuntu.py" "$1"
""", encoding='utf-8')
    shutil.copy2(BASE/'alembic.ini',app/'alembic.ini')
    shutil.copy2(ROOT/'backend-go/migrations/001_target_review.sql',app/'target-review.sql')
    dist=ROOT/'dashboard/dist'
    shutil.copytree(dist/'assets',app/'dashboard/assets')
    for name in ('index.html','version.json','devyn.svg'):
        shutil.copy2(dist/name, app/'dashboard'/name)
    binary='DEVYN-GO-WINDOWS.exe' if mode=='windows' else 'DEVYN-GO-LINUX-amd64'
    shutil.copy2(ROOT/'build/go'/binary,app/('devyngo.exe' if mode=='windows' else 'devyngo'))
    shutil.copy2(ROOT/'oneclick/windows/bootstrap.ps1',work/'bootstrap.ps1')
    script=work/'bootstrap.ps1'
    edit(script, "'DEVYN-Installer'", "'DEVYN-GO-Installer'")
    # The wrapper owns GUI errors. An invisible bootstrap must never stop on Read-Host.
    edit(script, "if (-not $TestBootstrap) { Read-Host 'Nhan Enter de dong' }","[Console]::Error.WriteLine($_.Exception.Message)")
    # Private console allows PostgreSQL's restricted child process to initialize correctly.
    with zipfile.ZipFile(OUT/(mode+'.zip'),'w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(work.rglob('*')):
            if path.is_file():
                archive.write(path,path.relative_to(work).as_posix())


if __name__=='__main__':
    for mode in ('windows','vps'):
        prepare(mode)
