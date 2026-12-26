"""运维页系统级信息块：调度器 / 备份 / 存储（仅系统管理员调用）。"""
from __future__ import annotations

from datetime import datetime

from ... import backup_service, monitoring, scheduler
from .common import _within


def build_scheduler_block(since_24h: datetime) -> dict:
    """1) 统一调度器：进行中/排队、定时项、最近作业、近 24h 失败数。"""
    st = scheduler.status()
    jobs = st.get("jobs") or []
    failed_jobs = [j for j in jobs if j.get("status") == "failed"]
    failed_24h = sum(
        1 for j in failed_jobs
        if _within(j.get("finished_at") or j.get("started_at") or j.get("created_at") or "", since_24h)
    )
    done_24h = sum(
        1 for j in jobs
        if j.get("status") == "done"
        and _within(j.get("finished_at") or j.get("started_at") or j.get("created_at") or "", since_24h)
    )
    return {
        "running": st.get("running"),
        "engine": st.get("engine", ""),
        "workers": st.get("workers"),
        "tick_seconds": st.get("tick_seconds"),
        "pending": st.get("pending", 0),
        "running_jobs": st.get("running_jobs", 0),
        "backup_enabled": bool((st.get("backup_schedule") or {}).get("enabled")),
        "triggers": st.get("triggers") or [],
        "jobs": jobs[:12],
        "failed_24h": failed_24h,
        "done_24h": done_24h,
    }


def build_backup_block(since_7d: datetime) -> dict:
    """2) 备份：最近一次任务 / 最近一次成功 / 近 7 天失败数 / 最近 8 条摘要。"""
    runs = backup_service.recent_runs(30)
    last_run = runs[0] if runs else None
    last_success = next((r for r in runs if r.get("status") == "ok"), None)
    failed_7d = sum(
        1 for r in runs
        if r.get("status") != "ok"
        and _within(r.get("finished_at") or r.get("created_at") or "", since_7d)
    )
    return {
        "last_run": last_run,
        "last_success": last_success,
        "failed_7d": failed_7d,
        "runs": runs[:8],
    }


def build_storage_block() -> dict:
    """3) 存储与磁盘（实时采集）+ 近 14 天容量快照（打开页面时刷新今日数据点）。"""
    storage = monitoring.collect_storage()
    try:
        monitoring.ensure_snapshot(refresh=True, storage=storage)
    except Exception:  # noqa: BLE001 - 快照写入失败不影响实时数据
        pass
    storage["history"] = monitoring.storage_history(14)
    return storage
