"""数据自动清理执行：按配置删除过期表记录与文件并留痕。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..database import get_db
from .common import (
    DB_TARGETS,
    FILE_TARGETS,
    _backup_files,
    _log_files,
    _set_last_run,
    get_config,
)


def run(operator: str = "system", trigger: str = "manual") -> dict:
    """按当前配置执行清理，返回结果摘要。"""
    cfg = get_config()
    # created_at 由 SQLite datetime('now') 写入，统一为 UTC；判定线也必须用 UTC
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=int(cfg["retention_days"]))
    cutoff_sql = cutoff.strftime("%Y-%m-%d %H:%M:%S")
    cutoff_ts = cutoff.replace(tzinfo=timezone.utc).timestamp()
    deleted: list[dict] = []

    with get_db() as conn:
        for key, (label, table, _desc) in DB_TARGETS.items():
            if not cfg["targets"].get(key):
                continue
            cur = conn.execute(f"DELETE FROM {table} WHERE created_at < ?", (cutoff_sql,))
            deleted.append({"key": key, "label": label, "count": cur.rowcount, "unit": "条"})
        try:
            conn.execute("VACUUM")
        except Exception:
            pass

    for key, (label, kind, _desc) in FILE_TARGETS.items():
        if not cfg["targets"].get(key):
            continue
        files = _backup_files() if kind == "backup" else _log_files()
        n = 0
        for p in files:
            try:
                if p.stat().st_mtime < cutoff_ts:
                    p.unlink()
                    n += 1
            except OSError:
                continue
        deleted.append({"key": key, "label": label, "count": n, "unit": "个"})

    now_s = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    summary = "；".join(f"{d['label']} {d['count']}{d['unit']}" for d in deleted) or "无可清理项"
    _set_last_run(now_s, summary)
    # 清理动作本身也留痕（用独立连接，避免审计表刚被清理又写入的边界问题：写入发生在删除之后，符合预期）
    try:
        from .. import auth
        auth.audit(None, "system", "cleanup_run", f"trigger={trigger} op={operator} | {summary}")
    except Exception:
        pass
    return {"at": now_s, "trigger": trigger, "operator": operator, "deleted": deleted, "summary": summary}
