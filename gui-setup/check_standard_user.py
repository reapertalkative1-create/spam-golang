"""Windows CI regression for a failed previous pip install under ordinary user rights."""
import ctypes
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile
import traceback

ROOT = Path(__file__).resolve().parent
REPORT = ROOT/'report'


def check():
    assert not ctypes.windll.shell32.IsUserAnAdmin()
    with tempfile.TemporaryDirectory(dir=REPORT, prefix='Hồ sơ thử ') as profile:
        os.environ.update(LOCALAPPDATA=profile, PIP_NO_INDEX='1')
        sys.path.insert(0, str(ROOT/'app/deploy/oneclick'))
        from windows_install import base, install_libraries
        old = base.STATE/'runtime/Lib/site-packages'
        old.mkdir(parents=True)
        locked = old/'fixture.pyd'
        locked.write_bytes(b'previous runtime')
        locked.chmod(stat.S_IREAD)
        try:
            locked.write_bytes(b'unexpected access')
        except PermissionError:
            pass
        else:
            raise AssertionError('The fixture should deny access to the old library')
        install_libraries(lambda _: None)
        assert locked.read_bytes() == b'previous runtime'
        subprocess.run([str(base.python_exe()), '-I', '-c',
                        'import app, worker, sys, importlib.util; from pathlib import Path; '
                        'assert Path(app.__file__).is_relative_to(sys.prefix); '
                        'assert Path(worker.__file__).is_relative_to(sys.prefix); '
                        'assert importlib.util.find_spec("pip") is None'], check=True)
        marker = base.STATE/'installed'
        for value, runtime in [('1', 'runtime'), (base.RUNTIME.name, base.RUNTIME.name)]:
            marker.write_text(value)
            assert runpy.run_path(base.__file__)['RUNTIME'] == base.STATE/runtime


if __name__ == '__main__':
    try:
        check()
    except Exception:
        (REPORT/'result.txt').write_text(traceback.format_exc(), encoding='utf-8')
        raise
    (REPORT/'passed').touch()
