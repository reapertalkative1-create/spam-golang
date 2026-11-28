"""Integration checks with randomly named staging fixtures, no Telegram connections."""
import asyncio
import uuid
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import asyncpg

async def seed(url):
    db = await asyncpg.connect(url)
    try:
        cid = uuid.uuid4()
        await db.execute("""INSERT INTO work_clusters
            (id,name,name_key,account_ids,targets,mode,delay_seconds,delay_max_seconds,revision,created_at,updated_at)
            VALUES ($1,$2,$2,'[]','["-100123"]','forward',150,180,1,now(),now())""", cid, str(cid))
        return str(cid)
    finally:
        await db.close()

async def edit(url, cid):
    db = await asyncpg.connect(url)
    try:
        await db.execute("""UPDATE work_clusters SET targets='["-100456"]',revision=revision+1 WHERE id=$1""", cid)
    finally:
        await db.close()

async def check_dispatch(url, cid, approved):
    # Call the same functions used immediately before a command is handed to a
    # worker. Use a transaction so the generated message run leaves no rows.
    from app.db import make_engine, make_sessionmaker
    from app.services.target_review import permits_job, permits_message
    from sqlalchemy import text
    engine = make_engine(url.replace('postgresql://','postgresql+asyncpg://'))
    try:
        async with make_sessionmaker(engine)() as db:
            run = uuid.uuid4()
            await db.execute(text("""INSERT INTO cluster_message_runs
                (id,cluster_id,slot_key,scheduled_for,status,total_commands,completed_commands,
                current_cycle,current_pass,loop_pass,created_at) VALUES(:rid,:cid,:slot,
                now(),'queued',1,0,1,0,1,now())"""), {'rid':run,'cid':cid,'slot':str(run)})
            route = SimpleNamespace(link_config={'work_cluster_id':cid},
                                    created_at=datetime.now(timezone.utc))
            assert await permits_job(db,route,SimpleNamespace(dest_chat_id=-100123)) == approved
            assert not await permits_job(db,route,SimpleNamespace(dest_chat_id=-100999))
            route.created_at -= timedelta(days=1)
            assert not await permits_job(db,route,SimpleNamespace(dest_chat_id=-100123))
            assert await permits_message(db,run,{'dest':'-100123'}) == approved
            assert not await permits_message(db,run,{'dest':'-100999'})
            assert not await permits_message(db,None,{'dest':'-100123'})
    finally:
        await engine.dispose()


def check(client, base, auth, role, url):
    cid = asyncio.run(seed(url))
    path = f'{base}/api/work-clusters/{cid}'
    endpoint = path + '/target-review'
    headers = {'X-CSRF-Token': auth['csrf_token']}
    r = client.get(endpoint)
    if role == 'operator':
        assert r.status_code == 403
        assert client.put(endpoint, headers=headers, json={'approved':True,'review_token':'x'}).status_code == 403
        return
    r.raise_for_status()
    state = r.json()
    assert state['targets'] == ['-100123'] and not state['approved']
    def start():
        return client.post(path+'/start',json={'revision':1},headers=headers)
    assert start().json()['error']['code'] == 'target_review_required'
    confirm = {'approved':True, 'review_token':state['review_token']}
    assert client.put(endpoint, json=confirm).status_code == 403
    response = client.put(endpoint, headers=headers, json=confirm)
    assert response.status_code == 200 and response.json()['approved'], response.status_code
    assert client.put(endpoint, headers=headers, json=confirm).status_code == 200
    assert start().json()['error']['code'] == 'post_link_required'
    asyncio.run(check_dispatch(url,cid,True))
    revoke = {**confirm, 'approved':False}
    assert not client.put(endpoint, headers=headers, json=revoke).json()['approved']
    asyncio.run(check_dispatch(url,cid,False))
    assert start().json()['error']['code'] == 'target_review_required'
    client.put(endpoint, headers=headers, json=confirm).raise_for_status()
    asyncio.run(edit(url, cid))
    assert not client.get(endpoint).json()['approved']
    assert client.put(endpoint, headers=headers, json=confirm).status_code == 409
    assert start().json()['error']['code'] == 'target_review_required'
