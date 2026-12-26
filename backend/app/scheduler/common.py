"""统一调度器：常量、作业模型与共享队列状态。"""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

from ..config import DATA_DIR  # noqa: F401 - 供 backup 模块复用

TICK_SECONDS = max(1.0, float(os.environ.get("KB_SCHEDULER_TICK", "15") or 15))
MAX_WORKERS = min(8, max(1, int(os.environ.get("KB_SCHEDULER_WORKERS", "2") or 2)))
HISTORY_LIMIT = 200
APP_META_KEY = "scheduler_backup"
STATE_FILE = "scheduler_state.json"

KIND_LABELS = {
    "ingest": "上传入库",
    "import": "ZIP 导入",
    "reindex": "重建索引",
    "backup": "备份",
    "cleanup": "清理",
}


@dataclass
class Job:
    id: str
    kind: str
    title: str
    fn: Callable[[], Any]
    owner_id: int = 0
    trigger: str = "manual"
    task: Any = None
    status: str = "pending"  # pending / running / done / failed / cancelled
    created_at: str = ""
    started_at: str = ""
    finished_at: str = ""
    error: str = ""
    summary: str = ""

    def snapshot(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "kind_label": KIND_LABELS.get(self.kind, self.kind),
            "title": self.title,
            "owner_id": self.owner_id,
            "trigger": self.trigger,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
            "summary": self.summary,
            "task_id": getattr(self.task, "id", "") if self.task is not None else "",
        }


_lock = threading.RLock()
_cv = threading.Condition(_lock)
_pending: list[Job] = []
_jobs: dict[str, Job] = {}
_stop = threading.Event()
_thread: threading.Thread | None = None
_workers: list[threading.Thread] = []
_gen = 0
_last_cleanup_date = ""


def now() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec="seconds")


def _trim_locked() -> None:
    """历史超过上限时丢弃最老的已结束作业（不动排队/执行中的）。"""
    if len(_jobs) <= HISTORY_LIMIT:
        return
    for jid in list(_jobs.keys()):
        if len(_jobs) <= HISTORY_LIMIT:
            break
        j = _jobs[jid]
        if j.status in ("done", "failed", "cancelled"):
            _jobs.pop(jid, None)


def _finish(job: Job, status: str, *, summary: str = "", error: str = "") -> None:
    with _lock:
        job.status = status
        job.finished_at = now()
        if summary:
            job.summary = summary
        if error:
            job.error = error


def _brief(result: Any) -> str:
    if result is None:
        return ""
    if isinstance(result, str):
        return result[:160]
    if isinstance(result, dict):
        for k in ("summary", "message", "error", "detail"):
            v = result.get(k)
            if v:
                return str(v)[:160]
        data = result.get("data") if isinstance(result.get("data"), dict) else None
        if data:
            for k in ("run_id", "status", "error"):
                if data.get(k):
                    return str(data[k])[:160]
    return ""
