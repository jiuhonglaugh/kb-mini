"""统一调度器：生命周期、作业提交/查询与工作线程。"""
from __future__ import annotations

import threading
import uuid
from typing import Any, Callable

from . import common as C
from .common import Job


def is_running() -> bool:
    with C._lock:
        return bool(C._thread is not None and C._thread.is_alive())


def start() -> bool:
    """启动调度线程与工作线程（幂等）。返回 True 表示本次真正启动。"""
    from .loop import _loop

    with C._cv:
        if C._thread is not None and C._thread.is_alive():
            return False
        C._gen += 1
        gen = C._gen
        C._stop.clear()
        C._workers = []
        C._thread = threading.Thread(target=_loop, args=(gen,), name="kb-scheduler", daemon=True)
        C._thread.start()
        for i in range(C.MAX_WORKERS):
            w = threading.Thread(target=_worker, args=(gen,), name=f"kb-worker-{i + 1}", daemon=True)
            C._workers.append(w)
            w.start()
        C._cv.notify_all()
        return True


def stop() -> None:
    """停止调度循环：调度线程立即退出，工作线程做完当前作业后退出。"""
    with C._cv:
        C._stop.set()
        C._cv.notify_all()
    C._thread = None


def submit(kind: str, fn: Callable[[], Any], *, title: str = "", owner_id: int = 0,
           trigger: str = "manual", task: Any = None) -> Job:
    """提交一个作业到统一队列。调度器未启动时自动启动。"""
    if not is_running():
        start()
    with C._cv:
        job = Job(
            id=uuid.uuid4().hex[:12], kind=kind, title=title or C.KIND_LABELS.get(kind, kind),
            fn=fn, owner_id=owner_id, trigger=trigger, task=task, created_at=C.now(),
        )
        C._jobs[job.id] = job
        C._pending.append(job)
        C._trim_locked()
        C._cv.notify_all()
    return job


def get_job(job_id: str) -> Job | None:
    with C._lock:
        return C._jobs.get(job_id)


def list_jobs(limit: int = 50) -> list[dict]:
    with C._lock:
        items = list(C._jobs.values())
    return [j.snapshot() for j in items[-limit:]][::-1]


def cancel_queued_for_task(task_id: str, owner_id: int) -> bool:
    """任务在队列中尚未开始 → 直接标取消；正在执行 → 转交 tasks.request_cancel。"""
    from .. import tasks as taskmod

    with C._lock:
        for job in C._jobs.values():
            if job.task is None or getattr(job.task, "id", "") != task_id:
                continue
            if job.owner_id != owner_id:
                return False
            if job.status == "pending":
                job.status = "cancelled"
                job.finished_at = C.now()
                job.summary = "排队中取消"
                taskmod.update(job.task, status="cancelled", cancel_requested=False,
                               current_file="", message="已停止")
                return True
            if job.status == "running":
                return taskmod.request_cancel(task_id, owner_id)
    return False


def _worker(gen: int) -> None:
    from .. import tasks as taskmod

    while True:
        with C._cv:
            while gen == C._gen and not C._stop.is_set() and not C._pending:
                C._cv.wait(timeout=1.0)
            if gen != C._gen or C._stop.is_set():
                return
            job = C._pending.pop(0)
            if job.status == "cancelled":
                continue
            job.status = "running"
            job.started_at = C.now()
        try:
            if job.task is not None and taskmod.is_cancelled(job.task):
                taskmod.update(job.task, status="cancelled", cancel_requested=False,
                               current_file="", message="已停止")
                C._finish(job, "cancelled", summary="排队中取消")
                continue
            result = job.fn()
            C._finish(job, "done", summary=C._brief(result))
        except Exception as e:  # noqa: BLE001
            msg = f"{e.__class__.__name__}: {str(e)[:200]}"
            print(f"[scheduler] 作业失败 {job.kind}「{job.title}」-> {msg}")
            C._finish(job, "failed", error=msg)
            if job.task is not None:
                try:
                    if getattr(job.task, "status", "") in ("pending", "running"):
                        taskmod.update(job.task, status="failed", message=f"任务失败：{str(e)[:200]}")
                except Exception:  # noqa: BLE001
                    pass
