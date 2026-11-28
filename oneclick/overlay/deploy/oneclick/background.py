"""Per-user background supervisor. No service account, password or global task required."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'windows-full'))
import launcher as base

META=base.STATE/'background.json'
STOP=base.STATE/'background-stop.json'


def read_json(path):
    try:return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):return {}


def write_json(path,value):
    # Windows readers can briefly hold the old file without FILE_SHARE_DELETE.
    for attempt in range(10):
        try:
            base.secret_file(path,json.dumps(value))
            return
        except PermissionError:
            if attempt==9:raise
            time.sleep(.05)


def same_process(info):
    """A stale PID never identifies a new process after a reboot or PID reuse."""
    try:
        process=psutil.Process(int(info['pid']))
        args=process.cmdline()
        return (process.is_running() and abs(process.create_time()-info['created'])<0.01
                and str(Path(__file__).resolve()) in args and 'supervise' in args)
    except (KeyError,ValueError,TypeError,psutil.Error):return False


def status(check_api=True):
    info=read_json(META)
    running=same_process(info)
    ready=False
    if running and check_api and info.get('phase')=='serving':
        try:ready=base.ready(base.read_config())
        except (OSError,ValueError,KeyError):pass
    return {**info,'running':running,'ready':ready}


@contextmanager
def control_lock():
    base.STATE.mkdir(parents=True,exist_ok=True)
    with (base.STATE/'background-control.lock').open('a+b') as handle:
        if os.fstat(handle.fileno()).st_size==0:handle.write(b'0');handle.flush()
        handle.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            raise ValueError('DEVYN đang xử lý một yêu cầu khác. Chờ vài giây rồi thử lại.') from None
        try:yield
        finally:
            handle.seek(0)
            if os.name=='nt':msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)


def start(wait_ready=False):
    with control_lock():
        current=status(False)
        if current['running']:return current
        if not base.CONFIG.exists() or not base.python_exe().exists():
            raise ValueError('Chưa cài backend. Hãy chạy CAI_WINDOWS.cmd trước.')
        # v3's foreground runner also uses this lock. Never run two workers or replace live files.
        try:
            with base.runtime_lock():pass
        except ValueError:
            raise ValueError('Bản CMD cũ đang chạy. Nhấn Ctrl+C trong cửa sổ đó, chờ dừng xong rồi thử lại.') from None
        logs=base.STATE/'logs';logs.mkdir(exist_ok=True)
        target=logs/'background.log'
        if target.exists() and target.stat().st_size>5*1024*1024:target.replace(target.with_suffix('.log.1'))
        options={}
        if os.name=='nt':
            startup=subprocess.STARTUPINFO()
            startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow=subprocess.SW_HIDE
            options={'creationflags':subprocess.CREATE_NEW_CONSOLE,'startupinfo':startup}
        else:options={'start_new_session':True}
        session=uuid.uuid4().hex
        with target.open('ab',buffering=0) as log:
            child=subprocess.Popen([str(base.python_exe()),'-X','utf8',str(Path(__file__).resolve()),'supervise','--session',session],
                cwd=base.ROOT,env=base.clean_env(),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                close_fds=True,**options)
        deadline=time.monotonic()+(120 if wait_ready else 15)
        while time.monotonic()<deadline:
            current=status(wait_ready)
            # Windows venv/python.exe is a launcher whose interpreter has a different PID.
            if current.get('id')==session and current['running'] and (not wait_ready or current['ready']):
                return current
            if child.poll() is not None:raise ValueError('Không khởi động được backend. Xem logs/background.log.')
            time.sleep(.25)
        raise ValueError('Backend đang khởi động nhưng API chưa sẵn sàng. Xem bảng điều khiển và logs/background.log.')


def stop(timeout=180):
    with control_lock():
        current=status(False)
        if not current['running']:return
        write_json(STOP,{'id':current['id']})
        deadline=time.monotonic()+timeout
        while same_process(current):
            if time.monotonic()>deadline:
                raise ValueError('Backend chưa dừng xong. Giữ máy bật và kiểm tra logs; không xóa dữ liệu.')
            time.sleep(.25)


def supervise(session=None):
    with base.runtime_lock():
        info={'id':uuid.UUID(session).hex if session else uuid.uuid4().hex,'pid':os.getpid(),'created':psutil.Process().create_time(),'phase':'starting'}
        if os.name=='nt':
            import ctypes
            kernel=ctypes.windll.kernel32
            kernel.GetConsoleWindow.restype=ctypes.c_void_p
            window=kernel.GetConsoleWindow()
            ctypes.windll.user32.IsWindowVisible.argtypes=[ctypes.c_void_p]
            info['console_visible']=bool(window and ctypes.windll.user32.IsWindowVisible(window))
        def publish(phase,error=''):
            info.update(phase=phase,error=error)
            write_json(META,info)
        def requested():return read_json(STOP).get('id')==info['id']
        publish('starting')
        try:
            while not requested():
                publish('serving')
                try:
                    base.serve(stop_requested=requested)
                except (ValueError,OSError,KeyError,subprocess.CalledProcessError) as exc:
                    print('Backend restarting:',type(exc).__name__,str(exc),flush=True)
                    publish('retrying','Kết nối bị gián đoạn. DEVYN sẽ tự thử lại; xem logs để biết chi tiết.')
                if not requested():
                    deadline=time.monotonic()+30
                    while not requested() and time.monotonic()<deadline:time.sleep(.5)
        finally:
            publish('stopped')
            if requested():STOP.unlink(missing_ok=True)


def shortcut_script(autostart):
    def quote(value):return "'"+str(value).replace("'","''")+"'"
    pythonw=base.python_exe().with_name('pythonw.exe')
    panel=base.ROOT/'deploy/oneclick/control_panel.py'
    manager=base.ROOT/'deploy/oneclick/background.py'
    return "$ErrorActionPreference='Stop'\n$shell=New-Object -ComObject WScript.Shell\n"+f"""
$pythonw={quote(pythonw)}
$panelArgs={quote('-X utf8 "'+str(panel)+'"')}
$stopArgs={quote('-X utf8 "'+str(panel)+'" --stop')}
$startArgs={quote('-X utf8 "'+str(manager)+'" start --quiet')}
$desktop=[Environment]::GetFolderPath('Desktop')
$startup=[Environment]::GetFolderPath('Startup')
if (-not $desktop -or -not $startup) {{ throw 'Windows profile folders are unavailable' }}
New-Item -ItemType Directory -Force -Path $desktop,$startup | Out-Null
function Save-Link($path,$arguments) {{
  $link=$shell.CreateShortcut($path)
  $link.TargetPath=$pythonw
  $link.Arguments=$arguments
  $link.WorkingDirectory={quote(base.ROOT)}
  $link.WindowStyle=7
  $link.Save()
}}
Save-Link (Join-Path $desktop 'DEVYN.lnk') $panelArgs
Save-Link (Join-Path $desktop 'Dung DEVYN.lnk') $stopArgs
$auto=Join-Path $startup 'DEVYN.lnk'
"""+("Save-Link $auto $startArgs\n" if autostart else "if (Test-Path $auto) { Remove-Item -LiteralPath $auto }\n")


def install_shortcuts(autostart=True):
    if os.name!='nt':return
    script=base.STATE/'background-shortcuts.ps1'
    script.write_text(shortcut_script(autostart),encoding='utf-8-sig')
    subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(script)],
                   check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    write_json(base.STATE/'background-settings.json',{'autostart':bool(autostart)})
    # Keep the old entry point useful; it now opens the control panel and immediately exits.
    command='@echo off\r\nchcp 65001 >nul\r\nstart "" "'+str(base.python_exe().with_name('pythonw.exe'))+'" -X utf8 "'+str(base.ROOT/'deploy/oneclick/control_panel.py')+'"\r\n'
    (base.STATE/'MO_DEVYN.cmd').write_bytes(command.encode('utf-8'))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['start','stop','status','supervise','shortcuts'])
    parser.add_argument('--quiet',action='store_true')
    parser.add_argument('--wait',action='store_true')
    parser.add_argument('--no-autostart',action='store_true')
    parser.add_argument('--session')
    args=parser.parse_args()
    try:
        if args.command=='supervise':supervise(args.session)
        elif args.command=='start':
            result=start(args.wait)
            if not args.quiet:print('DEVYN đang chạy nền. Đóng cửa sổ này vẫn tiếp tục chạy.')
        elif args.command=='stop':stop()
        elif args.command=='status':print(json.dumps(status()))
        else:install_shortcuts(not args.no_autostart)
        return 0
    except Exception as exc:
        if not args.quiet:print(str(exc),file=sys.stderr)
        else:
            logs=base.STATE/'logs';logs.mkdir(parents=True,exist_ok=True)
            with (logs/'startup.log').open('a',encoding='utf-8') as log:log.write(str(exc)+'\n')
        return 1


if __name__=='__main__':raise SystemExit(main())
