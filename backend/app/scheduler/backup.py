"""统一调度器：定时备份判定、状态持久化与总开关。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from ..database import get_db
from . import common as C
from .common import Job
from .queue import is_running, start, submit


def _state_path() -> Path:
    return Path(C.DATA_DIR) / C.STATE_FILE


def _load_state(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _save_state(path: Path, state: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _task_due(sch: dict, last_iso: str | None, now_dt: datetime) -> bool:
    """备份目标是否到点（与 backup/cli.py 的 _task_due 同规则）。"""
    sch = sch or {}
    mode = sch.get("mode") or "once"
    if mode == "daily":
        if now_dt.strftime("%H:%M") != str(sch.get("time") or "03:00"):
            return False
        if last_iso:
            try:
                return datetime.fromisoformat(str(last_iso)).date() != now_dt.date()
            except ValueError:
                return True
        return True
    if mode == "interval":
        try:
            minutes = int(sch.get("interval_minutes") or 0)
        except (TypeError, ValueError):
            return False
        if minutes <= 0:
            return False
        if not last_iso:
            return True
        try:
            last = datetime.fromisoformat(str(last_iso))
        except ValueError:
            return True
        return (now_dt - last).total_seconds() >= minutes * 60
    return False


def _tick_backup(now_dt: datetime) -> list[Job]:
    if not backup_schedule_enabled():
        return []
    from .. import backup_service

    cfg = backup_service.get_config()
    remotes = cfg.get("remotes") or []
    path = _state_path()
    state = _load_state(path)
    changed = False
    created: list[Job] = []
    for i, r in enumerate(remotes):
        if not isinstance(r, dict) or not r.get("enabled"):
            continue
        name = str(r.get("name") or f"#{i}")
        if not _task_due(r.get("schedule") or {}, state.get(name), now_dt):
            continue
        state[name] = now_dt.isoformat(timespec="seconds")
        changed = True
        created.append(_submit_backup(i, name, "schedule"))
    if changed:
        _save_state(path, state)
    return created


def _submit_backup(index: int, name: str, trigger: str) -> Job:
    from .. import backup_service

    label = {"startup": "启动备份", "schedule": "定时备份"}.get(trigger, "手动备份")
    return submit("backup", lambda: backup_service.run_task(index), title=f"{label}：{name}", trigger=trigger)


def _run_on_start_backups() -> list[Job]:
    if not backup_schedule_enabled():
        return []
    from .. import backup_service

    try:
        cfg = backup_service.get_config()
    except Exception:  # noqa: BLE001
        return []
    out: list[Job] = []
    for i, r in enumerate(cfg.get("remotes") or []):
        if not isinstance(r, dict) or not r.get("enabled"):
            continue
        sch = r.get("schedule") or {}
        if sch.get("run_on_start"):
            out.append(_submit_backup(i, str(r.get("name") or f"#{i}"), "startup"))
    return out


def backup_schedule_state() -> dict:
    try:
        with get_db() as conn:
            row = conn.execute("SELECT value FROM app_meta WHERE key=?", (C.APP_META_KEY,)).fetchone()
        data = json.loads(row["value"]) if row and row["value"] else {}
        if isinstance(data, dict):
            return {"enabled": bool(data.get("enabled")), "enabled_at": str(data.get("enabled_at") or "")}
    except Exception:  # noqa: BLE001
        pass
    return {"enabled": False, "enabled_at": ""}


def backup_schedule_enabled() -> bool:
    return backup_schedule_state()["enabled"]


def set_backup_schedule_enabled(enabled: bool, run_start: bool = False) -> dict:
    st = {"enabled": bool(enabled), "enabled_at": C.now() if enabled else ""}
    with get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO app_meta(key, value) VALUES(?,?)",
                     (C.APP_META_KEY, json.dumps(st, ensure_ascii=False)))
    if not is_running():
        start()
    started: list[dict] = []
    if enabled and run_start:
        started = [j.snapshot() for j in _run_on_start_backups()]
    st["run_on_start_jobs"] = started
    return st
