"""文档服务 / 写入：新增文档（落盘 + 去重 + 索引）与覆盖更新内容（保留 doc_id、失败回滚）。"""
from __future__ import annotations

import hashlib
import shutil
import uuid
from pathlib import Path

from fastapi import HTTPException

from ... import auth, embedding, permissions, token_scope
from ...config import UPLOAD_DIR
from ...database import get_db
from ..common import validate_upload
from ..kbs import check_kb_fingerprint, get_kb
from .indexing import _index_document
from .query import get_document


def _same_name_doc(owner: int, kb_id: int, filename: str):
    """同一知识库内按展示文件名精确匹配已有文档（同名只认一条，历史脏数据取最早那条）。"""
    with get_db() as conn:
        return conn.execute(
            "SELECT id, filename, file_hash, status FROM documents "
            "WHERE kb_id=? AND user_id=? AND filename=? ORDER BY id LIMIT 1",
            (kb_id, owner, filename),
        ).fetchone()


def find_document_by_name(user_id: int, kb_id: int, filename: str) -> dict | None:
    """按文件名查询目标知识库里是否已有同名文档（供上传前同名检测 / 覆盖更新判断）。"""
    owner = permissions.kb_owner_id(user_id, kb_id)
    row = _same_name_doc(owner, kb_id, filename)
    if row is None:
        return None
    with get_db() as conn:
        full = conn.execute(
            "SELECT id, filename, status, chunk_count FROM documents WHERE id=?",
            (row["id"],),
        ).fetchone()
    return dict(full) if full else None


def find_name_conflicts(user_id: int, kb_id: int, names: list[str]) -> list[dict]:
    """批量检测同名文档：返回与知识库已有文档重名的清单 [{filename, doc_id, chunk_count}]。"""
    permissions.require_kb_access(user_id, kb_id, "edit")
    owner = permissions.kb_owner_id(user_id, kb_id)
    conflicts, seen = [], set()
    for name in names:
        name = (name or "").strip()
        if not name or name in seen:
            continue
        seen.add(name)
        row = _same_name_doc(owner, kb_id, name)
        if row is not None:
            with get_db() as conn:
                cnt = conn.execute(
                    "SELECT chunk_count, status FROM documents WHERE id=?", (row["id"],)
                ).fetchone()
            conflicts.append({
                "filename": name, "doc_id": int(row["id"]),
                "chunk_count": int(cnt["chunk_count"] if cnt else 0),
                "status": str(cnt["status"] if cnt else ""),
            })
    return conflicts


def add_document(
    user_id: int, kb_id: int, filename: str, content_bytes: bytes,
    progress_cb=None, remove_blank_lines: bool = False,
    method_id_override: str | None = None,
    method_map_override: dict | None = None,
    stop_check=None,
    overwrite: bool = False,
) -> dict:
    """新增文档（落盘 + 去重 + 索引）。

    overwrite=False：同一知识库内按内容 hash 与文件名双重去重，重名 / 重复内容直接 409；
    overwrite=True：遇到同名文档时改为覆盖更新原文档内容（保留 doc_id，等同「更新内容」）。
    """
    kb = get_kb(user_id, kb_id)
    permissions.require_kb_access(user_id, kb_id, "edit")
    check_kb_fingerprint(user_id, kb_id)
    owner = int(kb["user_id"])  # 团队库的数据归属统一记为库创建者
    # 不支持的文档类型在这里拦下（旧版 .doc、xlsx、zip 等），不要等入库后才发现没解析出内容
    bad_type = validate_upload(filename, content_bytes)
    if bad_type:
        raise HTTPException(status_code=400, detail=bad_type)

    file_hash = hashlib.md5(content_bytes).hexdigest()
    # 同一知识库内按文件名 + 内容 hash 去重（同名文档不允许并存）
    with get_db() as conn:
        same = conn.execute(
            "SELECT id, filename, file_hash, status FROM documents "
            "WHERE kb_id=? AND user_id=? AND filename=? ORDER BY id LIMIT 1",
            (kb_id, owner, filename),
        ).fetchone()
        dup = conn.execute(
            "SELECT id, filename FROM documents WHERE kb_id=? AND user_id=? AND file_hash=?",
            (kb_id, owner, file_hash),
        ).fetchone()
    if same is not None:
        if not overwrite:
            if same["file_hash"] == file_hash:
                raise HTTPException(
                    status_code=409,
                    detail="该文档已存在（内容相同），无需重复上传；如需替换原文档请使用文档行的「更新内容」",
                )
            raise HTTPException(
                status_code=409,
                detail=f"知识库内已存在同名文档「{filename}」，不能重复上传；如需替换请使用该文档行的「更新内容」，或先删除原文档后再上传",
            )
        if same["file_hash"] == file_hash:
            # 幂等：内容与同名原文档完全一致，直接返回原文档，不重建索引
            return get_document(user_id, int(same["id"]))
        return replace_document_content(
            user_id, int(same["id"]), filename, content_bytes,
            remove_blank_lines=remove_blank_lines,
        )
    if dup is not None:
        raise HTTPException(
            status_code=409,
            detail="该文档已存在（内容相同），无需重复上传；如需替换原文档请使用文档行的「更新内容」",
        )
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO documents(user_id, kb_id, filename, file_path, file_hash, status)
               VALUES(?,?,?,?,?,'pending')""",
            (owner, kb_id, filename, "", file_hash),
        )
        doc_id = cur.lastrowid

    # 落盘
    doc_dir = UPLOAD_DIR / str(owner) / str(kb_id) / str(doc_id)
    doc_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(filename).name
    file_path = doc_dir / safe_name
    file_path.write_bytes(content_bytes)

    try:
        _index_document(owner, kb_id, doc_id, str(file_path), kb, progress_cb=progress_cb,
                        remove_blank_lines=remove_blank_lines, method_id_override=method_id_override,
                        method_map_override=method_map_override, stop_check=stop_check)
    except embedding.EmbeddingCancelled:
        # 用户中止：清理未完成文档（删除记录与落盘文件），避免留下 failed 垃圾
        # 注意 pending 文档 DB 里 file_path 为空，需按已知 doc_dir 直接删目录
        with get_db() as conn:
            conn.execute("DELETE FROM documents WHERE id=? AND user_id=?", (doc_id, owner))
            conn.execute("DELETE FROM chunks WHERE doc_id=? AND user_id=?", (doc_id, owner))
        shutil.rmtree(doc_dir, ignore_errors=True)
        raise
    except Exception as e:  # noqa: BLE001
        with get_db() as conn:
            conn.execute(
                "UPDATE documents SET status='failed', error=? WHERE id=? AND user_id=?",
                (str(e)[:500], doc_id, owner),
            )
        raise HTTPException(status_code=500, detail=f"文档处理失败: {e}")
    return get_document(user_id, doc_id)


def replace_document_content(
    user_id: int, doc_id: int, filename: str, content_bytes: bytes,
    remove_blank_lines: bool = False,
) -> dict:
    """覆盖更新文档内容（保留 doc_id）：替换源文件并重建切块与向量。

    - doc_id 不变：历史问答的来源定位、评测用例的期望文档、反馈 / 审计快照全部继续有效；
    - 同库内容 hash 去重（排除自身）；与当前版本完全相同则 400；
    - 解析 / 向量化失败时回滚文件与元数据，旧切块与索引保持不变（_index_document 在向量化成功后才删除旧 chunks）。
    """
    doc = get_document(user_id, doc_id)
    permissions.require_doc_access(user_id, doc_id, "edit")
    # 更新内容同样校验类型：传新文件时换了个不支持的后缀也要拦住
    bad_type = validate_upload(filename or doc["filename"], content_bytes)
    if bad_type:
        raise HTTPException(status_code=400, detail=bad_type)
    kb_id = int(doc["kb_id"])
    owner = int(doc["user_id"])
    if str(doc["status"]) not in ("ready", "failed"):
        raise HTTPException(status_code=400, detail="文档正在处理中，请稍后再更新内容")
    kb = get_kb(user_id, kb_id)
    # 更换向量化接口后必须先全库重建，不能只把这一篇按新模型更新（否则库内向量空间混杂）
    check_kb_fingerprint(user_id, kb_id)
    file_hash = hashlib.md5(content_bytes).hexdigest()
    if file_hash == (doc["file_hash"] or ""):
        raise HTTPException(status_code=400, detail="新文件与当前内容完全相同，无需更新")
    with get_db() as conn:
        dup = conn.execute(
            "SELECT id, filename FROM documents WHERE kb_id=? AND user_id=? AND file_hash=? AND id<>?",
            (kb_id, owner, file_hash, doc_id),
        ).fetchone()
    if dup is not None:
        raise HTTPException(status_code=409, detail=f"知识库内已有内容相同的文档「{dup['filename']}」")
    # 展示名保留目录层级（ZIP 导入文档如「产品/手册.md」）；磁盘文件只取末级文件名
    display_name = (filename or "").strip() or doc["filename"]
    disk_name = Path(display_name).name or display_name
    if display_name != doc["filename"]:
        with get_db() as conn:
            clash = conn.execute(
                "SELECT id FROM documents WHERE kb_id=? AND user_id=? AND filename=? AND id<>? LIMIT 1",
                (kb_id, owner, display_name, doc_id),
            ).fetchone()
        if clash is not None:
            raise HTTPException(
                status_code=409,
                detail=f"知识库内已存在同名文档「{display_name}」，请更换文件名或先删除原文档后再更新",
            )
    doc_dir = UPLOAD_DIR / str(owner) / str(kb_id) / str(doc_id)
    doc_dir.mkdir(parents=True, exist_ok=True)
    new_path = doc_dir / disk_name
    old_path = Path(doc["file_path"]) if doc["file_path"] else None
    # 同路径覆盖前把旧文件挪到备份名；若新文件名不同，旧文件也先改名腾位（避免同名文件被覆盖）
    backup = None
    if new_path.exists():
        backup = new_path.with_name(f".{disk_name}.bak-{uuid.uuid4().hex[:8]}")
        try:
            new_path.replace(backup)
        except OSError:
            backup = None
    try:
        new_path.write_bytes(content_bytes)
    except OSError as e:
        if backup is not None:
            try:
                backup.replace(new_path)
            except OSError:
                pass
        raise HTTPException(status_code=500, detail=f"文件写入失败：{e}")
    old_meta = (doc["filename"], doc["file_hash"], doc["file_path"], doc["status"], doc["error"])
    with get_db() as conn:
        conn.execute(
            "UPDATE documents SET filename=?, file_hash=?, status='pending', error='' WHERE id=? AND user_id=?",
            (display_name, file_hash, doc_id, owner),
        )
    try:
        _index_document(owner, kb_id, doc_id, str(new_path), kb, remove_blank_lines=remove_blank_lines)
    except Exception as e:  # noqa: BLE001
        with get_db() as conn:
            conn.execute(
                "UPDATE documents SET filename=?, file_hash=?, file_path=?, status=?, error=? WHERE id=? AND user_id=?",
                (*old_meta, doc_id, owner),
            )
        if backup is not None:
            try:
                backup.replace(new_path)
            except OSError:
                pass
        elif old_path is not None and old_path != new_path:
            try:
                new_path.unlink()
            except OSError:
                pass
        raise HTTPException(status_code=400, detail=f"更新失败，已保留原文档内容：{e}")
    # 成功：清理备份与旧文件（改名时）
    if backup is not None:
        try:
            backup.unlink()
        except OSError:
            pass
    if old_path is not None and old_path != new_path:
        try:
            old_path.unlink()
        except OSError:
            pass
    auth.audit(
        user_id, token_scope.current_channel(), "doc_update",
        f"doc={doc_id} kb={kb_id} {(doc['file_hash'] or '')[:8]}->{file_hash[:8]} size={len(content_bytes)}",
        kb_id=kb_id, resource_type="doc", resource_id=doc_id,
    )
    return get_document(user_id, doc_id)
