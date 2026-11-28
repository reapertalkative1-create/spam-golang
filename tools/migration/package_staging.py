"""Assemble per-OS test packages. Keep production one-click installers unchanged."""
import hashlib
from pathlib import Path
import zipfile

root=Path(__file__).resolve().parents[2]
out=root/'build/go-staging'
out.mkdir(parents=True,exist_ok=True)
runtime=root/'build/go-compat/app'

def add_tree(bundle, folder, prefix, extensions=None):
    files=sorted(p for p in folder.rglob('*') if p.is_file())
    if not files:raise ValueError('missing build input: '+str(folder))
    for p in files:
        relative=p.relative_to(folder)
        if p.is_symlink() or any(part.startswith('.') or part in {'__pycache__','node_modules'} or
                                 part.endswith('.egg-info') for part in relative.parts): continue
        if extensions is None or p.suffix in extensions:
            bundle.write(p,(Path(prefix)/relative).as_posix())

checks=[]
for os_name,binary in [('WINDOWS','DEVYN-GO-WINDOWS.exe'),('UBUNTU','DEVYN-GO-LINUX-amd64')]:
    dst=out/f'DEVYN-GO-STAGING-{os_name}-amd64.zip'
    with zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        exe=root/'build/go'/binary
        z.write(exe,binary)
        z.writestr('SHA256SUMS',hashlib.sha256(exe.read_bytes()).hexdigest()+'  '+binary+'\n')
        guide = (root/'docs/GO_DEPLOYMENT.md').read_text(encoding='utf-8')
        z.writestr('HUONG_DAN_THU_NGHIEM.md', guide.replace('](GO_ROLLBACK.md)', '](docs/GO_ROLLBACK.md)')
                   .replace('](../backend-go/', '](backend-go/'))
        for doc in sorted((root/'docs').glob('GO_*.md')):z.write(doc,'docs/'+doc.name)
        z.write(root/'docs/CODE_CLEANUP_REPORT.md','docs/CODE_CLEANUP_REPORT.md')
        z.write(root/'docs/PERFORMANCE_OPTIMIZATION.md','docs/PERFORMANCE_OPTIMIZATION.md')
        z.write(root/'docs/DUPLICATE_FEATURES_AUDIT.md','docs/DUPLICATE_FEATURES_AUDIT.md')
        for p in sorted((root/'docs/migration').glob('*')):
            if p.suffix in {'.json','.tsv'}:z.write(p,'docs/migration/'+p.name)
        add_tree(z,root/'backend-go/migrations','backend-go/migrations',{'.sql'})
        z.write(root/'backend-go/deploy/devyn-go.service','backend-go/deploy/devyn-go.service')
        add_tree(z,root/'dashboard/dist','dashboard/dist')
        for folder in ('apps/api','workers/telegram-worker','migrations','packages'):
            add_tree(z,runtime/folder,'build/go-compat/app/'+folder,{'.py','.toml','.md','.ini','.mako','.json'})
        z.write(runtime/'alembic.ini','build/go-compat/app/alembic.ini')
    with zipfile.ZipFile(dst) as z:
        assert z.testzip() is None
        for required in (binary,'dashboard/dist/_worker.js','build/go-compat/app/apps/api/app/services/target_review.py',
                         'build/go-compat/app/workers/telegram-worker/worker/telegram_backend.py',
                         'backend-go/migrations/001_target_review.sql'):assert required in z.namelist(),required
        assert not any(n.endswith(('.log','.key','.session','.env','.dump','.pprof','.pyc')) for n in z.namelist())
    checks.append(hashlib.sha256(dst.read_bytes()).hexdigest()+'  '+dst.name)
(out/'SHA256SUMS').write_text('\n'.join(checks)+'\n')
