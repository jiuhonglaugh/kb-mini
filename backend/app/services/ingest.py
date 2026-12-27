"""业务服务层 / 批量入库：网页与 MCP 共用，所有查询强制带 user_id，杜绝越权。"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path

import numpy as np
from fastapi import HTTPException

from .. import auth, chunkers, chunking, embedding, feedback_service, permissions, profiles, sandbox_config, settings_store, token_scope, vectorstore
from .. import rerank as rerank_lib
from ..config import UPLOAD_DIR, settings
from ..database import get_db

from .kbs import get_kb
from .documents import _index_document, add_document, find_document_by_name


# ==================== 批量重建（后台任务）====================
def batch_reindex(task, docs: list[dict], remove_blank_lines: bool = False,
                  method_id_override: str | None = None,
                  method_map_override: dict | None = None,
                  parse_map_override: dict | None = None) -> None:
    """后台线程：逐份重建索引并更新进度。docs: [{id, file_path, kb_id, filename}, ...]"""
    from .. import tasks as taskmod

    # 预置每个文档进度为 0，前端可立即渲染逐文件进度条
    with taskmod._lock:
        task.file_progresses = {str(d["id"]): 0.0 for d in docs}
    taskmod.update(task, status="running")
    results = []
    cancelled = False
    for idx, d in enumerate(docs):
        if taskmod.is_cancelled(task):
            cancelled = True
            break
        doc_key = str(d["id"])
        taskmod.update(
            task,
            current_file=d.get("filename", ""),
            file_progress=0.0,
            message=f"正在重建第 {idx + 1}/{len(docs)} 份：{d.get('filename', '')}",
        )
        kb = get_kb(task.owner_id, d["kb_id"])
        try:
            def cb(done, total, _key=doc_key):
                val = (done / total) if total else 1.0
                # 每个文档各自的进度（按 id 记录，供前端逐文件进度条）
                with taskmod._lock:
                    task.file_progresses[_key] = val
                    task.updated_at = taskmod.now()
                taskmod.update(task, file_progress=val)

            _index_document(
                task.owner_id, d["kb_id"], d["id"], d["file_path"], kb,
                progress_cb=cb, remove_blank_lines=remove_blank_lines,
                method_id_override=method_id_override,
                method_map_override=method_map_override,
                parse_map_override=parse_map_override,
                stop_check=lambda: taskmod.is_cancelled(task),
            )
            with taskmod._lock:
                task.file_progresses[doc_key] = 1.0
            results.append({"id": d["id"], "filename": d.get("filename", ""), "status": "ok"})
        except (embedding.EmbeddingCancelled, taskmod.TaskCancelled):
            cancelled = True
            break
        except Exception as e:  # noqa: BLE001
            with taskmod._lock:
                task.file_progresses[doc_key] = 1.0
            results.append({"id": d["id"], "filename": d.get("filename", ""), "status": "failed", "error": str(e)[:200]})
        taskmod.update(task, done_files=idx + 1, file_progress=1.0, results=results)
    ok = sum(1 for r in results if r["status"] == "ok")
    failed = len(docs) - ok
    if cancelled:
        taskmod.update(
            task, status="cancelled", current_file="", cancel_requested=False, results=results,
            message=f"已停止：完成 {ok}/{len(docs)} 份",
        )
    elif ok == 0 and docs:
        first_err = next((r.get("error", "") for r in results if r.get("error")), "")
        taskmod.update(
            task, status="failed", current_file="", results=results,
            message=f"重建失败：成功 0/{len(docs)} 份" + (f"（{first_err}）" if first_err else ""),
        )
    else:
        taskmod.update(
            task, status="done", current_file="", results=results,
            message=f"重建完成：成功 {ok}/{len(docs)} 份" + (f"，失败 {failed} 份" if failed else ""),
        )


# ==================== 批量入库（后台任务）====================
def batch_ingest(task, kb_id: int, files: list[tuple[str, bytes]], remove_blank_lines: bool = False,
                 method_id_override: str | None = None, overwrite: bool = False) -> None:
    """在后台线程里逐个文件入库，并实时更新任务进度。

    files: [(filename, content_bytes), ...]
    overwrite: True 时同名文档覆盖更新原文档内容（保留 doc_id）；False 时同名按失败跳过。
    """
    from .. import tasks as taskmod

    taskmod.update(task, status="running")
    results = []
    cancelled = False
    for idx, (filename, content) in enumerate(files):
        if taskmod.is_cancelled(task):
            cancelled = True
            break
        # 后台线程可能继承了请求级权限缓存；新文档入库后必须重算可见文档集合，
        # 否则 add_document 末尾的 get_document 会命中旧缓存误报 404。
        permissions.clear_cache()
        taskmod.update(
            task,
            current_file=filename,
            file_progress=0.0,
            message=f"正在处理第 {idx + 1}/{len(files)} 个文件：{filename}",
        )

        def cb(done, total, _idx=idx):
            taskmod.update(task, file_progress=(done / total) if total else 1.0)

        try:
            was_update = bool(overwrite and find_document_by_name(task.owner_id, kb_id, filename))
            doc = add_document(
                task.owner_id, kb_id, filename, content, progress_cb=cb,
                remove_blank_lines=remove_blank_lines, method_id_override=method_id_override,
                stop_check=lambda: taskmod.is_cancelled(task), overwrite=overwrite,
            )
            results.append({
                "filename": filename, "status": "ok", "doc_id": doc["id"],
                **({"updated": True} if was_update else {}),
            })
        except (embedding.EmbeddingCancelled, taskmod.TaskCancelled):
            cancelled = True
            break
        except Exception as e:  # noqa: BLE001
            results.append({"filename": filename, "status": "failed", "error": str(e)[:200]})
        taskmod.update(task, done_files=idx + 1, file_progress=1.0, results=results)
    ok = sum(1 for r in results if r["status"] == "ok")
    failed = len(files) - ok
    if cancelled:
        taskmod.update(
            task, status="cancelled", current_file="", cancel_requested=False, results=results,
            message=f"已停止：完成 {ok}/{len(files)} 个文件",
        )
    elif ok == 0 and files:
        first_err = next((r.get("error", "") for r in results if r.get("error")), "")
        taskmod.update(
            task,
            status="failed",
            message=f"上传失败：成功 0/{len(files)} 个文件" + (f"（{first_err}）" if first_err else ""),
            current_file="",
            results=results,
        )
    else:
        updated = sum(1 for r in results if r.get("updated"))
        note = f"（其中覆盖更新 {updated} 个同名文档）" if updated else ""
        taskmod.update(
            task,
            status="done",
            message=f"完成：成功 {ok}/{len(files)} 个文件{note}" + (f"，失败 {failed} 个" if failed else ""),
            current_file="",
            results=results,
        )


# ==================== 测试历史详情 / 删除 ====================
def get_test(user_id: int, test_id: int) -> dict:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM retrieval_tests WHERE id=? AND user_id=?", (test_id, user_id)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="测试记录不存在")
    return {
        "id": row["id"],
        "kb_id": row["kb_id"],
        "query": row["query"],
        "top_k": row["top_k"],
        "threshold": row["threshold"],
        "hybrid": bool(row["hybrid"]),
        "created_at": row["created_at"],
        "rerank": int(row["rerank"] or 0),
        "rerank_model": row["rerank_model"] or "",
        "results": json.loads(row["results_json"]),
    }


def delete_test(user_id: int, test_id: int) -> None:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM retrieval_tests WHERE id=? AND user_id=?", (test_id, user_id)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="测试记录不存在")
