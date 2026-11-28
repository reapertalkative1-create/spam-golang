"""Run after oneclick/package.py prepare using the API development dependencies."""
import json
from pathlib import Path
from app.main import app
from app.db import Base
from app import models

out = Path('docs/migration')
schema = app.openapi()
operations = sorted((method.upper(), path, op['operationId']) for path, verbs in schema['paths'].items()
                    for method, op in verbs.items() if 'operationId' in op)
out.joinpath('contract.tsv').write_text('method\tpath\toperation\n'+''.join(
    '\t'.join(row)+'\n' for row in operations)+'WS\t/api/ws/events\tevents_ws\n')
out.joinpath('schema.tsv').write_text('table\tcolumns\n'+''.join(
    t.name+'\t'+','.join(c.name for c in t.columns)+'\n' for t in Base.metadata.sorted_tables))
out.joinpath('openapi.json').write_text(json.dumps(schema,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
print(len(operations),'HTTP operations;',len(Base.metadata.tables),'tables')
