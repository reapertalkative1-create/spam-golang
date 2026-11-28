"""Build the Python 3.13 x64 site-packages once, on the Windows build machine."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile


def build(payload):
    if sys.platform != 'win32' or sys.version_info[:2] != (3, 13) or struct.calcsize('P') != 8:
        raise SystemExit('Build the Windows bundle using 64-bit CPython 3.13 on Windows.')
    with tempfile.TemporaryDirectory(dir=payload.parent) as work:
        work = Path(work)
        site = work/'packages'
        with zipfile.ZipFile(payload) as archive:
            archive.extractall(work/'source')
        app = work/'source/app'
        subprocess.run([sys.executable, '-m', 'pip', '--isolated', 'install', '--no-compile',
                        '--disable-pip-version-check', '--target', str(site),
                        str(app/'apps/api'), str(app/'workers/telegram-worker')], check=True)
        libraries = work/'source/python-libs.zip'
        with zipfile.ZipFile(libraries, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for file in sorted(site.rglob('*')):
                relative = file.relative_to(site)
                # Entry-point wrappers contain build-machine paths. DEVYN calls python -m.
                if file.is_file() and relative.parts[0].lower() not in ('bin', 'scripts') and '__pycache__' not in relative.parts:
                    bundle.write(file, relative.as_posix())
        with libraries.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        launcher = app/'deploy/windows-full/launcher.py'
        original = 'RUNTIME = STATE / "runtime"'
        source = launcher.read_text(encoding='utf-8')
        if source.count(original) != 1:
            raise ValueError('Unexpected Windows runtime template.')
        # Previous previews store "1" in installed and use the original runtime.
        # Keep using the runtime that an existing installation was verified with.
        selection = f'''BUNDLE_SHA256 = "{digest}"
_marker = STATE / "installed"
_runtime = _marker.read_text(encoding="utf-8").strip() if _marker.is_file() else "py-" + BUNDLE_SHA256[:16]
RUNTIME = STATE / (_runtime if re.fullmatch(r"py-[0-9a-f]{{16}}", _runtime) else "runtime")'''
        launcher.write_text(source.replace(original, selection), encoding='utf-8')
        # Source builds may have created metadata and build trees. Copy entries only
        # from the input manifest, replacing the launcher and adding the nested ZIP.
        with zipfile.ZipFile(payload) as previous, zipfile.ZipFile(work/'windows.zip', 'w', zipfile.ZIP_DEFLATED) as output:
            for entry in previous.infolist():
                if entry.filename == 'app/deploy/windows-full/launcher.py':
                    output.write(launcher, entry.filename)
                else:
                    output.writestr(entry, previous.read(entry))
            output.write(libraries, 'python-libs.zip', compress_type=zipfile.ZIP_STORED)
        (work/'windows.zip').replace(payload)


if __name__ == '__main__':
    build(Path(sys.argv[1]).resolve())
