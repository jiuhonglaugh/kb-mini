"""运维接口 GET /api/dashboard/ops：服务与任务概览。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends

from ... import auth, monitoring, permissions
from .common import _ops_activity_clause, _scope_label
from .ops_infra import build_backup_block, build_scheduler_block, build_storage_block

router = APIRouter()


@router.get("/dashboard/ops")
def dashboard_ops(scope: str | None = None, user=Depends(auth.current_user)):
    """概览「服务与任务」页数据：系统级运维状态 + 延迟 / 索引新鲜度 / 安全 / 成本监控。

    数据隔离：
    - 所有监控数据按当前空间（scope：personal / team:<id> / all）与知识库权限过滤，
      只能看到自己有权访问的知识库及其调用、文档、索引与访问记录；
    - 调度器 / 备份 / 存储与磁盘属于系统级信息（caps.infra=true），仅系统管理员返回。
    """
    uid = int(user["id"])
    admin = permissions.is_admin(user)
    info = permissions.resolve_scope(user, scope or permissions.default_scope(user))
    # 当前空间内 ∩ 当前用户有权访问的知识库（管理员「全部空间」同样不含他人个人库）
    allowed = set(permissions.accessible_kb_ids(uid))
    kb_ids = [k for k in permissions.scope_kb_ids(user, info) if k in allowed]
    user_ids = permissions.scope_activity_user_ids(user, info)
    activity = _ops_activity_clause(info, kb_ids, user_ids)
    audit_scope = permissions.audit_scope_clause(info, uid)
    scope_label = _scope_label(info)

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    now_iso = now_dt.isoformat(timespec="seconds")
    since_24h = now_dt - timedelta(hours=24)
    since_7d = now_dt - timedelta(days=7)

    sched = backup = storage = None
    if admin:
        sched = build_scheduler_block(since_24h)
        backup = build_backup_block(since_7d)
        storage = build_storage_block()

    # 4) 延迟 / 安全 / 索引新鲜度 / 成本（统一来自审计日志与业务表，按空间与权限过滤）
    try:
        latency = monitoring.latency_stats(7, activity=activity)
    except Exception:  # noqa: BLE001
        latency = {"days": 7, "sample": 0, "slow": [], "by_day": []}
    try:
        security = monitoring.security_stats(7, audit_scope=audit_scope)
    except Exception:  # noqa: BLE001
        security = {"days": 7, "by_action": [], "by_user": [], "top_ips": [], "recent": [], "by_day": []}
    try:
        freshness = monitoring.freshness_stats(kb_ids=kb_ids)
    except Exception:  # noqa: BLE001
        freshness = {}
    try:
        cost = monitoring.cost_stats(7, activity=activity, kb_ids=kb_ids)
    except Exception:  # noqa: BLE001
        cost = {"days": 7, "by_day": [], "by_channel": [], "by_kb": []}

    return {
        "generated_at": now_iso,
        "scope": info["scope"],
        "scope_label": scope_label,
        "kb_count": len(kb_ids),
        "caps": {"infra": admin},
        "scheduler": sched,
        "backup": backup,
        "storage": storage,
        "latency": latency,
        "security": security,
        "freshness": freshness,
        "cost": cost,
    }
