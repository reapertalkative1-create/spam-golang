"""Test the contents of the Linux download in an isolated extraction directory."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

artifact=Path(sys.argv[1]).resolve()
tests=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory(prefix='devyn-go-bundle-') as folder:
    root=Path(folder)
    with zipfile.ZipFile(artifact) as z:
        if z.testzip() is not None:raise ValueError('bad ZIP CRC')
        for member in z.infolist():
            if not (root/member.filename).resolve().is_relative_to(root):
                raise ValueError('invalid member path')
        z.extractall(root)
    expected,filename=(root/'SHA256SUMS').read_text().split()
    exe=root/'DEVYN-GO-LINUX-amd64'
    if filename!=exe.name or hashlib.sha256(exe.read_bytes()).hexdigest()!=expected:
        raise ValueError('binary checksum mismatch')
    exe.chmod(0o700)
    for suite in ('compat.py', 'restore_check.py'):
        subprocess.run([sys.executable,str(tests/suite),str(exe)],cwd=root,
                       env={**os.environ,'DEVYN_TEST_BUNDLE':str(root)},check=True)
