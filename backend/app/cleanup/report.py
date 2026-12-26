"""数据自动清理统计与干跑预览（只读，不删除）。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..database import get_db
from .common import (
    DB_TARGETS,
    FILE_TARGETS,
    _backup_files,
    _human,
    _log_files,
    _upload_stats,
    get_config,
)


def overview() -> dict:
    """返回各清理项的当前规模、可清理数量（按当前保留天数）。"""
    cfg = get_config()
    # created_at 由 SQLite datetime('now') 写入，统一为 UTC；判定线也必须用 UTC
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=int(cfg["retention_days"]))
    cutoff_sql = cutoff.strftime("%Y-%m-%d %H:%M:%S")
    cutoff_ts = cutoff.replace(tzinfo=timezone.utc).timestamp()

    items: list[dict] = []
    with get_db() as conn:
        for key, (label, table, desc) in DB_TARGETS.items():
            total = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            expired = conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE created_at < ?", (cutoff_sql,)
            ).fetchone()[0]
            oldest = conn.execute(f"SELECT MIN(created_at) FROM {table}").fetchone()[0]
            items.append({
                "key": key, "label": label, "kind": "db", "desc": desc,
                "enabled": bool(cfg["targets"].get(key)),
                "total": int(total), "expired": int(expired),
                "oldest": oldest or "", "size": "",
            })
    for key, (label, kind, desc) in FILE_TARGETS.items():
        files = _backup_files() if kind == "backup" else _log_files()
        expired_files = [p for p in files if p.stat().st_mtime < cutoff_ts]
        try:
            size = sum(p.stat().st_size for p in files)
        except OSError:
            size = 0
        items.append({
            "key": key, "label": label, "kind": "file", "desc": desc,
            "enabled": bool(cfg["targets"].get(key)),
            "total": len(files), "expired": len(expired_files),
            "oldest": "", "size": _human(size),
        })

    up = _upload_stats()
    return {
        "config": cfg,
        "retention_days": int(cfg["retention_days"]),
        "cutoff": cutoff_sql,
        "items": items,
        "uploads": {"files": up["files"], "size": _human(up["bytes"])},
    }


def preview() -> dict:
    """干跑：仅统计本次按配置会清理多少，不实际删除。"""
    cfg = get_config()
    # created_at 由 SQLite datetime('now') 写入，统一为 UTC；判定线也必须用 UTC
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=int(cfg["retention_days"]))
    cutoff_sql = cutoff.strftime("%Y-%m-%d %H:%M:%S")
    cutoff_ts = cutoff.replace(tzinfo=timezone.utc).timestamp()
    result = []
    with get_db() as conn:
        for key, (label, table, _desc) in DB_TARGETS.items():
            if not cfg["targets"].get(key):
                continue
            n = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE created_at < ?", (cutoff_sql,)).fetchone()[0]
            result.append({"key": key, "label": label, "will_delete": int(n), "unit": "条"})
    for key, (label, kind, _desc) in FILE_TARGETS.items():
        if not cfg["targets"].get(key):
            continue
        files = _backup_files() if kind == "backup" else _log_files()
        expired = [p for p in files if p.stat().st_mtime < cutoff_ts]
        try:
            size = sum(p.stat().st_size for p in expired)
        except OSError:
            size = 0
        result.append({"key": key, "label": label, "will_delete": len(expired), "unit": "个", "size": _human(size)})
    return {"retention_days": int(cfg["retention_days"]), "cutoff": cutoff_sql, "items": result}
