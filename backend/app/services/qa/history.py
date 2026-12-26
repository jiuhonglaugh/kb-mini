"""问答与检索测试历史：分页查询、详情读取与删除（强制带 user_id）。"""
from __future__ import annotations

import json

from fastapi import HTTPException

from ... import feedback_service
from ...database import get_db
from ..kbs import get_kb


def list_tests(user_id: int, kb_id: int, limit: int = 50) -> list[dict]:
    if kb_id != 0:
        get_kb(user_id, kb_id)
    # 历史记录只展示测试问答页面（web 渠道）产生的召回记录，Token / MCP 调用不进入历史
    where = "user_id=? AND channel='web'" if kb_id == 0 else "kb_id=? AND user_id=? AND channel='web'"
    args = (user_id,) if kb_id == 0 else (kb_id, user_id)
    with get_db() as conn:
        rows = conn.execute(
            f"""SELECT id, query, top_k, threshold, hybrid, results_json, created_at,
                       rerank, rerank_model
               FROM retrieval_tests WHERE {where} ORDER BY id DESC LIMIT ?""",
            args + (limit,),
        ).fetchall()
    out = []
    for r in rows:
        items = json.loads(r["results_json"])
        preview = "; ".join(f"{it['filename']}:{it['score']}" for it in items[:3])
        out.append(
            {
                "id": r["id"],
                "query": r["query"],
                "top_k": r["top_k"],
                "threshold": r["threshold"],
                "hybrid": bool(r["hybrid"]),
                "created_at": r["created_at"],
                "results_preview": preview,
                "rerank": int(r["rerank"] or 0),
                "rerank_model": r["rerank_model"] or "",
            }
        )
    return out


def list_tests_paged(user_id: int, kb_id: int, page: int, page_size: int) -> dict:
    """分页版测试历史，返回 {items, total}。kb_id=0 表示全部。"""
    if kb_id != 0:
        get_kb(user_id, kb_id)
    page = max(1, page)
    page_size = min(max(1, page_size), 200)
    offset = (page - 1) * page_size
    where = "user_id=? AND channel='web'" if kb_id == 0 else "kb_id=? AND user_id=? AND channel='web'"
    args = (user_id,) if kb_id == 0 else (kb_id, user_id)
    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM retrieval_tests WHERE {where}", args
        ).fetchone()[0]
        rows = conn.execute(
            f"""SELECT id, query, top_k, threshold, hybrid, results_json, created_at,
                       rerank, rerank_model
               FROM retrieval_tests WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?""",
            args + (page_size, offset),
        ).fetchall()
    out = []
    for r in rows:
        items = json.loads(r["results_json"])
        preview = "; ".join(f"{it['filename']}:{it['score']}" for it in items[:3])
        out.append({
            "id": r["id"], "query": r["query"], "top_k": r["top_k"],
            "threshold": r["threshold"], "hybrid": bool(r["hybrid"]),
            "created_at": r["created_at"], "results_preview": preview,
            "rerank": int(r["rerank"] or 0),
            "rerank_model": r["rerank_model"] or "",
        })
    return {"items": out, "total": total}


def list_qa_history(user_id: int, kb_id: int, page: int, page_size: int) -> dict:
    """分页版问答历史，返回 {items, total}。kb_id=0 表示全部。"""
    if kb_id != 0:
        get_kb(user_id, kb_id)
    page = max(1, page)
    page_size = min(max(1, page_size), 200)
    offset = (page - 1) * page_size
    where = "user_id=? AND channel='web'" if kb_id == 0 else "kb_id=? AND user_id=? AND channel='web'"
    args = (user_id,) if kb_id == 0 else (kb_id, user_id)
    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) FROM qa_history WHERE {where}", args
        ).fetchone()[0]
        rows = conn.execute(
            f"""SELECT id, query, answer, top_k, threshold, model, sources_json, created_at,
                       rerank, rerank_model
               FROM qa_history WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?""",
            args + (page_size, offset),
        ).fetchall()
    out = []
    for r in rows:
        sources = json.loads(r["sources_json"])
        preview = "; ".join(s["filename"] for s in sources[:3])
        out.append({
            "id": r["id"], "query": r["query"],
            "answer": r["answer"][:200], "hit": bool(sources),
            "top_k": r["top_k"], "threshold": r["threshold"], "model": r["model"],
            "created_at": r["created_at"], "sources_preview": preview,
            "source_count": len(sources),
            "rerank": int(r["rerank"] or 0),
            "rerank_model": r["rerank_model"] or "",
        })
    feedback_service.attach_ratings(out, user_id)
    return {"items": out, "total": total}


def get_qa(user_id: int, qa_id: int) -> dict:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM qa_history WHERE id=? AND user_id=?", (qa_id, user_id)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="问答记录不存在")
    return {
        "id": row["id"], "kb_id": row["kb_id"], "query": row["query"],
        "answer": row["answer"], "top_k": row["top_k"], "threshold": row["threshold"],
        "model": row["model"], "created_at": row["created_at"],
        "rerank": int(row["rerank"] or 0),
        "rerank_model": row["rerank_model"] or "",
        "sources": json.loads(row["sources_json"]),
        "feedback": feedback_service.get_feedback(qa_id, user_id),
    }


def delete_qa(user_id: int, qa_id: int) -> None:
    with get_db() as conn:
        # 反馈不建外键指向 qa_history（表可能被 _drop_kb_fk 重建），在此显式清理
        conn.execute("DELETE FROM feedback WHERE qa_id=? AND user_id=?", (qa_id, user_id))
        cur = conn.execute("DELETE FROM qa_history WHERE id=? AND user_id=?", (qa_id, user_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="问答记录不存在")
