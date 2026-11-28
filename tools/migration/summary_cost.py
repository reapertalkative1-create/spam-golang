"""Compare the account summary in v5 against an aggregate. All fixtures roll back."""
import asyncio
import json
import os
import statistics
import time
import tracemalloc
from sqlalchemy import insert, select, text
from app.db import make_engine,make_sessionmaker
from app.models import TelegramAccount
from app.services.accounts import effective_connection_state
from app.types import utcnow

async def main():
    engine=make_engine(os.environ['TFCC_TEST_DATABASE_URL'].replace('postgresql://','postgresql+asyncpg://'))
    async with make_sessionmaker(engine)() as db:
        assert (await db.scalar(text("select count(*) from telegram_accounts")))==0, 'Use empty fixture DB'
        for offset in range(0,10000,500):
            await db.execute(insert(TelegramAccount),[{'name':f'bench{i}', 'name_key':f'bench{i}',
                'auth_state':'authorized','session_ciphertext':'x'*1024} for i in range(offset,offset+500)])
        # Exactly the production SQL used by the Go dashboard.
        from pathlib import Path
        import re
        src=(Path(__file__).resolve().parents[2]/'backend-go/internal/control/dashboard.go').read_text()
        sql=re.search(r'const accountCountsSQL = `([^`]+)`',src)[1]
        async def old():
            rows=(await db.execute(select(TelegramAccount))).scalars().all()
            now=utcnow()
            return dict(total=len(rows),authorized=sum(a.auth_state=='authorized' for a in rows),
                invalid=sum(a.auth_state=='invalid' for a in rows),running=sum(a.desired_state=='running' for a in rows),
                connected=sum(effective_connection_state(a,now)=='connected' for a in rows))
        async def new():
            return await db.scalar(text(sql))
        assert await old()==await new()
        report={}
        for name,fn in [('v5_full_rows',old),('aggregate',new)]:
            durations=[]
            for _ in range(6):
                start=time.perf_counter();await fn();durations.append((time.perf_counter()-start)*1000)
            tracemalloc.start();await fn();peak=tracemalloc.get_traced_memory()[1];tracemalloc.stop()
            report[name]={'median_ms':round(statistics.median(durations),3),'client_peak_traced_bytes':peak}
        report['explain_analyze']=(await db.execute(text('explain (analyze,buffers) '+sql))).scalars().all()
        print(json.dumps(report,indent=2))
        await db.rollback()
    await engine.dispose()
asyncio.run(main())
