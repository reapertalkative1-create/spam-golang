"""Persist cluster drafts, and retire forward loops left by previous installations."""
from collections import Counter

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.audit import record_audit, record_system_audit
from app.errors import ApiError
from app.models import ForwardJob, ForwardRoute, WorkCluster
from app.services.jobs import cancel_pending_for_route


async def save_draft(db, request, user, request_id, data):
    """A replay returns the same draft. Only the transaction creating it writes an audit."""
    try:
        async with db.begin_nested():
            draft = WorkCluster(id=request_id, created_by=user.id, **data)
            db.add(draft)
            await db.flush()
    except IntegrityError:
        existing = await db.get(WorkCluster, request_id)
        if existing is None:
            if await db.scalar(select(WorkCluster.id).where(WorkCluster.name_key == data["name_key"])):
                raise ApiError(409, "name_taken", "Tên cụm đã tồn tại. Hãy chọn tên khác.") from None
            raise
        if existing.created_by != user.id or any(getattr(existing, key) != value for key, value in data.items()):
            raise ApiError(409, "request_conflict", "Mã yêu cầu đã được dùng để lưu cấu hình khác.") from None
        return existing

    await record_audit(db, request, "work_cluster.create", actor=user, target_type="work_cluster",
                       target_id=str(draft.id), details={"accounts": len(draft.account_ids), "targets": len(draft.targets)})
    return draft


async def check_unresolved(db, cluster_id, post_link):
    config = ForwardRoute.link_config
    unresolved = await db.scalar(select(ForwardJob.id).join(ForwardRoute).where(
        config["work_cluster_id"].as_string() == str(cluster_id),
        config["post_link"].as_string() == post_link,
        ForwardJob.last_error_code == "delivery_uncertain",
        ForwardJob.status.in_(("failed", "dead_letter")),
    ).limit(1))
    if unresolved:
        raise ApiError(409, "delivery_uncertain",
                       "Lượt trước có tin chưa xác nhận đã gửi. Mở Hàng đợi tác vụ để đối chiếu trước khi chuẩn bị lại bài này.")


async def retire_forward_loops(db, now):
    clusters = (await db.scalars(select(WorkCluster).where(
        WorkCluster.cluster_type == "forward", WorkCluster.loop_active.is_(True)
    ).order_by(WorkCluster.id).with_for_update(skip_locked=True))).all()
    for cluster in clusters:
        config = ForwardRoute.link_config
        routes = (await db.scalars(select(ForwardRoute).where(
            config["work_cluster_id"].as_string() == str(cluster.id),
            config["forward_loop"].as_boolean().is_(True),
            config["loop_enabled"].as_boolean().is_(True),
        ).order_by(ForwardRoute.id).with_for_update())).all()
        for route in routes:
            route.link_config = {**route.link_config, "loop_enabled": False, "auto_start": False}
            route.status = "stopped"
            await cancel_pending_for_route(db, route.id, now)
        cluster.loop_active = False
        cluster.loop_block_reason = "legacy_loop_stopped"
        record_system_audit(db, "work_cluster.loop_retired", target_type="work_cluster", target_id=str(cluster.id))


def forward_progress(outcomes, *, retired, sample_size):
    counts = Counter(row["status"] for row in outcomes)
    uncertain = sum(row.get("error_code") == "delivery_uncertain" and row["status"] == "failed" for row in outcomes)
    running = bool(counts["pending"])
    if retired:
        status = "stopping" if running else "stopped"
    elif running:
        status = "running"
    elif counts["blocked"]:
        status = "blocked"
    elif counts["failed"]:
        status = "completed_with_errors"
    elif counts["stopped"]:
        status = "stopped"
    elif not outcomes or counts["not_started"]:
        status = "not_started"
    elif counts["skipped"] == len(outcomes):
        status = "skipped"
    else:
        status = "completed"

    # Put unresolved items first even when thousands of pending rows follow.
    sample = sorted(outcomes, key=lambda row: (
        row.get("error_code") != "delivery_uncertain", row["status"] not in ("failed", "blocked"),
        row.get("account_id", ""), row["ref"],
    ))[:sample_size]
    return {
        "run_status": status, "running": running, "total_count": len(outcomes),
        "completed_count": sum(counts[key] for key in ("done", "failed", "stopped", "skipped")),
        "done_count": counts["done"], "failed_count": counts["failed"] - uncertain,
        "blocked_count": counts["blocked"], "uncertain_count": uncertain,
        "error_count": counts["failed"] + counts["blocked"], "outcomes": sample,
    }
