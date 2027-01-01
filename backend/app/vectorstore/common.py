"""向量 BLOB 编解码与切块向量载入（user_id 强制过滤）。"""
from __future__ import annotations

import sqlite3

import numpy as np

from ..database import get_db


def blob_to_vec(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)


def vec_to_blob(vec: np.ndarray) -> bytes:
    return np.asarray(vec, dtype=np.float32).tobytes()


def insert_chunks(
    conn: sqlite3.Connection,
    user_id: int,
    kb_id: int,
    doc_id: int,
    contents: list[str],
    vectors: np.ndarray,
    metas: list[dict] | None = None,
) -> None:
    metas = metas or [{} for _ in contents]
    for idx, (content, vec) in enumerate(zip(contents, vectors)):
        m = metas[idx] if idx < len(metas) else {}
        conn.execute(
            """INSERT INTO chunks(user_id, kb_id, doc_id, chunk_index, content, embedding,
                                  char_start, char_end, page, heading_path, img_key)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                user_id, kb_id, doc_id, idx, content, vec_to_blob(vec),
                int(m.get("char_start", -1)), int(m.get("char_end", -1)),
                int(m.get("page", 0)), str(m.get("heading_path", "") or ""),
                str(m.get("img_key", "") or ""),
            ),
        )


def load_kb_vectors(
    conn: sqlite3.Connection,
    user_id: int,
    kb_id: int | None,
    doc_query: str = "",
    kb_ids: list[int] | None = None,
    doc_ids: list[int] | None = None,
):
    """载入切块向量。user_id 强制过滤，杜绝越权。

    kb_ids: 指定知识库 id 列表（空列表=全部）；kb_id: 单库（兼容旧调用，MCP）。
    doc_query 非空时按文件名模糊过滤文档；doc_ids 非空时精确限定文档。
    """
    sql = """SELECT c.id, c.doc_id, c.chunk_index, c.content, c.embedding, d.filename,
                    c.char_start, c.char_end, c.page, c.heading_path, c.img_key,
                    kb.name AS kb_name, c.kb_id
             FROM chunks c JOIN documents d ON d.id = c.doc_id
             LEFT JOIN knowledge_bases kb ON kb.id = c.kb_id
             WHERE c.user_id = ? AND d.user_id = ?"""
    params: list = [user_id, user_id]
    # 各过滤条件同时生效（交集）：doc_ids 限定文档、kb_ids/kb_id 限定知识库。
    # 注意：不能因为 doc_ids 优先而跳过 kb 过滤——services 层会传入用户全部可见文档
    # 作为权限收敛，若跳过 kb 过滤会导致单库检索泄漏其它库的命中。
    if doc_ids:  # 精确文档列表
        marks = ",".join("?" for _ in doc_ids)
        sql += f" AND d.id IN ({marks})"
        params.extend(int(x) for x in doc_ids)
    if kb_ids is not None:
        if kb_ids:  # 非空列表才限定
            marks = ",".join("?" for _ in kb_ids)
            sql += f" AND c.kb_id IN ({marks})"
            params.extend(int(x) for x in kb_ids)
        # 空列表 = 全部，不加条件
    elif kb_id is not None:
        sql += " AND c.kb_id = ?"
        params.append(kb_id)
    if doc_query:
        sql += " AND d.filename LIKE ?"
        params.append(f"%{doc_query}%")
    rows = conn.execute(sql, params).fetchall()
    if not rows:
        return None
    return {
        "ids": [r["id"] for r in rows],
        "doc_ids": [r["doc_id"] for r in rows],
        "chunk_indexes": [r["chunk_index"] for r in rows],
        "contents": [r["content"] for r in rows],
        "filenames": [r["filename"] for r in rows],
        "kb_names": [r["kb_name"] or "" for r in rows],
        "char_starts": [r["char_start"] for r in rows],
        "char_ends": [r["char_end"] for r in rows],
        "pages": [r["page"] for r in rows],
        "heading_paths": [r["heading_path"] for r in rows],
        "img_keys": [r["img_key"] or "" for r in rows],
        "matrix": np.vstack([blob_to_vec(r["embedding"]) for r in rows]),
    }
