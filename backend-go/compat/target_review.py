"""Check cluster review in the staging copy of the v5 scheduler and dispatchers."""
from sqlalchemy import text

from app.errors import ApiError

# The view checks the current revision and the actual target array. Lock the
# underlying rows until the run / claim transaction finishes.
LOCKED = """SELECT a.reviewed_at,a.targets FROM devyn_go_approved_clusters a
            WHERE a.cluster_id=:cid FOR SHARE"""


async def require_review(db, cluster):
    if not (await db.execute(text(LOCKED), {"cid": cluster.id})).first():
        raise ApiError(409, "target_review_required", "Mở Danh sách nhóm và xác nhận các nhóm đã đồng ý nhận bài.")


    # Scheduled runs can have loaded the ORM object before obtaining the
    # review lock. Read the committed targets/media again while the lock is held.
    await db.refresh(cluster, attribute_names=["targets", "revision", "message_media_id", "message_media_type"])


async def permits_job(db, route, job):
    config = route.link_config or {}
    if config.get("forward_loop"):
        return False
    cluster = config.get("work_cluster_id")
    if not cluster:
        return False
    ref = str((config.get("dest_peers") or {}).get(str(job.dest_chat_id), job.dest_chat_id))
    return bool(await db.scalar(text("""SELECT 1 FROM devyn_go_approved_clusters a
        WHERE a.cluster_id=CAST(:cid AS uuid) AND a.reviewed_at<=:created
        AND jsonb_exists(a.targets,:ref) FOR SHARE"""),
        {"cid": cluster, "created": route.created_at, "ref": ref}))


async def permits_message(db, run_id, payload):
    if not run_id or not isinstance(payload, dict):
        return False
    return bool(await db.scalar(text("""SELECT 1 FROM devyn_go_approved_clusters a
        JOIN cluster_message_runs m ON m.cluster_id=a.cluster_id
        WHERE m.id=:rid AND m.created_at>=a.reviewed_at AND jsonb_exists(a.targets,:ref)
        FOR SHARE OF a"""), {"rid": run_id, "ref": str(payload.get("dest", ""))}))
