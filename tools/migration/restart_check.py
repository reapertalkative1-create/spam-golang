"""Dashboard Stop/Start with a synthetic worker holding a real PostgreSQL lease."""
import asyncio
from datetime import datetime, timedelta, timezone
import uuid
import httpx


async def fixture(url):
    from app.db import make_engine, make_sessionmaker
    from app.models import TelegramAccount
    from app.services.workers import create_worker
    engine=make_engine(url.replace('postgresql:','postgresql+asyncpg:'))
    try:
        async with make_sessionmaker(engine)() as db:
            now=datetime.now(timezone.utc)
            worker,credential=create_worker(db,'restart worker','linux',None)
            worker.status='online'
            worker.last_heartbeat_at=now
            await db.flush()
            account=TelegramAccount(name='Synthetic sender',name_key='synthetic sender',
                auth_state='authorized',desired_state='running',assigned_worker_id=worker.id,
                lease_worker_id=worker.id,lease_epoch=1,lease_expires_at=now+timedelta(minutes=10))
            db.add(account)
            await db.commit()
            return str(account.id),credential
    finally:
        await engine.dispose()

def check(client,base,auth,url):
    account,credential=asyncio.run(fixture(url))
    headers={'X-CSRF-Token':auth['csrf_token']}
    cluster=client.post(base+'/api/work-clusters',headers=headers,json={
        'request_id':str(uuid.uuid4()),'name':'Review and restart','account_ids':[account],
        'targets_text':'-100100001\n-100100002','post_link':'https://t.me/example_fixture/1','delay_seconds':5})
    assert cluster.status_code==201,cluster.text
    path=base+'/api/work-clusters/'+cluster.json()['id']
    snapshot=client.get(path+'/target-review').json()
    client.put(path+'/target-review',headers=headers,json={'approved':True,'review_token':snapshot['review_token']}).raise_for_status()
    def start():
        result=client.post(path+'/start',headers=headers,json={'request_id':str(uuid.uuid4()),'revision':snapshot['revision']})
        assert result.status_code==201,result.text
        assert result.json()['started'],result.json()['failures']
        return result.json()['batch_id']
    with httpx.Client(base_url=base+'/api/worker/v1',headers={'Authorization':'Bearer '+credential},trust_env=False) as worker:
        def claim():
            r=worker.post('jobs/claim',json={'wait_seconds':0,'max_jobs':1})
            assert r.status_code==200,r.text
            jobs=r.json()['jobs']
            assert len(jobs)==1,'new run queued but worker cannot claim'
            return jobs[0]
        lease=f'accounts/{account}/lease'
        assert worker.post(lease+'/renew',json={'epoch':99}).status_code==409
        acquired=worker.post(lease)
        assert acquired.status_code==200,acquired.text
        epoch=acquired.json()['epoch']
        assert epoch==2
        assert worker.post(lease+'/renew',json={'epoch':epoch}).json()['epoch']==epoch
        assert worker.post(lease+'/release',json={'epoch':epoch-1}).status_code==204
        assert worker.post(lease,headers={'Authorization':'Bearer bogus'}).status_code==401
        assert worker.post(f'accounts/{uuid.uuid4()}/lease').status_code==404
        first=start()
        old=claim()  # stop after claim, before external delivery
        client.post(path+'/stop',headers=headers).raise_for_status()
        again=start()
        assert first!=again
        fresh=claim()
        assert fresh['id']!=old['id']
        for job,expected in ((old,'lost'),(fresh,'started')):
            r=worker.post('jobs/start',json={'jobs':[{'id':job['id'],'epoch':job['epoch']}]})
            assert r.status_code==200,r.text
            assert job['id'] in r.json()[expected],r.json()
        client.post(path+'/stop',headers=headers).raise_for_status()
