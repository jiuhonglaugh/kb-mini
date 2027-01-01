"""文档服务 / 查询：列表、分页、详情与切块读取（均带 user_id 归属与权限校验）。"""
from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException

from ... import auth, permissions, token_scope
from ...config import UPLOAD_DIR
from ...database import get_db


def list_document_ids(user_id: int, kb_id: int) -> list[int]:
    """某知识库下全部文档 id（供 token 权限过滤内部使用，不直接对外）。"""
    owner = permissions.kb_owner_id(user_id, kb_id)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id FROM documents WHERE kb_id=? AND user_id=? ORDER BY id",
            (kb_id, owner),
        ).fetchall()
    return [int(r["id"]) for r in rows]


def list_documents(user_id: int, kb_id: int) -> list[dict]:
    acc = permissions.require_kb_access(user_id, kb_id, "search")
    if acc["level"] == "snippet":
        return []  # snippet 档不开放文档列表，仅检索命中片段
    owner = permissions.kb_owner_id(user_id, kb_id)
    # token 权限：限定可见文档；无权时返回空
    restricted, vis_ids = token_scope.scoped_doc_ids(user_id, list_document_ids(user_id, kb_id))
    if restricted and not vis_ids:
        return []
    with get_db() as conn:
        rows = conn.execute(
            """SELECT id, filename, status, error, chunk_count, chunker, created_at
               FROM documents WHERE kb_id=? AND user_id=? ORDER BY id DESC""",
            (kb_id, owner),
        ).fetchall()
    if restricted:
        vis = set(vis_ids or [])
        rows = [r for r in rows if r["id"] in vis]
    return [dict(r) for r in rows]


def list_documents_paged(
    user_id: int, kb_id: int, page: int, page_size: int,
    keyword: str | None = None, status: str | None = None,
) -> dict:
    """分页版文档列表，返回 {items, total}。

    keyword: 按文件名模糊匹配（不区分大小写）；
    status: ready / failed 精确过滤，传 pending 表示「处理中或失败」（非 ready）。
    """
    acc = permissions.require_kb_access(user_id, kb_id, "search")
    if acc["level"] == "snippet":
        return {"items": [], "total": 0}
    owner = permissions.kb_owner_id(user_id, kb_id)
    page = max(1, page)
    page_size = min(max(1, page_size), 200)
    offset = (page - 1) * page_size
    _, vis_ids = token_scope.scoped_doc_ids(user_id, list_document_ids(user_id, kb_id))
    vis = set(vis_ids or [])
    with get_db() as conn:
        rows = conn.execute(
            """SELECT id, filename, status, error, chunk_count, chunker, created_at
               FROM documents WHERE kb_id=? AND user_id=? ORDER BY id DESC""",
            (kb_id, owner),
        ).fetchall()
    rows = [r for r in rows if r["id"] in vis]
    kw = (keyword or "").strip().lower()
    if kw:
        rows = [r for r in rows if kw in str(r["filename"] or "").lower()]
    st = (status or "").strip().lower()
    if st == "pending":
        rows = [r for r in rows if (r["status"] or "") != "ready"]
    elif st:
        rows = [r for r in rows if (r["status"] or "").lower() == st]
    return {"items": [dict(r) for r in rows[offset:offset + page_size]], "total": len(rows)}


def get_document(user_id: int, doc_id: int) -> dict:
    """读取文档元信息（需要 read 权限）。无权按不存在处理并写 denied 审计。"""
    permissions.require_doc_access(user_id, doc_id, "read")
    with get_db() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    if row is None:
        auth.audit(
            user_id, token_scope.current_channel(), "access_denied",
            f"get_doc doc={doc_id}", status="denied",
        )
        raise HTTPException(status_code=404, detail="文档不存在")
    return dict(row)


def doc_image(user_id: int, doc_id: int, name: str) -> dict | None:
    """取 docx 内嵌图片原始字节（同 /api/documents/{id}/assets/{name}，先校验文档 read 权限）。

    返回 {"name","blob","content_type",...}；名字不在该文档图片清单里、源文件越界/不存在、
    非 docx/doc 一律返回 None（与网页图片接口的 404 语义一致）。
    """
    doc = get_document(user_id, doc_id)
    raw = doc.get("file_path") or ""
    try:
        fp = Path(raw).resolve()
        fp.relative_to(UPLOAD_DIR.resolve())  # 防路径穿越：图片只从上传目录里的源文档取
    except (OSError, ValueError):
        return None
    if not fp.is_file() or fp.suffix.lower() not in (".docx", ".doc"):
        return None
    from ...chunking.docx_media import find_image  # 延迟导入：只有 MCP 附图才需要 python-docx 解析

    return find_image(fp, name)


def get_chunks(user_id: int, doc_id: int) -> list[dict]:
    doc = get_document(user_id, doc_id)
    with get_db() as conn:
        rows = conn.execute(
            """SELECT id, chunk_index, content, char_start, char_end, page, heading_path
               FROM chunks WHERE doc_id=? AND user_id=? ORDER BY chunk_index""",
            (doc_id, doc["user_id"]),
        ).fetchall()
    return [dict(r) for r in rows]


def get_chunks_paged(user_id: int, doc_id: int, page: int, page_size: int) -> dict:
    """分页版切块列表，返回 {items, total, doc}。"""
    doc = get_document(user_id, doc_id)
    page = max(1, page)
    page_size = min(max(1, page_size), 200)
    offset = (page - 1) * page_size
    with get_db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) FROM chunks WHERE doc_id=? AND user_id=?", (doc_id, doc["user_id"])
        ).fetchone()[0]
        rows = conn.execute(
            """SELECT id, chunk_index, content, char_start, char_end, page, heading_path
               FROM chunks
               WHERE doc_id=? AND user_id=? ORDER BY chunk_index LIMIT ? OFFSET ?""",
            (doc_id, doc["user_id"], page_size, offset),
        ).fetchall()
    return {"items": [dict(r) for r in rows], "total": total, "doc": doc}
