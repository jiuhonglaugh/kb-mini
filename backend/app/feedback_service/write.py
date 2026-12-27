"""反馈写路径：网页人工反馈、外部渠道模型回传、撤回、标记已处理与评测用例关联回填。"""
from __future__ import annotations

from fastapi import HTTPException

from .. import auth, permissions
from ..database import get_db
from .common import (
    MAX_ANSWER,
    MAX_COMMENT,
    NON_QUALITY_REASONS,
    _feedback_out,
    _low_line,
    _validate_payload,
    compute_cause,
    normalize_reasons,
    reason_codes,
)


# ---------------------------------------------------------------- 写路径
def _snapshot_from_qa(qa_row: dict) -> dict:
    import json
    try:
        items = json.loads(qa_row.get("sources_json") or "[]")
    except (TypeError, ValueError):
        items = []
    if not isinstance(items, list):
        items = []
    hit = bool(items)
    rerank = bool(int(qa_row.get("rerank") or 0))
    cause, top, names = compute_cause(items, hit, rerank)
    return {
        "kb_id": int(qa_row.get("kb_id") or 0),
        "query": qa_row.get("query") or "",
        "hit": 1 if hit else 0,
        "rerank": 1 if rerank else 0,
        "top_score": top,
        "cause": cause,
        "doc_names": names,
    }


def submit_feedback(qa_id: int, payload: dict, user: dict) -> dict:
    """网页人工反馈：对本人 qa_history 记录提交/修改反馈（upsert，一人一条）。"""
    rating, reason, comment = _validate_payload(payload or {})
    uid = int(user["id"])
    with get_db() as conn:
        qa = conn.execute(
            "SELECT * FROM qa_history WHERE id=? AND user_id=?", (qa_id, uid)
        ).fetchone()
        if qa is None:
            raise HTTPException(status_code=404, detail="问答记录不存在")
        snap = _snapshot_from_qa(dict(qa))
        ans = str(qa["answer"] or "")[:MAX_ANSWER]
        row = conn.execute(
            "SELECT id FROM feedback WHERE qa_id=? AND user_id=?", (qa_id, uid)
        ).fetchone()
        if row is None:
            cur = conn.execute(
                """INSERT INTO feedback
                   (qa_id, interaction_id, channel, source, user_id, kb_id, query, answer,
                    rating, reason, comment, cause, hit, top_score, rerank, doc_names)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (qa_id, 0, "web", "user", uid, snap["kb_id"], snap["query"], ans,
                 rating, reason, comment, snap["cause"], snap["hit"],
                 snap["top_score"], snap["rerank"], snap["doc_names"]),
            )
            fid = cur.lastrowid
        else:
            fid = int(row["id"])
            conn.execute(
                """UPDATE feedback SET rating=?, reason=?, comment=?, answer=?, cause=?, hit=?,
                          top_score=?, rerank=?, doc_names=?, handled=0, handled_by=0,
                          handled_at=NULL, linked_case_id=0, updated_at=datetime('now')
                   WHERE id=?""",
                (rating, reason, comment, ans, snap["cause"], snap["hit"], snap["top_score"],
                 snap["rerank"], snap["doc_names"], fid),
            )
        out = _feedback_out(dict(conn.execute("SELECT * FROM feedback WHERE id=?", (fid,)).fetchone()))
    auth.audit(uid, "web", "qa_feedback",
               f"qa={qa_id} rating={rating} reasons={reason or '-'} c={len(comment)}")
    return {
        "feedback": out,
        "qa": {
            "hit": bool(snap["hit"]), "rerank": snap["rerank"],
            "top_score": snap["top_score"], "low_line": _low_line(bool(snap["rerank"])),
            "cause": snap["cause"],
        },
    }


def submit_interaction_feedback(
    interaction_id: int, payload: dict, user: dict,
    channel: str = "mcp", source: str = "model",
) -> dict:
    """外部渠道（Agent 模型自动回传）：对本人用户名下的 interaction 提交/修改反馈。"""
    rating, reason, comment = _validate_payload(payload or {})
    uid = int(user["id"])
    with get_db() as conn:
        it = conn.execute(
            "SELECT * FROM agent_interactions WHERE id=?", (interaction_id,)
        ).fetchone()
        if it is None or int(it["user_id"]) != uid:
            raise HTTPException(status_code=404, detail="检索交互记录不存在")
        snap = {
            "kb_id": int(it["kb_id"] or 0),
            "query": it["query"] or "",
            "hit": int(it["hit"] or 0),
            "rerank": int(it["rerank"] or 0),
            "top_score": float(it["top_score"] or 0),
            "cause": it["cause"] or "",
            "doc_names": it["doc_names"] or "",
        }
        row = conn.execute(
            "SELECT id FROM feedback WHERE interaction_id=? AND source=?",
            (interaction_id, source),
        ).fetchone()
        ans = str((payload or {}).get("answer") or "")[:MAX_ANSWER]
        if row is None:
            cur = conn.execute(
                """INSERT INTO feedback
                   (qa_id, interaction_id, channel, source, user_id, kb_id, query, answer,
                    rating, reason, comment, cause, hit, top_score, rerank, doc_names)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (0, interaction_id, channel or "mcp", source, uid, snap["kb_id"], snap["query"], ans,
                 rating, reason, comment, snap["cause"], snap["hit"],
                 snap["top_score"], snap["rerank"], snap["doc_names"]),
            )
            fid = cur.lastrowid
        else:
            fid = int(row["id"])
            conn.execute(
                """UPDATE feedback SET rating=?, reason=?, comment=?, handled=0, handled_by=0,
                          answer=CASE WHEN ?<>'' THEN ? ELSE answer END,
                          handled_at=NULL, linked_case_id=0, updated_at=datetime('now')
                   WHERE id=?""",
                (rating, reason, comment, ans, ans, fid),
            )
        out = _feedback_out(dict(conn.execute("SELECT * FROM feedback WHERE id=?", (fid,)).fetchone()))
    auth.audit(uid, channel or "mcp", "qa_feedback",
               f"interaction={interaction_id} source={source} rating={rating} "
               f"reasons={reason or '-'} c={len(comment)}")
    return {"feedback": out}


def withdraw_feedback(qa_id: int, user: dict) -> None:
    uid = int(user["id"])
    with get_db() as conn:
        cur = conn.execute("DELETE FROM feedback WHERE qa_id=? AND user_id=?", (qa_id, uid))
        deleted = cur.rowcount
    if not deleted:
        raise HTTPException(status_code=404, detail="反馈不存在")
    auth.audit(uid, "web", "qa_feedback", f"qa={qa_id} withdraw")


def _can_manage_feedback(row: dict, user: dict) -> bool:
    """反馈人本人、对所属库有 manage 权限者、管理员。"""
    uid = int(user["id"])
    if int(row["user_id"]) == uid or bool(user.get("is_admin")):
        return True
    kb_id = int(row["kb_id"] or 0)
    if kb_id > 0:
        try:
            permissions.require_kb_access(uid, kb_id, "manage")
            return True
        except HTTPException:
            return False
    return False


def set_handled(feedback_id: int, handled: bool, user: dict) -> dict:
    """标记差评已处理 / 恢复待处理：反馈人本人、对所属库有 manage 权限者、管理员。"""
    uid = int(user["id"])
    with get_db() as conn:
        row = conn.execute("SELECT * FROM feedback WHERE id=?", (feedback_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="反馈不存在")
    if not _can_manage_feedback(dict(row), user):
        raise HTTPException(status_code=403, detail="无权处理该反馈")
    flag = 1 if handled else 0
    with get_db() as conn:
        conn.execute(
            """UPDATE feedback SET handled=?, handled_by=?,
                      handled_at=CASE WHEN ?=1 THEN datetime('now') ELSE NULL END,
                      updated_at=datetime('now') WHERE id=?""",
            (flag, uid if flag else 0, flag, feedback_id),
        )
        out = _feedback_out(dict(conn.execute("SELECT * FROM feedback WHERE id=?", (feedback_id,)).fetchone()))
    auth.audit(uid, "web", "feedback_handle", f"feedback={feedback_id} handled={flag}")
    return out


def reclassify_feedback(feedback_id: int, payload: dict, user: dict) -> dict:
    """人工改判反馈：修正模型或用户的错误归因（如把误判为库外的问题改回 not_found）。

    payload: rating（1 / -1，缺省沿用原值）、reason（rating=-1 时必填）、comment（可选）。
    改判成真实差评（rating=-1 且原因不全是 out_of_scope）时重置为待处理，重新进入差评工作台与调参统计。
    """
    payload = payload or {}
    uid = int(user["id"])
    with get_db() as conn:
        row = conn.execute("SELECT * FROM feedback WHERE id=?", (feedback_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="反馈不存在")
    cur = dict(row)
    if not _can_manage_feedback(cur, user):
        raise HTTPException(status_code=403, detail="无权改判该反馈")
    try:
        rating = int(payload["rating"]) if payload.get("rating") is not None else int(cur["rating"])
    except (TypeError, ValueError):
        rating = int(cur["rating"])
    if rating not in (1, -1):
        raise HTTPException(status_code=400, detail="rating 仅支持 1（好评）或 -1（差评）")
    if rating == -1:
        codes = normalize_reasons(payload.get("reason", cur.get("reason")))
        if not codes:
            raise HTTPException(status_code=400, detail="请至少选择一个差评原因")
        reason = ",".join(codes)
    else:
        codes, reason = [], ""
    comment = str(payload.get("comment", cur.get("comment") or "")).strip()
    if len(comment) > MAX_COMMENT:
        raise HTTPException(status_code=400, detail=f"备注最多 {MAX_COMMENT} 字")
    is_quality_neg = rating == -1 and not all(c in NON_QUALITY_REASONS for c in codes)
    with get_db() as conn:
        if is_quality_neg:
            # 改判回真实差评：重置处理状态，重新进入待处理清单
            conn.execute(
                """UPDATE feedback SET rating=?, reason=?, comment=?,
                          handled=0, handled_by=0, handled_at=NULL, updated_at=datetime('now')
                   WHERE id=?""",
                (rating, reason, comment, feedback_id),
            )
        else:
            conn.execute(
                "UPDATE feedback SET rating=?, reason=?, comment=?, updated_at=datetime('now') WHERE id=?",
                (rating, reason, comment, feedback_id),
            )
        out = _feedback_out(dict(conn.execute("SELECT * FROM feedback WHERE id=?", (feedback_id,)).fetchone()))
    auth.audit(
        uid, "web", "feedback_reclassify",
        f"feedback={feedback_id} {cur['rating']}:{cur.get('reason') or '-'} -> {rating}:{reason or '-'}",
    )
    return out


def mark_linked(feedback_id: int, case_id: int, user_id: int) -> None:
    """差评转评测用例成功后回填（由 eval_service 调用，不单独写审计）。"""
    with get_db() as conn:
        conn.execute(
            """UPDATE feedback SET handled=1, handled_by=?, handled_at=datetime('now'),
                      linked_case_id=?, updated_at=datetime('now') WHERE id=?""",
            (int(user_id), int(case_id), int(feedback_id)),
        )
