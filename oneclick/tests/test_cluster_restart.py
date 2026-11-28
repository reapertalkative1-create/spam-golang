import asyncio
from datetime import timedelta
from types import SimpleNamespace
import uuid

import pytest
from sqlalchemy import select, update
from app.models import ForwardJob, TelegramAccount
from app.types import utcnow
from worker.forwarding import ForwardEngine
from worker.telegram_backend import BackendError
from conftest import run_db


def post(env, path, body=None, worker=False):
    response = env.client.post(path, headers=env.wh if worker else env.headers, json=body)
    assert response.status_code < 300, response.text
    return response.json()


def claim(env):
    return post(env, '/api/worker/v1/jobs/claim', {'max_jobs':10, 'wait_seconds':0}, True)['jobs']


def start_jobs(env, jobs):
    return post(env, '/api/worker/v1/jobs/start', {'jobs':[{'id':j['id'],'epoch':j['epoch']} for j in jobs]}, True)


def new_cluster(env):
    return post(env, '/api/work-clusters', {'request_id':str(uuid.uuid4()),'name':'restart test',
        'account_ids':env.ids,'targets_text':'@test_group_one\n@test_group_two',
        'post_link':'https://t.me/test_source/57','delay_seconds':150,'delay_max_seconds':180,'mode':'forward'})


def start(env, cluster, request_id=None):
    return post(env, f"/api/work-clusters/{cluster['id']}/start",
                {'request_id':request_id or str(uuid.uuid4()),'revision':cluster['revision']})


@pytest.mark.parametrize('phase', ['pending', 'claimed'])
def test_stop_releases_unsent_work_and_restart_delivers(queue_env, phase):
    env=queue_env
    cluster=new_cluster(env)
    for _ in range(3):
        request_id=str(uuid.uuid4())
        previous=start(env, cluster, request_id)
        old=claim(env) if phase=='claimed' else []
        post(env, f"/api/work-clusters/{cluster['id']}/stop")
        # Lost responses to a previous Run must not restart its stopped batch.
        replay=start(env, cluster, request_id)
        assert not replay['cluster']['loop_active']
        current=start(env, cluster)
        assert current['batch_id'] != previous['batch_id']
        fresh=claim(env)
        assert len(fresh)==2, 'Unsent old work must not block restart or invent a send cooldown'
        assert {j['id'] for j in old}.isdisjoint(j['id'] for j in fresh)
        assert start_jobs(env, old)['started']==[]
        assert len(start_jobs(env, fresh)['started'])==2
        post(env, '/api/worker/v1/jobs/results', {'results':[
            {'id':j['id'],'epoch':j['epoch'],'status':'succeeded','dest_message_id':1} for j in fresh]}, True)
        card=env.client.get('/api/work-clusters/'+cluster['id']).json()
        assert card['done_count']==2
        post(env, f"/api/work-clusters/{cluster['id']}/stop")
        # Advance only actual delivery timestamps. Account leases stay live.
        async def elapsed(db):
            past=utcnow()-timedelta(seconds=200)
            await db.execute(update(ForwardJob).where(ForwardJob.started_at.is_not(None)).values(
                finished_at=past,started_at=past,claimed_at=past))
        run_db(env.settings, elapsed)


def test_running_result_settles_old_run_and_restart_keeps_real_cooldown(queue_env):
    env=queue_env;cluster=new_cluster(env);start(env,cluster)
    old=claim(env);start_jobs(env,old)
    post(env, f"/api/work-clusters/{cluster['id']}/stop")
    start(env,cluster)
    assert claim(env)==[]  # in-flight sends still reserve their destinations
    post(env, '/api/worker/v1/jobs/results', {'results':[
        {'id':j['id'],'epoch':j['epoch'],'status':'succeeded','dest_message_id':1} for j in old]}, True)
    assert env.client.get('/api/work-clusters/'+cluster['id']).json()['done_count']==0
    async def elapsed(db):
        past=utcnow()-timedelta(seconds=200)
        await db.execute(update(ForwardJob).where(ForwardJob.started_at.is_not(None)).values(
            finished_at=past,started_at=past,claimed_at=past))
        # FloodWait remains authoritative across Stop/Run.
        account=await db.get(TelegramAccount,uuid.UUID(env.ids[0]))
        account.flood_wait_until=utcnow()+timedelta(minutes=10)
    run_db(env.settings,elapsed)
    fresh=claim(env)
    assert fresh and all(j['account_id']!=env.ids[0] for j in fresh)


def job(mid=1, account='a'):
    return {'id':str(mid),'epoch':1,'account_id':account,'source_chat_id':-1,
            'dest_chat_id':-2,'message_id':mid,'mode':'forward','post_once':True}


class Client:
    def __init__(self, jobs):
        self.jobs=jobs;self.results=[];self.stopped=False;self.started=[]
    async def claim_jobs(self, *args):
        jobs,self.jobs=self.jobs,[]
        return jobs
    async def start_jobs(self, jobs):
        self.started.append([j['id'] for j in jobs])
        return (set() if self.stopped else {j['id'] for j in jobs}),set()
    async def post_job_results(self, results):
        self.results.extend(results)
        return []


def engine(client, backend, **options):
    manager=SimpleNamespace(handle_for=lambda aid:aid,connected_accounts=lambda:['a','b'])
    return ForwardEngine(client,manager,backend,send_interval=0,claim_wait=0,**options)


def test_cancelled_telegram_future_does_not_kill_engine():
    async def run():
        class Backend:
            async def forward(self, handle, src, mid, dst, mode):
                if mid==1:raise asyncio.CancelledError()
                return mid
        client=Client([job()]);eng=engine(client,Backend())
        assert await eng.execute_once()==1
        assert client.results[0]['error_code']=='delivery_uncertain'
        client.jobs=[job(2)]
        assert await eng.execute_once()==1
        assert client.results[-1]['status']=='succeeded'
    asyncio.run(run())


def test_hung_sender_is_bounded_and_other_sender_reports_without_waiting():
    async def run():
        hung=asyncio.Event();cancelled=asyncio.Event()
        class Backend:
            async def forward(self, handle, src, mid, dst, mode):
                if handle=='a':
                    hung.set()
                    try:await asyncio.Event().wait()
                    finally:cancelled.set()
                return mid
        client=Client([job(),job(2,'b')]);eng=engine(client,Backend(),job_timeout=.15)
        work=asyncio.create_task(eng.execute_once())
        await hung.wait()
        for _ in range(50):
            if client.results:break
            await asyncio.sleep(.001)
        assert client.results and client.results[0]['id']=='2'
        assert not cancelled.is_set()
        assert await asyncio.wait_for(work,1)==2
        assert cancelled.is_set()
        assert client.results[-1]['error_code']=='delivery_uncertain'
    asyncio.run(run())


def test_stop_during_batch_prevents_next_send_and_worker_shutdown_propagates():
    async def run():
        client=Client([job(),job(2)])
        sent=[]
        class Backend:
            async def forward(self, handle, src, mid, dst, mode):
                sent.append(mid);client.stopped=True
                return mid
        eng=engine(client,Backend())
        assert await eng.execute_once()==1
        assert sent==[1] and client.started==[['1'],['2']]
        entered=asyncio.Event()
        class Hung:
            async def forward(self,*args):
                entered.set();await asyncio.Event().wait()
        client=Client([job()]);eng=engine(client,Hung())
        work=asyncio.create_task(eng.execute_once());await entered.wait();work.cancel()
        with pytest.raises(asyncio.CancelledError):await work
        assert client.results==[]
    asyncio.run(run())


def test_flood_wait_and_permission_error_are_scoped_to_their_sender_or_job():
    async def run():
        sent=[]
        class Backend:
            async def forward(self, handle, src, mid, dst, mode):
                if mid==1:raise BackendError('flood_wait',600)
                if mid==3:raise BackendError('admin_required')
                sent.append(mid);return mid
        client=Client([job(1),job(2),job(3,'b'),job(4,'b')])
        eng=engine(client,Backend())
        assert await eng.execute_once()==4
        results={r['id']:r for r in client.results}
        assert sent==[4]
        assert results['1']['retry_after']==600
        assert results['2']['error_code']=='flood_wait' and results['2']['retry_after']>=599
        assert results['3']['error_code']=='admin_required'
        assert results['4']['status']=='succeeded'
    asyncio.run(run())
