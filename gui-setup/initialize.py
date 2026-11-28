"""Initialize only the isolated database selected by the desktop installer."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys

import asyncpg
from accounts import provision, wait_online

ROOT = Path(__file__).resolve().parents[2]


async def initialize(request):
    url = os.environ['TFCC_DATABASE_URL'].replace('postgresql+asyncpg:', 'postgresql:')
    db = await asyncpg.connect(url)
    try:
        await db.execute((ROOT / 'target-review.sql').read_text(encoding='utf-8'))
    finally:
        await db.close()
    await provision(request)


if __name__ == '__main__':
    request = json.load(sys.stdin)
    if '--wait-online' in sys.argv:
        asyncio.run(wait_online(request))
    else:
        subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], cwd=ROOT, check=True)
        asyncio.run(initialize(request))
