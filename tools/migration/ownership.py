"""Write route ownership for the effective v5 inventory and the staging mux."""
from pathlib import Path
import csv
import re

root=Path(__file__).resolve().parents[2]
out=root/'docs/migration'
source=(root/'backend-go/internal/control/api.go').read_text()
conditional=re.search(r'if a.MediaDir != "" \{(.*?)\n\t\}',source,re.S)
media_patterns=set(re.findall(r'm.HandleFunc\("([A-Z]+) ([^"]+)"',conditional.group(1))) if conditional else set()
registered={(method,re.sub(r'\{[^}]+\}','{}',path)):(method,path)
    for method,path in re.findall(r'm.HandleFunc\("([A-Z]+) ([^"]+)"',
    source)}
with (out/'contract.tsv').open() as src, (out/'ownership.tsv').open('w') as dest:
    w=csv.writer(dest,delimiter='\t',lineterminator='\n')
    w.writerow(['method','path','staging_owner'])
    for row in csv.DictReader(src,delimiter='\t'):
        method,path=row['method'],row['path']
        key=('GET' if method in ('WS','WEBSOCKET') else method,re.sub(r'\{[^}]+\}','{}',path))
        handler=registered.pop(key,None)
        owner='Go (TFCC_MEDIA_DIR)' if handler in media_patterns else 'Go' if handler else 'Python'
        w.writerow([method,path,owner])
    for method,path in registered.values():
        w.writerow([method,path,'Go (new)'])
