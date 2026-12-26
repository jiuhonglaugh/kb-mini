"""调参总览（overview）与一键应用建议（apply）。"""
from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException

from .. import auth, feedback_service, permissions, services
from ..config import settings
from ..database import get_db
from .common import ALLOWED_CHANGES, RULES, SEV_RANK, VERIFY_WINDOW_DAYS, _same
from .suggestions import suggestions


def overview(user: dict, scope: str | None = "personal", days: Any = None) -> dict:
    """当前空间内各库的调参建议总览（只列有样本或有建议的库）。"""
    info = permissions.resolve_scope(user, scope or "personal")
    win = feedback_service._clamp_days(days, int(getattr(settings, "feedback_window_days", 30)))
    kb_ids = permissions.scope_kb_ids(user, info)
    items: list[dict] = []
    for kid in kb_ids:
        try:
            r = suggestions(user, kid, win)
        except HTTPException:
            continue
        s = r["sample"]
        if not r["suggestions"] and s["feedback_total"] == 0 and s["calls"] == 0:
            continue
        actionable = [x for x in r["suggestions"] if x["code"] not in ("T0", "TR")]
        top_sev = None
        if r["suggestions"]:
            top_sev = sorted(r["suggestions"], key=lambda x: SEV_RANK.get(x["severity"], 9))[0]["severity"]
        items.append({
            "kb_id": kid, "kb_name": r["kb_name"],
            "helpful_rate": s["helpful_rate"], "feedback_total": s["feedback_total"],
            "down": s["down"], "down_unhandled": s["down_unhandled"],
            "calls": s["calls"], "no_hit_rate": s["no_hit_rate"],
            "top_severity": top_sev, "suggestion_count": len(actionable),
            "suggestions": r["suggestions"],
        })
    items.sort(key=lambda x: (
        SEV_RANK.get(x["top_severity"], 9), -int(x["down"]), -int(x["calls"]), int(x["kb_id"]),
    ))
    return {
        "scope": info["scope"], "scope_label": feedback_service._scope_label(user, info),
        "days": win, "items": items,
    }


def apply(user: dict, kb_id: int, payload: dict) -> dict:
    """应用调参建议：仅允许重排三项，复用 services.update_kb（含权限/范围校验与 update_kb 审计）。"""
    uid = int(user["id"])
    payload = payload or {}
    code = str(payload.get("code") or "").strip()
    changes = payload.get("changes") or {}
    if not isinstance(changes, dict) or not changes:
        raise HTTPException(status_code=400, detail="缺少要应用的变更 changes")
    unknown = sorted(set(changes.keys()) - set(ALLOWED_CHANGES))
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"仅支持应用重排相关配置（{'、'.join(ALLOWED_CHANGES)}），不支持：{'、'.join(unknown)}",
        )
    permissions.require_kb_access(uid, kb_id, "manage")
    norm: dict[str, Any] = {}
    for k, v in changes.items():
        try:
            if k == "rerank_min_score":
                norm[k] = round(float(v), 4)
            else:
                norm[k] = int(v)
        except (TypeError, ValueError):
            raise HTTPException(status_code=400, detail=f"参数 {k} 取值无效")
    if code:
        cur = suggestions(user, kb_id)
        hit = next(
            (s for s in cur["suggestions"]
             if s["code"].upper() == code.upper() and s.get("apply")),
            None,
        )
        if hit is None:
            raise HTTPException(status_code=409, detail="该建议已失效，请刷新后重试")
        for k, v in norm.items():
            exp = hit["apply"].get(k)
            if exp is None or not _same(exp, v):
                raise HTTPException(status_code=409, detail="建议内容已变化，请刷新后重试")
    with get_db() as conn:
        before_row = conn.execute(
            "SELECT rerank_profile_id, rerank_candidate_multiplier, rerank_min_score "
            "FROM knowledge_bases WHERE id=?", (kb_id,),
        ).fetchone()
    before = dict(before_row) if before_row is not None else {}
    kb_out = services.update_kb(uid, kb_id, **norm)
    with get_db() as conn:
        after_row = conn.execute(
            "SELECT rerank_profile_id, rerank_candidate_multiplier, rerank_min_score "
            "FROM knowledge_bases WHERE id=?", (kb_id,),
        ).fetchone()
    after = dict(after_row) if after_row is not None else {}
    detail = f"kb={kb_id} code={code or '-'} " + " ".join(
        f"{k}: {before.get(k)}->{after.get(k)}" for k in norm
    )
    auth.audit(uid, "web", "tuning_apply", detail, resource_type="kb", resource_id=kb_id)
    # 留一条应用记录，之后按 applied_at 前后窗口自动做效果验证（或手动撤销）
    rule_name = next((r["name"] for r in RULES if r["code"].upper() == code.upper()), "")
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO tuning_applications
               (kb_id, user_id, code, rule_name, changes, before_json, after_json, window_days)
               VALUES(?,?,?,?,?,?,?,?)""",
            (
                kb_id, uid, code, rule_name,
                json.dumps(norm, ensure_ascii=False),
                json.dumps(before, ensure_ascii=False),
                json.dumps(after, ensure_ascii=False),
                VERIFY_WINDOW_DAYS,
            ),
        )
        application_id = int(cur.lastrowid)
    return {"ok": True, "applied": norm, "before": before, "after": after, "kb": kb_out,
            "application_id": application_id}
