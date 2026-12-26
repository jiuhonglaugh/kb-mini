"""运维监控 / 索引新鲜度：索引状态、文档入库/失败、最久未更新知识库。"""
from __future__ import annotations

from ..database import get_db
from .common import _iso_utc, _parse_sql_dt, _scope_in, _utc_now


def freshness_stats(kb_ids: list[int] | None = None) -> dict:
    """索引状态、文档入库/失败情况、最近入库时间、最久未新增文档的知识库。

    kb_ids：仅统计这些知识库（调用方按当前空间与权限传入）；None 表示不限范围。
    """
    now_utc = _utc_now()
    kb_where, kb_args = _scope_in("id", kb_ids)
    doc_where, doc_args = _scope_in("kb_id", kb_ids)
    dkb_where, _ = _scope_in("d.kb_id", kb_ids)
    kkb_where, _ = _scope_in("k.id", kb_ids)
    with get_db() as conn:
        kb_rows = conn.execute(
            f"SELECT id, name, index_status, created_at FROM knowledge_bases WHERE {kb_where} ORDER BY id",
            kb_args,
        ).fetchall()
        index_counts = {"ready": 0, "reindex_required": 0, "reindexing": 0, "failed": 0}
        abnormal: list[dict] = []
        for k in kb_rows:
            stt = str(k["index_status"] or "ready")
            if stt in index_counts:
                index_counts[stt] += 1
            if stt != "ready":
                abnormal.append({"id": int(k["id"]), "name": k["name"], "index_status": stt})
        doc_status = {r["status"]: int(r["n"] or 0) for r in conn.execute(
            f"SELECT status, COUNT(*) AS n FROM documents WHERE {doc_where} GROUP BY status", doc_args
        ).fetchall()}
        docs_total = sum(doc_status.values())
        new_24h = int(conn.execute(
            f"SELECT COUNT(*) FROM documents WHERE {doc_where} AND created_at >= datetime('now','-1 day')",
            doc_args,
        ).fetchone()[0] or 0)
        new_7d = int(conn.execute(
            f"SELECT COUNT(*) FROM documents WHERE {doc_where} AND created_at >= datetime('now','-7 days')",
            doc_args,
        ).fetchone()[0] or 0)
        last_ingest = conn.execute(
            f"SELECT MAX(created_at) FROM documents WHERE {doc_where}", doc_args
        ).fetchone()[0] or ""
        failed_docs = conn.execute(
            f"""SELECT d.id, d.kb_id, d.filename, d.error, d.created_at, COALESCE(k.name,'') AS kb_name
               FROM documents d LEFT JOIN knowledge_bases k ON k.id = d.kb_id
               WHERE d.status='failed' AND {dkb_where} ORDER BY d.id DESC LIMIT 8""",
            doc_args,
        ).fetchall()
        oldest_pending = conn.execute(
            f"SELECT MIN(created_at) FROM documents WHERE status='pending' AND {doc_where}", doc_args
        ).fetchone()[0] or ""
        stale_rows = conn.execute(
            f"""SELECT k.id, k.name, MAX(d.created_at) AS last_doc_at
               FROM knowledge_bases k JOIN documents d ON d.kb_id = k.id
               WHERE {kkb_where}
               GROUP BY k.id, k.name ORDER BY last_doc_at ASC LIMIT 5""",
            kb_args,
        ).fetchall()
    stale_kbs: list[dict] = []
    for r in stale_rows:
        dt = _parse_sql_dt(r["last_doc_at"])
        days = int((now_utc - dt).total_seconds() // 86400) if dt else 0
        stale_kbs.append({
            "id": int(r["id"]), "name": r["name"],
            "last_doc_at": _iso_utc(r["last_doc_at"]), "days": max(0, days),
        })
    pending_oldest_minutes = 0
    pdt = _parse_sql_dt(oldest_pending)
    if pdt:
        pending_oldest_minutes = max(0, int((now_utc - pdt).total_seconds() // 60))
    return {
        "index": {
            "ready": index_counts["ready"],
            "reindex_required": index_counts["reindex_required"],
            "reindexing": index_counts["reindexing"],
            "failed": index_counts["failed"],
            "total": len(kb_rows),
        },
        "abnormal_kbs": abnormal,
        "docs": {
            "total": docs_total,
            "ready": int(doc_status.get("ready", 0)),
            "pending": int(doc_status.get("pending", 0)),
            "failed": int(doc_status.get("failed", 0)),
            "new_24h": new_24h,
            "new_7d": new_7d,
        },
        "failed_docs": [{
            "id": int(r["id"]),
            "kb_id": int(r["kb_id"] or 0),
            "kb_name": r["kb_name"] or "",
            "filename": r["filename"] or "",
            "error": (r["error"] or "")[:160],
            "created_at": _iso_utc(r["created_at"]),
        } for r in failed_docs],
        "pending_oldest_minutes": pending_oldest_minutes,
        "last_ingest_at": _iso_utc(last_ingest),
        "stale_kbs": stale_kbs,
    }
