"""文档服务 / 重建索引：同步重建、后台任务进度回填、异步提交。"""
from __future__ import annotations

from fastapi import HTTPException

from ... import embedding, permissions
from ..kbs import get_kb
from .indexing import _index_document
from .query import get_document


def reindex_document(user_id: int, doc_id: int, remove_blank_lines: bool = False,
                     method_id_override: str | None = None,
                     method_map_override: dict | None = None,
                     parse_map_override: dict | None = None) -> dict:
    doc = get_document(user_id, doc_id)
    permissions.require_doc_access(user_id, doc_id, "edit")
    if doc["status"] != "ready" or not doc["file_path"]:
        raise HTTPException(status_code=400, detail="文档不可用，无法重建索引")
    kb = get_kb(user_id, doc["kb_id"])
    _index_document(doc["user_id"], doc["kb_id"], doc_id, doc["file_path"], kb,
                    remove_blank_lines=remove_blank_lines, method_id_override=method_id_override,
                    method_map_override=method_map_override, parse_map_override=parse_map_override)
    return get_document(user_id, doc_id)


def _reindex_worker(task, doc_id: int, file_path: str, kb: dict, remove_blank_lines: bool = False,
                    method_id_override: str | None = None,
                    method_map_override: dict | None = None,
                    parse_map_override: dict | None = None) -> None:
    """后台重建线程：把向量化进度回填到 task。"""
    from ... import tasks as taskmod

    taskmod.update(task, status="running", current_file=kb.get("name", "") or "重建索引")
    if taskmod.is_cancelled(task):
        taskmod.update(task, status="cancelled", cancel_requested=False, current_file="", message="已停止")
        return
    try:
        def cb(done, total):
            taskmod.update(task, file_progress=(done / total) if total else 1.0)

        _index_document(task.owner_id, kb["id"], doc_id, file_path, kb, progress_cb=cb,
                        remove_blank_lines=remove_blank_lines, method_id_override=method_id_override,
                        method_map_override=method_map_override, parse_map_override=parse_map_override,
                        stop_check=lambda: taskmod.is_cancelled(task))
    except (embedding.EmbeddingCancelled, taskmod.TaskCancelled):
        taskmod.update(task, status="cancelled", cancel_requested=False, current_file="", message="已停止")
        return
    except Exception as e:  # noqa: BLE001
        taskmod.update(task, status="failed", message=f"重建失败：{str(e)[:200]}")
        return
    taskmod.update(
        task,
        status="done", file_progress=1.0, done_files=1,
        current_file="", message="重建完成",
    )


def reindex_document_async(user_id: int, doc_id: int, remove_blank_lines: bool = False,
                           method_id_override: str | None = None,
                           method_map_override: dict | None = None,
                           parse_map_override: dict | None = None):
    """异步重建，返回任务对象供前端轮询进度。"""
    from ... import tasks as taskmod

    doc = get_document(user_id, doc_id)
    permissions.require_doc_access(user_id, doc_id, "edit")
    if doc["status"] != "ready" or not doc["file_path"]:
        raise HTTPException(status_code=400, detail="文档不可用，无法重建索引")
    kb = get_kb(user_id, doc["kb_id"])
    # 注意：换接口导致指纹变化时，重建正是修复手段，此处不再做指纹拦截
    task = taskmod.create_task(doc["user_id"], total_files=1, kind="reindex")
    from ... import scheduler

    scheduler.submit(
        "reindex",
        lambda: _reindex_worker(task, doc_id, doc["file_path"], kb, remove_blank_lines,
                                method_id_override, method_map_override, parse_map_override),
        title=f"重建索引：{doc.get('filename', '')}",
        owner_id=doc["user_id"], task=task,
    )
    return task
