"""轻量后台任务管理器：单进程内存态，owner_id 强制隔离。"""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone

from .model import Task

_tasks: dict[str, Task] = {}
_lock = threading.RLock()


def now() -> str:
    return datetime.now(tz=timezone.utc).isoformat(timespec="seconds")


def create_task(owner_id: int, total_files: int, kind: str = "ingest") -> Task:
    tid = uuid.uuid4().hex
    t = Task(
        id=tid, owner_id=owner_id, kind=kind, total_files=total_files,
        status="pending", created_at=now(), updated_at=now(),
    )
    with _lock:
        _tasks[tid] = t
    return t


def get_task(task_id: str, owner_id: int) -> Task | None:
    with _lock:
        t = _tasks.get(task_id)
    if t is None or t.owner_id != owner_id:
        return None
    return t


def update(task: Task, **kwargs) -> None:
    with _lock:
        for k, v in kwargs.items():
            if hasattr(task, k):
                setattr(task, k, v)
        task.updated_at = now()


def request_cancel(task_id: str, owner_id: int) -> bool:
    """请求中止任务：仅所有者、且任务仍在 pending/running 时可中止。

    返回 True 表示已置位；worker 会在下一个检查点 cooperative 退出并标记 cancelled。
    """
    with _lock:
        t = _tasks.get(task_id)
        if t is None or t.owner_id != owner_id:
            return False
        if t.status in ("pending", "running"):
            t.cancel_requested = True
            t.updated_at = now()
            return True
    return False


def is_cancelled(task: Task) -> bool:
    """worker 内部检查点：是否已请求中止。"""
    with _lock:
        return bool(task.cancel_requested)


def cleanup_done(max_age_seconds: int = 3600) -> None:
    """清理过期任务，避免内存无限增长（可选，由启动时后台线程调用）。"""
    import time

    cutoff = time.time() - max_age_seconds
    with _lock:
        for tid, t in list(_tasks.items()):
            if t.status in ("done", "failed"):
                try:
                    ts = datetime.fromisoformat(t.updated_at).timestamp()
                    if ts < cutoff:
                        _tasks.pop(tid, None)
                except Exception:  # noqa: BLE001
                    pass
