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

async def reviewed_fixture(url, route_id, message_id):
    """Simulate a verification receipt for two private fixture groups. No Telegram connection."""
    from app.db import make_engine, make_sessionmaker
    from app.models import ForwardRoute
    engine = make_engine(url.replace('postgresql:', 'postgresql+asyncpg:'))
    try:
        async with make_sessionmaker(engine)() as db:
            route = await db.get(ForwardRoute, uuid.UUID(route_id))
            source = -100200000
            targets = [int(ref) for ref in route.link_config['targets']]
            route.source_chat_ids, route.destination_chat_ids = [source], targets
            route.verified_at = datetime.now(timezone.utc)
            route.verification = {str(peer): {'ok': True, 'can_send': True} for peer in [source, *targets]}
            route.link_config = {**route.link_config, 'message_id': message_id,
                'checks': [{'index': i, 'id': peer, 'ok': True, 'can_send': True} for i, peer in enumerate(targets)]}
            await db.commit()
    finally:
        await engine.dispose()


async def retire_fixture(url, cluster_id, batch):
    from app.db import make_engine, make_sessionmaker
    from app.models import ForwardJob, ForwardRoute, WorkCluster
    from app.services.cluster_drafts import retire_forward_loops
    from app.routers.work_clusters import live_states
    from sqlalchemy import select

    engine = make_engine(url.replace("postgresql:", "postgresql+asyncpg:"))
    try:
        async with make_sessionmaker(engine)() as db:
            cluster = await db.get(WorkCluster, uuid.UUID(cluster_id))
            route = (await db.scalars(select(ForwardRoute).where(
                ForwardRoute.link_config["batch_id"].as_string() == batch))).one()
            jobs = (await db.scalars(select(ForwardJob).where(ForwardJob.route_id == route.id))).all()
            failed, pending = jobs
            cluster.loop_active = True
            route.status = "active"
            route.link_config = {**route.link_config, "forward_loop": True, "loop_enabled": True}
            failed.status, failed.last_error_code = "failed", "delivery_uncertain"
            pending.status = "pending"
            await db.commit()
            now = datetime.now(timezone.utc)
            for _ in range(2):
                await retire_forward_loops(db, now)
                await db.commit()
            await db.refresh(failed)
            await db.refresh(pending)
            assert failed.status == "failed" and failed.last_error_code == "delivery_uncertain"
            assert pending.status == "cancelled"
            assert not cluster.loop_active and not route.link_config["loop_enabled"]
            # The newer batch is shown on the card. Inspect the archived batch through Go below.
            live = await live_states(db, [cluster])
            assert live[cluster.id]["batch_id"] != batch
    finally:
        await engine.dispose()


def check(client,base,auth,url):
    account,credential=asyncio.run(fixture(url))
    headers={'X-CSRF-Token':auth['csrf_token']}
    from concurrent.futures import ThreadPoolExecutor
    draft = {'request_id': str(uuid.uuid4()), 'name': 'Review and restart', 'account_ids': [account],
             'targets_text': '-100100001\n-100100002', 'post_link': 'https://t.me/example_fixture/1', 'delay_seconds': 5}
    def create():
        return client.post(base+'/api/work-clusters',headers=headers,json=draft)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = [future.result() for future in [pool.submit(create), pool.submit(create)]]
    assert [reply.status_code for reply in replies] == [201, 201]
    assert all(reply.json()['id'] == draft['request_id'] for reply in replies)
    conflict = client.post(base+'/api/work-clusters', headers=headers, json={**draft, 'name': 'Different'})
    assert conflict.status_code == 409 and conflict.json()['error']['code'] == 'request_conflict'
    path=base+'/api/work-clusters/'+draft['request_id']
    snapshot=client.get(path+'/target-review').json()
    client.put(path+'/target-review',headers=headers,json={'approved':True,'review_token':snapshot['review_token']}).raise_for_status()
    def start(message_id):
        key = str(uuid.uuid4())
        if message_id == 1:
            endpoint, body = path+'/start', {}
        else:
            endpoint, body = path+'/runs', {'post_link':f'https://t.me/example_fixture/{message_id}'}
        body.update(request_id=key, revision=snapshot['revision'])
        draft = client.post(endpoint, headers=headers, json=body)
        assert draft.status_code == 201, draft.text
        saved = draft.json()
        assert saved['items'][0]['status'] == 'stopped'
        replay = client.post(endpoint, headers=headers, json=body)
        assert replay.json()['items'][0]['id'] == saved['items'][0]['id']
        route_id = saved['items'][0]['id']
        report = client.get(path+'/batches/'+key+'/errors')
        assert report.status_code == 200 and report.json() == {'issues': []}, report.text
        assert client.get(path+'/batches/'+str(uuid.uuid4())+'/errors').status_code == 404
        asyncio.run(reviewed_fixture(url, route_id, message_id))
        client.post(base+'/api/routes/'+route_id+'/start', headers=headers).raise_for_status()
        return saved['batch_id']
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
        first=start(1)
        old=claim()  # stop after claim, before external delivery
        client.post(path+'/stop',headers=headers).raise_for_status()
        again=start(2)
        assert first!=again
        fresh=claim()
        assert fresh['id']!=old['id']
        for job,expected in ((old,'lost'),(fresh,'started')):
            r=worker.post('jobs/start',json={'jobs':[{'id':job['id'],'epoch':job['epoch']}]})
            assert r.status_code==200,r.text
            assert job['id'] in r.json()[expected],r.json()
        client.post(path+'/stop',headers=headers).raise_for_status()
    asyncio.run(retire_fixture(url, draft['request_id'], first))
    report = client.get(path+'/batches/'+first+'/errors')
    assert report.json() == {'issues':[{'code':'delivery_uncertain','scope':'delivery','count':1}]}, report.text
    blocked = client.post(path+'/runs', headers=headers, json={'request_id':str(uuid.uuid4()),'revision':snapshot['revision']})
    assert blocked.status_code == 409 and blocked.json()['error']['code'] == 'delivery_uncertain', blocked.text
