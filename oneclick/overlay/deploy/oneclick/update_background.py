"""Update installed Windows code, including the actual API/worker runtime packages."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import uuid
import tkinter as tk
from tkinter import messagebox
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'windows-full'))
import launcher as base

SOURCE=Path(__file__).resolve().parents[2]
RUNTIME_PATCHES = (
    ('apps/api/app/services/jobs.py', 'app/services/jobs.py'),
    ('workers/telegram-worker/worker/forwarding.py', 'worker/forwarding.py'),
)


def apply_update(progress=print):
    if not base.python_exe().exists() or not base.CONFIG.exists():
        raise ValueError('Chưa thấy bản DEVYN đã cài cho Windows user này. Chạy CAI_WINDOWS.cmd để cài mới.')
    destination=base.STATE/'application'
    installed_manager=destination/'deploy/oneclick/background.py'
    if installed_manager.exists():
        progress('Đang dừng backend nền để cập nhật…')
        subprocess.run([str(base.python_exe()),'-X','utf8',str(installed_manager),'stop'],check=True)
    with base.runtime_lock():
        config=base.read_config()
        if not config.get('database_ready'):raise ValueError('Backend cũ chưa cài xong database.')
        progress('Đang cập nhật API + worker; giữ nguyên database, tài khoản, khóa và token…')
        purelib=Path(sysconfig.get_path('purelib')).resolve()
        if not purelib.is_relative_to(base.RUNTIME.resolve()):
            raise ValueError('Cần mở CAP_NHAT_WINDOWS.cmd bằng runtime DEVYN đã cài.')
        patches=[]
        for source,relative in RUNTIME_PATCHES:
            target=purelib/relative
            if not target.is_file() or not (SOURCE/source).is_file():
                raise ValueError('Thiếu gói API/worker. Giải nén đầy đủ bản cập nhật rồi thử lại.')
            compile((SOURCE/source).read_text(encoding='utf-8'),source,'exec')
            patches.append((SOURCE/source,target))
        if SOURCE.resolve()!=destination.resolve():
            for source in (SOURCE/'deploy/oneclick').rglob('*.py'):
                if '__pycache__' not in source.parts:
                    patches.append((source,destination/source.relative_to(SOURCE)))
            for relative in ('deploy/windows-full/launcher.py','APP_VERSION',*(p[0] for p in RUNTIME_PATCHES)):
                patches.append((SOURCE/relative,destination/relative))
        backup=base.STATE/'update-backups'/uuid.uuid4().hex
        backup.mkdir(parents=True)
        changed=[]
        try:
            for index,(source,target) in enumerate(patches):
                saved=backup/str(index)
                existed=target.exists()
                if existed:shutil.copy2(target,saved)
                changed.append((target,saved,existed))
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(source,target)
                for cached in (target.parent/'__pycache__').glob(target.stem+'.*.pyc'):
                    cached.unlink(missing_ok=True)
        except Exception:
            for target,saved,existed in reversed(changed):
                if existed:shutil.copy2(saved,target)
                else:target.unlink(missing_ok=True)
            raise
        manager=destination/'deploy/oneclick/background.py'
        subprocess.run([str(base.python_exe()),'-X','utf8',str(manager),'shortcuts'],check=True)
    progress('Đang khởi động API, worker và Tunnel ở chế độ nền…')
    subprocess.run([str(base.python_exe()),'-X','utf8',str(manager),'start','--wait'],check=True)
    return destination


def main():
    try:
        destination=apply_update()
    except Exception as exc:
        root=tk.Tk();root.withdraw()
        messagebox.showerror('Chưa cập nhật được',str(exc)+'\n\nNếu bản CMD cũ đang chạy: nhấn Ctrl+C, chờ dừng xong rồi mở lại file cập nhật. Không xóa thư mục DEVYN-Full.')
        root.destroy();return 1
    subprocess.Popen([str(base.python_exe().with_name('pythonw.exe')),'-X','utf8',str(destination/'deploy/oneclick/control_panel.py')])
    print('Đã cập nhật. Có thể đóng cửa sổ này; backend vẫn chạy nền. Mở DEVYN trên Desktop để điều khiển.')
    return 0


if __name__=='__main__':raise SystemExit(main())
