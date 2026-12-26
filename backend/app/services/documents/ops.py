"""文档服务 / 切块与删除：单切块编辑、评测用例文档引用检查、删除文档。"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from fastapi import HTTPException

from ... import embedding, permissions, vectorstore
from ...database import get_db
from ..common import _kb_embed_cfg
from ..kbs import check_kb_fingerprint
from .query import get_document


def edit_chunk(user_id: int, chunk_id: int, content: str) -> dict:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM chunks WHERE id=?", (chunk_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="切块不存在")
        kb = conn.execute("SELECT * FROM knowledge_bases WHERE id=?", (row["kb_id"],)).fetchone()
    permissions.require_doc_access(user_id, int(row["doc_id"]), "edit")
    check_kb_fingerprint(user_id, int(kb["id"]))
    ecfg, _prow = _kb_embed_cfg(row["user_id"], dict(kb))
    vec = embedding.embed_one(content, cfg=ecfg)
    with get_db() as conn:
        conn.execute(
            "UPDATE chunks SET content=?, embedding=? WHERE id=? AND user_id=?",
            (content, vectorstore.vec_to_blob(vec), chunk_id, row["user_id"]),
        )
    return {"id": chunk_id, "content": content}


def eval_case_doc_refs(doc_id: int) -> list[dict]:
    """返回把该文档作为期望文档（expected_docs）的评测用例 [{case_id, dataset_id}]。"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, dataset_id, expected_docs FROM eval_cases WHERE expected_docs LIKE ?",
            (f"%{int(doc_id)}%",),
        ).fetchall()
    out: list[dict] = []
    for r in rows:
        try:
            docs = json.loads(r["expected_docs"] or "[]")
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(docs, list):
            continue
        for d in docs:
            if isinstance(d, dict) and int(d.get("doc_id") or 0) == int(doc_id):
                out.append({"case_id": int(r["id"]), "dataset_id": int(r["dataset_id"])})
                break
    return out


def delete_document(user_id: int, doc_id: int, force: bool = False) -> None:
    doc = get_document(user_id, doc_id)
    permissions.require_doc_access(user_id, doc_id, "edit")
    if not force:
        refs = eval_case_doc_refs(doc_id)
        if refs:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"文档「{doc['filename']}」被 {len(refs)} 条评测用例作为期望文档引用"
                    f"（如用例 #{refs[0]['case_id']}），删除后这些用例的文档判据将失效。"
                    "建议改用「更新内容」替换为文档的新版本（文档 ID 不变，历史问答来源与评测用例继续有效）；"
                    "确需删除请再次确认。"
                ),
            )
    with get_db() as conn:
        conn.execute("DELETE FROM documents WHERE id=? AND user_id=?", (doc_id, doc["user_id"]))
        conn.execute("DELETE FROM chunks WHERE doc_id=? AND user_id=?", (doc_id, doc["user_id"]))
        _reset_empty_kb_embedding(conn, doc["user_id"], doc["kb_id"])
    if doc["file_path"]:
        shutil.rmtree(Path(doc["file_path"]).parent, ignore_errors=True)


def _reset_empty_kb_embedding(conn, user_id: int, kb_id: int) -> None:
    """删空知识库后清掉旧向量化快照，避免换过模型时残留指纹持续拦截新上传。"""
    left = conn.execute(
        "SELECT COUNT(*) FROM documents WHERE kb_id=? AND user_id=?", (kb_id, user_id)
    ).fetchone()[0]
    if left:
        return
    conn.execute("DELETE FROM chunks WHERE kb_id=? AND user_id=?", (kb_id, user_id))
    conn.execute(
        """UPDATE knowledge_bases
              SET embed_model='', embed_dim=0, embed_url='', index_status='ready'
            WHERE id=? AND user_id=?""",
        (kb_id, user_id),
    )
