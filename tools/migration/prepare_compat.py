"""Build an isolated reviewed staging backend from the verified v5 sources."""
from pathlib import Path
import runpy
import shutil
import subprocess

root = Path(__file__).resolve().parents[2]
staging = root / 'build/go-compat'
runpy.run_path(str(root / 'oneclick/package.py'))['prepare'](staging)
app = staging / 'app'
compat = root / 'backend-go/compat'
for patch in (compat / 'review.patch', compat / 'cluster-drafts.patch'):
    # The archive contains CRLF sources. Normalize the files touched by each patch.
    for line in patch.read_text().splitlines():
        if line.startswith('--- a/'):
            path = app / line[6:]
            path.write_bytes(path.read_text(encoding='utf-8').encode())
    subprocess.run(['git', '--git-dir='+str(staging/'unused.git'), 'apply', '--whitespace=nowarn', str(patch)], cwd=app, check=True)
for name in ('target_review.py', 'cluster_drafts.py'):
    shutil.copy2(compat / name, app / 'apps/api/app/services')
