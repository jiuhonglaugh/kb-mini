"""统一调度器：状态视图（运行态、触发器与最近作业）。"""
from __future__ import annotations

from . import common as C
from .backup import backup_schedule_state
from .queue import is_running


def status() -> dict:
    from .. import cleanup

    with C._lock:
        pending = sum(1 for j in C._pending if j.status == "pending")
        running_n = sum(1 for j in C._jobs.values() if j.status == "running")
        recent = [j.snapshot() for j in list(C._jobs.values())[-30:]][::-1]

    triggers: list[dict] = []
    triggers.append({
        "kind": "metrics", "title": "每日指标快照",
        "enabled": True, "detail": "每天首次调度自动记录容量/用量快照（供容量趋势）",
    })
    try:
        ccfg = cleanup.get_config()
        triggers.append({
            "kind": "cleanup", "title": "每日自动清理",
            "enabled": bool(ccfg.get("enabled")),
            "time": str(ccfg.get("run_time") or "03:00"),
            "detail": f"保留 {ccfg.get('retention_days')} 天，每天 {ccfg.get('run_time')} 执行",
        })
    except Exception:  # noqa: BLE001
        pass
    bst = backup_schedule_state()
    try:
        from .. import backup_service

        cfg = backup_service.get_config()
        for r in cfg.get("remotes") or []:
            if not isinstance(r, dict):
                continue
            sch = r.get("schedule") or {}
            mode = str(sch.get("mode") or "once")
            if mode == "daily":
                detail = f"每天 {sch.get('time') or '03:00'}"
            elif mode == "interval":
                detail = f"每 {sch.get('interval_minutes') or 0} 分钟"
            else:
                detail = "仅手动"
            triggers.append({
                "kind": "backup", "title": f"定时备份：{r.get('name') or ''}",
                "enabled": bool(bst["enabled"]) and bool(r.get("enabled")) and mode != "once",
                "mode": mode, "time": str(sch.get("time") or ""),
                "interval_minutes": int(sch.get("interval_minutes") or 0),
                "detail": detail,
            })
    except Exception:  # noqa: BLE001
        pass

    return {
        "running": is_running(),
        "mode": "unified",
        "engine": "统一调度器（进程内队列）",
        "tick_seconds": C.TICK_SECONDS,
        "workers": C.MAX_WORKERS,
        "pending": pending,
        "running_jobs": running_n,
        "backup_schedule": bst,
        "triggers": triggers,
        "jobs": recent,
    }
