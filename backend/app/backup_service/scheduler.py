"""定时备份托管：旧版独立守护进程兼容清理与统一调度器状态/开关桥接。"""
from __future__ import annotations

import subprocess

from .common import CONFIG_PATH, SCHED_PID_FILE, Config
from .settings import get_config


def _read_sched_pid() -> int | None:
    """读取定时守护进程 PID 文件。"""
    try:
        return int(SCHED_PID_FILE.read_text(encoding="utf-8").strip())
    except (FileNotFoundError, ValueError):
        return None


def _pid_alive(pid: int) -> bool:
    """判断 PID 对应的进程是否还活着（不依赖 wmic）。"""
    import os
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
            return str(pid) in out
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def legacy_scheduler_status() -> dict:
    """旧版独立守护进程（backup.cli schedule）的状态，仅用于兼容提示与接管清理。"""
    pid = _read_sched_pid()
    if pid and _pid_alive(pid):
        return {"running": True, "pid": pid}
    if pid is not None:
        SCHED_PID_FILE.unlink(missing_ok=True)
    return {"running": False, "pid": None}


def _stop_legacy_daemon() -> list[int]:
    """停掉仍在运行的旧版独立守护进程（若存在）。"""
    import os
    killed: list[int] = []
    legacy = legacy_scheduler_status()
    pid = legacy.get("pid")
    if legacy.get("running") and pid:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        else:
            try:
                os.kill(int(pid), 9)
            except ProcessLookupError:
                pass
        killed.append(int(pid))
    SCHED_PID_FILE.unlink(missing_ok=True)
    return killed


def scheduler_status() -> dict:
    """定时备份状态：已并入进程内统一调度器（scheduler.py），不再另起守护进程。"""
    from .. import scheduler

    st = scheduler.status()
    enabled = bool(st["backup_schedule"]["enabled"])
    jobs = [j for j in st.get("jobs", []) if j.get("kind") in ("backup", "cleanup")][:10]
    return {
        "running": enabled,
        "enabled": enabled,
        "enabled_at": st["backup_schedule"].get("enabled_at", ""),
        "mode": "unified",
        "engine": st["engine"],
        "pending": st["pending"],
        "running_jobs": st["running_jobs"],
        "legacy_daemon": legacy_scheduler_status(),
        "jobs": jobs,
        "triggers": [t for t in st.get("triggers", []) if t.get("kind") == "backup"]
                    + [t for t in st.get("triggers", []) if t.get("kind") == "cleanup"],
    }


def start_scheduler() -> dict:
    """启用定时备份：交给统一调度器托管（会先接管并停掉旧的独立守护进程）。"""
    from .. import scheduler

    killed = _stop_legacy_daemon()
    st = scheduler.set_backup_schedule_enabled(True, run_start=True)
    return {"ok": True, "mode": "unified", "pid": None, "enabled": st["enabled"],
            "legacy_killed": killed, "run_on_start_jobs": st.get("run_on_start_jobs", [])}


def stop_scheduler() -> dict:
    """停用定时备份（同时清理旧版守护进程，若有）。"""
    from .. import scheduler

    killed = _stop_legacy_daemon()
    scheduler.set_backup_schedule_enabled(False, run_start=False)
    return {"ok": True, "mode": "unified", "killed": killed}


def recent_runs(limit: int = 8) -> list[dict]:
    """最近备份任务摘要（进程内直读 backup_root/manifests，不启 CLI 子进程，供概览监控用）。"""
    try:
        from backup import core

        cfg = Config.from_dict(get_config(), CONFIG_PATH)
        runs = core.list_runs(cfg)[: max(1, int(limit))]
    except Exception:  # noqa: BLE001
        return []
    out: list[dict] = []
    for r in runs:
        if not isinstance(r, dict):
            continue
        targets = [t for t in (r.get("targets") or []) if isinstance(t, dict)]
        size = sum(int(t.get("size") or 0) for t in targets)
        err = str(r.get("error") or "")
        if not err:
            err = next((str(t.get("error")) for t in targets if t.get("error")), "")
        out.append({
            "run_id": str(r.get("run_id") or ""),
            "task_name": str(r.get("task_name") or "备份任务"),
            "trigger": str(r.get("trigger") or "manual"),
            "status": str(r.get("status") or "ok"),
            "created_at": str(r.get("created_at") or ""),
            "finished_at": str(r.get("finished_at") or ""),
            "size": size,
            "targets": [str(t.get("name") or "本地存储") for t in targets],
            "error": err[:300],
        })
    return out
