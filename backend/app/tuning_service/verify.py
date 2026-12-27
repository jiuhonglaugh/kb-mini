"""应用效果验证（闭环）：前后窗口指标对比、应用记录列表与撤销。"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from .. import auth, permissions, services
from ..database import get_db
from ..feedback_service.common import NOT_OUT_OF_SCOPE_SQL
from .common import (
    ALLOWED_CHANGES,
    VERDICT_LABELS,
    VERIFY_HELPFUL_DELTA,
    VERIFY_MIN_CALLS,
    VERIFY_MIN_FEEDBACK,
    VERIFY_NO_HIT_DELTA,
    VERIFY_WINDOW_DAYS,
    _json_loads,
    _kb_ab_runs,
    _pct,
)


# ---------------------------------------------------------------- 应用效果验证（闭环）
def _window_metrics(conn, kb_id: int, start: str | None, end: str | None) -> dict:
    """区间 [start, end) 内该库的反馈与召回质量（时间口径与 audit_logs / feedback 的 created_at 一致，UTC）。"""
    cond = "kb_id=?"
    params: list[Any] = [kb_id]
    if start:
        cond += " AND created_at>=?"
        params.append(start)
    if end:
        cond += " AND created_at<?"
        params.append(end)
    f = conn.execute(
        f"SELECT COUNT(*) AS total, SUM(CASE WHEN rating=1 THEN 1 ELSE 0 END) AS up "
        f"FROM feedback WHERE {cond} AND {NOT_OUT_OF_SCOPE_SQL}", params,
    ).fetchone()
    total = int(f["total"] or 0)
    up = int(f["up"] or 0)
    a = conn.execute(
        f"""SELECT COUNT(*) AS calls,
                   SUM(CASE WHEN hit_count>0 THEN 1 ELSE 0 END) AS hit_calls,
                   SUM(hit_count) AS hits, SUM(low_count) AS low_hits,
                   AVG(CASE WHEN hit_count>0 THEN top_score END) AS avg_top
            FROM audit_logs
            WHERE {cond} AND action IN ('retrieve','ask') AND status='success'""",
        params,
    ).fetchone()
    calls = int(a["calls"] or 0)
    hit_calls = int(a["hit_calls"] or 0)
    hits = int(a["hits"] or 0)
    low_hits = int(a["low_hits"] or 0)
    return {
        "from": start or "", "to": end or "",
        "feedback_total": total, "up": up, "down": total - up,
        "helpful_rate": round(up / total, 4) if total else None,
        "calls": calls, "hit_calls": hit_calls, "no_hit_calls": calls - hit_calls,
        "no_hit_rate": round((calls - hit_calls) / calls, 4) if calls else None,
        "low_ratio": round(low_hits / hits, 4) if hits else None,
        "avg_top": round(float(a["avg_top"]), 4) if a["avg_top"] is not None else None,
    }


def _verify(conn, row: dict) -> dict:
    """对比应用前 / 应用后各 window_days 天的反馈与召回质量，给出结论（不落库，每次实时算）。"""
    win = int(row.get("window_days") or VERIFY_WINDOW_DAYS)
    kb_id = int(row["kb_id"])
    applied = str(row.get("applied_at") or "")
    b_start = conn.execute("SELECT datetime(?, ?)", (applied, f"-{win} days")).fetchone()[0]
    a_end = conn.execute("SELECT datetime(?, ?)", (applied, f"+{win} days")).fetchone()[0]
    before = _window_metrics(conn, kb_id, b_start, applied)
    after = _window_metrics(conn, kb_id, applied, a_end)
    runs = _kb_ab_runs(conn, kb_id)
    ab_before = next((r for r in runs if (r["created_at"] or "") < applied), None)
    ab_after = next((r for r in runs if (r["created_at"] or "") >= applied), None)
    dh = None
    if before["helpful_rate"] is not None and after["helpful_rate"] is not None:
        dh = round(after["helpful_rate"] - before["helpful_rate"], 4)
    dnh = None
    if before["no_hit_rate"] is not None and after["no_hit_rate"] is not None:
        dnh = round(after["no_hit_rate"] - before["no_hit_rate"], 4)

    status = str(row.get("status") or "applied")
    enough = after["calls"] >= VERIFY_MIN_CALLS or after["feedback_total"] >= VERIFY_MIN_FEEDBACK
    has_baseline = before["calls"] > 0 or before["feedback_total"] > 0
    if status == "reverted":
        verdict = "reverted"
        conclusion = "已撤销这次应用，配置已恢复到应用前；以下为历史区间数据，仅供参考。"
        advice = ""
    elif not enough:
        verdict = "observing"
        conclusion = (f"应用后样本不足（{after['calls']} 次调用、{after['feedback_total']} 条反馈），"
                      "还看不出效果，继续观察。")
        need = []
        if after["calls"] < VERIFY_MIN_CALLS:
            need.append(f"检索/问答调用 {VERIFY_MIN_CALLS - after['calls']} 次")
        if after["feedback_total"] < VERIFY_MIN_FEEDBACK:
            need.append(f"反馈 {VERIFY_MIN_FEEDBACK - after['feedback_total']} 条")
        advice = "还需积累：" + "、".join(need) + "；或去「检索评测」用同一评测集跑一轮 A/B 直接验证。"
    elif not has_baseline:
        verdict = "observing"
        conclusion = "应用前该库没有反馈或检索记录，缺少对比基线，暂只记录应用后的表现。"
        advice = "建议到「检索评测」跑一轮 A/B，用 Recall / MRR 的 Δ 来判断是否真的有提升。"
    else:
        improved = (dh is not None and dh >= VERIFY_HELPFUL_DELTA) or \
                   (dnh is not None and dnh <= -VERIFY_NO_HIT_DELTA)
        worse = (dh is not None and dh <= -VERIFY_HELPFUL_DELTA) or \
                (dnh is not None and dnh >= VERIFY_NO_HIT_DELTA)
        parts = []
        if dh is not None:
            parts.append(f"有帮助率 {_pct(before['helpful_rate'])} → {_pct(after['helpful_rate'])}")
        if dnh is not None:
            parts.append(f"未命中率 {_pct(before['no_hit_rate'])} → {_pct(after['no_hit_rate'])}")
        metric_txt = "，".join(parts) if parts else "缺少可对比的指标"
        if improved and not worse:
            verdict = "improved"
            conclusion = f"应用后指标改善：{metric_txt}。"
            advice = "保持当前配置，继续收集反馈；如想进一步确认，可到「检索评测」跑 A/B 复测。"
        elif worse and not improved:
            verdict = "worse"
            conclusion = f"应用后指标变差：{metric_txt}。"
            advice = "建议点「撤销应用」恢复到应用前配置，或到「检索评测」复测确认后再决定。"
        else:
            verdict = "neutral"
            conclusion = f"应用前后指标无明显变化：{metric_txt}（变化未超过判定阈值）。"
            advice = "可继续观察更多反馈，或到「检索评测」跑 A/B 验证。"
    return {
        "verdict": verdict, "label": VERDICT_LABELS.get(verdict, verdict),
        "conclusion": conclusion, "advice": advice,
        "window_days": win,
        "before": before, "after": after,
        "delta_helpful": dh, "delta_no_hit": dnh,
        "ab_before": ab_before, "ab_after": ab_after,
        "suggest_revert": verdict == "worse",
    }


def _application_out(conn, row: dict) -> dict:
    return {
        "id": int(row["id"]), "kb_id": int(row["kb_id"]), "kb_name": row.get("kb_name") or "",
        "user_id": int(row["user_id"]), "username": row.get("username") or "",
        "code": row.get("code") or "", "rule_name": row.get("rule_name") or "",
        "changes": _json_loads(row.get("changes"), {}),
        "before": _json_loads(row.get("before_json"), {}),
        "after": _json_loads(row.get("after_json"), {}),
        "status": row.get("status") or "applied",
        "applied_at": row.get("applied_at") or "",
        "reverted_at": row.get("reverted_at") or "",
        "verify": _verify(conn, row),
    }


def applications(user: dict, kb_id: int | None = None, scope: str | None = "personal",
                 limit: int = 30) -> dict:
    """调参应用记录 + 效果验证。传 kb_id 看单库；不传按空间范围列出各库最近记录。"""
    uid = int(user["id"])
    if kb_id:
        permissions.require_kb_access(uid, int(kb_id), "read")
        kb_ids = [int(kb_id)]
    else:
        info = permissions.resolve_scope(user, scope or "personal")
        kb_ids = permissions.scope_kb_ids(user, info)
        if not kb_ids:
            return {"kb_id": None, "items": []}
    marks = ",".join("?" for _ in kb_ids)
    lim = max(1, min(int(limit or 30), 100))
    with get_db() as conn:
        rows = conn.execute(
            f"""SELECT t.*, u.username AS username, k.name AS kb_name
                FROM tuning_applications t
                LEFT JOIN users u ON u.id=t.user_id
                LEFT JOIN knowledge_bases k ON k.id=t.kb_id
                WHERE t.kb_id IN ({marks}) ORDER BY t.id DESC LIMIT ?""",
            (*kb_ids, lim),
        ).fetchall()
        items = [_application_out(conn, dict(r)) for r in rows]
    return {"kb_id": int(kb_id) if kb_id else None, "items": items}


def revert_application(user: dict, application_id: int) -> dict:
    """撤销一次应用：仅当当前三项配置仍等于应用后的快照时，才恢复为应用前快照。"""
    uid = int(user["id"])
    with get_db() as conn:
        row = conn.execute("SELECT * FROM tuning_applications WHERE id=?", (application_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="调参应用记录不存在")
    row = dict(row)
    kb_id = int(row["kb_id"])
    permissions.require_kb_access(uid, kb_id, "manage")
    if str(row.get("status") or "applied") == "reverted":
        raise HTTPException(status_code=400, detail="这次调参已经撤销过了")
    before = _json_loads(row.get("before_json"), {})
    after = _json_loads(row.get("after_json"), {})
    fields = "rerank_profile_id, rerank_candidate_multiplier, rerank_min_score"
    with get_db() as conn:
        cur_row = conn.execute(f"SELECT {fields} FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone()
    if cur_row is None:
        raise HTTPException(status_code=404, detail="知识库不存在")
    cur = dict(cur_row)

    def _norm(v: Any) -> float:
        if v is None:
            return 0.0
        try:
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    changed = [k for k in ALLOWED_CHANGES if abs(_norm(cur.get(k)) - _norm(after.get(k))) > 1e-6]
    if changed:
        raise HTTPException(
            status_code=409,
            detail="应用后该库的重排配置又被改动过，无法自动撤销；请到知识库设置中手动调整",
        )
    rev_kw = {
        "rerank_profile_id": int(before["rerank_profile_id"]) if before.get("rerank_profile_id") else 0,
        "rerank_candidate_multiplier": (
            int(before["rerank_candidate_multiplier"])
            if before.get("rerank_candidate_multiplier") is not None else 0
        ),
        "rerank_min_score": (
            float(before["rerank_min_score"]) if before.get("rerank_min_score") is not None else -1
        ),
    }
    kb_out = services.update_kb(uid, kb_id, **rev_kw)
    with get_db() as conn:
        conn.execute(
            "UPDATE tuning_applications SET status='reverted', reverted_at=datetime('now'), reverted_by=? WHERE id=?",
            (uid, application_id),
        )
    detail = f"kb={kb_id} app={application_id} code={row.get('code') or '-'} " + " ".join(
        f"{k}: {after.get(k)}->{before.get(k)}" for k in ALLOWED_CHANGES
    )
    auth.audit(uid, "web", "tuning_revert", detail, resource_type="kb", resource_id=kb_id)
    with get_db() as conn:
        new_row = conn.execute(
            """SELECT t.*, u.username AS username, k.name AS kb_name
               FROM tuning_applications t
               LEFT JOIN users u ON u.id=t.user_id
               LEFT JOIN knowledge_bases k ON k.id=t.kb_id
               WHERE t.id=?""",
            (application_id,),
        ).fetchone()
        app_out = _application_out(conn, dict(new_row))
    return {"ok": True, "application": app_out, "kb": kb_out}
