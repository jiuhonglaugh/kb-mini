"""差评转评测用例：按 feedback_id 或 qa_id 取问题，写入目标评测集并回填差评关联。"""
from __future__ import annotations

from fastapi import HTTPException

from .. import auth, feedback_service
from ..database import get_db
from .common import MAX_CASES, _case_input, _get_dataset, _normalize_case, _require_editable


def create_case_from_feedback(payload: dict, user: dict) -> dict:
    """差评转评测用例：问题取自原问答（或模型自动回传时的检索快照），期望文档/关键词判据由用户填写。

    - 两种差评入口都支持：网页人工反馈传 qa_id（或 feedback_id），Agent 模型自动回传的差评传 feedback_id；
    - 仅反馈归属本人（或超级管理员）可转；目标评测集必须属于本人；只有差评（rating=-1）可转；
    - 同评测集已有相同问题 → 409；单集上限同手工录入（50 条）；
    - 转入成功后把对应差评标记已处理并回填 linked_case_id。
    """
    _require_editable(user)
    uid = int(user["id"])
    payload = payload or {}
    try:
        fb_in = int(payload.get("feedback_id") or 0)
        qa_in = int(payload.get("qa_id") or 0)
        dataset_id = int(payload.get("dataset_id"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="缺少 feedback_id / qa_id 或 dataset_id")
    if not fb_in and not qa_in:
        raise HTTPException(status_code=400, detail="缺少 feedback_id / qa_id 或 dataset_id")
    with get_db() as conn:
        fb = None
        if fb_in:
            fb = conn.execute("SELECT * FROM feedback WHERE id=?", (fb_in,)).fetchone()
            if fb is None or (int(fb["user_id"]) != uid and not user.get("is_super_admin")):
                raise HTTPException(status_code=404, detail="反馈记录不存在")
            if int(fb["rating"] or 0) != -1:
                raise HTTPException(status_code=400, detail="只有差评可以转为评测用例")
            query = str(fb["query"] or "").strip()
            qa_id = int(fb["qa_id"] or 0)
            src_label = f"来自差评 #{int(fb['id'])}"
        else:
            qa_id = qa_in
            qa = conn.execute("SELECT * FROM qa_history WHERE id=?", (qa_id,)).fetchone()
            if qa is None or (int(qa["user_id"]) != uid and not user.get("is_super_admin")):
                raise HTTPException(status_code=404, detail="问答记录不存在")
            query = str(qa["query"] or "").strip()
            fb = conn.execute(
                "SELECT * FROM feedback WHERE qa_id=? AND user_id=?", (qa_id, uid)
            ).fetchone()
            src_label = f"来自差评 #{qa_id}"
        if not query:
            raise HTTPException(status_code=400, detail="该反馈没有问题文本，无法转为用例")
        ds = _get_dataset(conn, dataset_id, user)
        if int(ds["user_id"]) != uid:
            raise HTTPException(status_code=403, detail="不可向他人的评测集添加用例")
        n = conn.execute(
            "SELECT COUNT(*) FROM eval_cases WHERE dataset_id=?", (dataset_id,)
        ).fetchone()[0]
        if n >= MAX_CASES:
            raise HTTPException(status_code=400, detail=f"单个评测集最多 {MAX_CASES} 条用例")
        dup = conn.execute(
            "SELECT id FROM eval_cases WHERE dataset_id=? AND TRIM(query)=?", (dataset_id, query)
        ).fetchone()
        if dup is not None:
            raise HTTPException(status_code=409, detail=f"该评测集已存在相同问题的用例（#{int(dup['id'])}）")
        labels = (
            feedback_service.reason_labels(feedback_service.reason_codes(fb["reason"]))
            if fb is not None else []
        )
        note = src_label + (f"（{'、'.join(labels)}）" if labels else "")
        extra_note = str(payload.get("note") or "").strip()
        if extra_note:
            note += f"：{extra_note}"
        q, docs, kw, _note = _case_input({
            "query": query, "expected_docs": payload.get("expected_docs") or [],
            "expected_kw": payload.get("expected_kw") or "", "note": note,
        })
        cur = conn.execute(
            """INSERT INTO eval_cases
               (dataset_id, query, expected_docs, expected_kw, note, sort_order, source, source_qa_id)
               VALUES(?,?,?,?,?,?,?,?)""",
            (dataset_id, q, docs, kw, note, n, "feedback", qa_id),
        )
        case_id = int(cur.lastrowid)
        conn.execute("UPDATE eval_datasets SET updated_at=datetime('now') WHERE id=?", (dataset_id,))
        row = conn.execute("SELECT * FROM eval_cases WHERE id=?", (case_id,)).fetchone()
        out = _normalize_case(dict(row))
        fb_id = int(fb["id"]) if fb is not None else 0
        ds_name = str(ds.get("name") or "")
    if fb_id:
        feedback_service.mark_linked(fb_id, case_id, uid)
    auth.audit(uid, "web", "feedback_to_eval", f"qa={qa_id} fb={fb_id} dataset={dataset_id} case={case_id}")
    out["dataset_id"] = dataset_id
    out["dataset_name"] = ds_name
    return out
