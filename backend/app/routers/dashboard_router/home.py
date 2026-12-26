"""首页聚合数据接口 GET /api/dashboard。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ... import auth, feedback_service, permissions
from ...database import get_db
from .common import (
    DashCtx,
    _activity_where,
    _audit_where_factory,
    _in_clause,
    _last_days,
    _scope_label,
)
from .health import build_health
from .overview import (
    build_channel_stats,
    build_kb_distribution,
    build_needs_reindex,
    build_overview,
    build_recent_audit,
    build_recent_qa,
    build_trend,
)
from .recall import build_recall

router = APIRouter()


@router.get("/dashboard")
def dashboard(days: int = 14, scope: str | None = None, user=Depends(auth.current_user)):
    """一次性返回首页所需的概览、趋势、分布、动态与健康状态。

    days: 趋势天数，限制 7~30，默认 14。
    scope: personal（默认，个人空间）/ team:<id>（指定团队）/ all（全系统，管理员）。
    """
    uid = int(user["id"])
    info = permissions.resolve_scope(user, scope or "personal")
    mode = info["mode"]
    days = max(7, min(int(days), 30))
    labels = _last_days(days)
    since = labels[0] + " 00:00:00"
    today_start = labels[-1] + " 00:00:00"

    kb_ids = permissions.scope_kb_ids(user, info)
    activity_user_ids = permissions.scope_activity_user_ids(user, info)
    kb_cond, kb_args = _in_clause("kb.id", kb_ids)
    kb_plain_cond, kb_plain_args = _in_clause("id", kb_ids)
    qa_cond, qa_args = _activity_where("qa", kb_ids, activity_user_ids)
    rt_cond, rt_args = _activity_where("rt", kb_ids, activity_user_ids)

    audit_cond, audit_args = permissions.audit_scope_clause(info, uid)
    audit_where = _audit_where_factory(audit_cond, audit_args)
    scope_label = _scope_label(info)

    with get_db() as conn:
        ctx = DashCtx(
            conn=conn, uid=uid, info=info, mode=mode, labels=labels,
            since=since, today_start=today_start, kb_ids=kb_ids,
            activity_user_ids=activity_user_ids,
            kb_cond=kb_cond, kb_args=kb_args,
            kb_plain_cond=kb_plain_cond, kb_plain_args=kb_plain_args,
            qa_cond=qa_cond, qa_args=qa_args, rt_cond=rt_cond, rt_args=rt_args,
            audit_where=audit_where,
        )
        overview = build_overview(ctx)
        trend = build_trend(ctx)
        kb_distribution = build_kb_distribution(ctx)
        needs_reindex = build_needs_reindex(ctx)
        recent_qa = build_recent_qa(ctx)
        recent_audit = build_recent_audit(ctx)
        channel_dist, external_trend = build_channel_stats(ctx)
        recall_quality, recall_summary, recall_trend = build_recall(ctx)

    # ---------- 健康状态：展示该用户自己设置的默认接口 ----------
    health = build_health(uid, len(needs_reindex))

    # ---------- 用户反馈（与空间/天数口径一致）----------
    fb = feedback_service.summary(user, scope, days)
    fb_summary = {k: fb[k] for k in ("total", "up", "down", "helpful_rate", "down_unhandled")}
    fb_summary["by_track"] = fb["by_track"]
    fb_summary["down_breakdown"] = fb["down_breakdown"]
    fb_trend = fb["trend"]
    fb_reasons = [
        {"code": r["code"], "label": r["label"], "count": r["count"]} for r in fb["by_reason"]
    ]
    fb_recent_negative = feedback_service.recent_negative(user, scope, days, 5)

    return {
        "overview": overview,
        "trend": trend,
        "kb_distribution": kb_distribution,
        "needs_reindex": needs_reindex,
        "recent_qa": recent_qa,
        "recent_audit": recent_audit,
        "channel_dist": channel_dist,
        "external_trend": external_trend,
        "recall_quality": recall_quality,
        "recall_summary": recall_summary,
        "recall_trend": recall_trend,
        "feedback_summary": fb_summary,
        "feedback_trend": fb_trend,
        "feedback_reasons": fb_reasons,
        "recent_negative": fb_recent_negative,
        "health": health,
        "days": days,
        "scope": info["scope"],
        "scope_label": scope_label,
    }
