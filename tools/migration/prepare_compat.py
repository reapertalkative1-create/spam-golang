"""Build an isolated reviewed staging backend from the verified v5 sources."""
from pathlib import Path
import runpy
import shutil
import subprocess

root = Path(__file__).resolve().parents[2]
staging = root / 'build/go-compat'
runpy.run_path(str(root / 'oneclick/package.py'))['prepare'](staging)
app = staging / 'app'
patch = root / 'backend-go/compat/review.patch'
# Apply only to this generated tree, including on Windows checkouts.
for line in patch.read_text().splitlines():
    if line.startswith('--- a/'):
        path = app / line[6:]
        path.write_bytes(path.read_text(encoding='utf-8').encode())
# git apply from a subdirectory of the repository skips paths outside that
# prefix. Point it at a non-repository root so all paths are relative to app.
subprocess.run(['git', '--git-dir='+str(staging/'unused.git'), 'apply', '--whitespace=nowarn', str(patch)], cwd=app, check=True)
shutil.copy2(root/'backend-go/compat/target_review.py', app/'apps/api/app/services')
