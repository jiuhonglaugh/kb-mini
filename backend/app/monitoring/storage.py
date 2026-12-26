"""运维监控 / 存储与容量趋势：实时统计、每日快照写入与历史查询。"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from .. import backup_service
from ..config import DATA_DIR, DB_PATH, UPLOAD_DIR
from ..database import get_db
from .common import _dir_stats


def collect_storage() -> dict:
    """实时统计数据库 / WAL / 上传 / 备份 / 磁盘占用，并给出「其他」与已用百分比。

    「其他」= 磁盘已用 − 本应用可统计部分（数据库 + WAL + 上传 + 备份），
    含操作系统、程序及其他文件；这样 数据库 + 上传 + 备份 + 其他 = 磁盘已用，各项相加对得上已用百分比。
    """
    db_path = Path(DB_PATH)
    db_bytes = db_path.stat().st_size if db_path.exists() else 0
    wal_path = Path(str(DB_PATH) + "-wal")
    wal_bytes = wal_path.stat().st_size if wal_path.exists() else 0
    uploads_bytes, uploads_files = _dir_stats(Path(UPLOAD_DIR))
    backups_dir = DATA_DIR / "backups"
    try:
        # 用 Config 解析：backup_root 支持 ${KB_DATA_DIR} 之类的环境变量占位
        bcfg = backup_service.Config.from_dict(backup_service.get_config(), backup_service.CONFIG_PATH)
        backups_dir = Path(bcfg.backup_root)
    except Exception:  # noqa: BLE001
        pass
    backups_bytes, backups_files = _dir_stats(backups_dir)
    try:
        du = shutil.disk_usage(str(DATA_DIR))
        disk_total, disk_free, disk_used = int(du.total), int(du.free), int(du.used)
        disk_used_pct = round((du.used / du.total) * 100, 1) if du.total else 0.0
    except OSError:
        disk_total = disk_free = disk_used = 0
        disk_used_pct = 0.0
    known_bytes = db_bytes + wal_bytes + uploads_bytes + backups_bytes
    other_bytes = max(0, disk_used - known_bytes)
    return {
        "db_bytes": db_bytes,
        "wal_bytes": wal_bytes,
        "uploads_bytes": uploads_bytes,
        "uploads_files": uploads_files,
        "backups_bytes": backups_bytes,
        "backups_files": backups_files,
        "disk_total": disk_total,
        "disk_used": disk_used,
        "disk_free": disk_free,
        "disk_used_pct": disk_used_pct,
        "other_bytes": other_bytes,
    }


# ---------------- 每日快照与容量趋势 ----------------

def ensure_snapshot(day: str | None = None, refresh: bool = False, storage: dict | None = None) -> bool:
    """写入/更新当天（默认本地日期）的容量快照。

    - 默认：当天已有快照时直接返回 False（调度器每个节拍调用，保证每日首次写入一条）；
    - refresh=True：当天已有记录时用最新数据覆盖（供概览页打开时刷新今日数据点）；
    - 返回值：是否写入或更新了记录。
    """
    day = day or datetime.now().strftime("%Y-%m-%d")
    with get_db() as conn:
        exists = conn.execute("SELECT 1 FROM metric_snapshots WHERE day=?", (day,)).fetchone() is not None
    if exists and not refresh:
        return False
    st = storage or collect_storage()
    with get_db() as conn:
        counts = {
            "docs": conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
            "chunks": conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0],
            "qa": conn.execute("SELECT COUNT(*) FROM qa_history").fetchone()[0],
            "retrieve": conn.execute("SELECT COUNT(*) FROM retrieval_tests").fetchone()[0],
        }
        if exists:
            conn.execute(
                """UPDATE metric_snapshots SET
                   db_bytes=?, wal_bytes=?, uploads_bytes=?, backups_bytes=?, disk_used=?, disk_free=?, disk_total=?,
                   docs_count=?, chunks_count=?, qa_count=?, retrieve_count=?
                   WHERE day=?""",
                (
                    st["db_bytes"], st["wal_bytes"], st["uploads_bytes"], st["backups_bytes"],
                    st["disk_used"], st["disk_free"], st["disk_total"],
                    int(counts["docs"]), int(counts["chunks"]), int(counts["qa"]), int(counts["retrieve"]), day,
                ),
            )
            return True
        conn.execute(
            """INSERT OR IGNORE INTO metric_snapshots
               (day, db_bytes, wal_bytes, uploads_bytes, backups_bytes, disk_used, disk_free, disk_total,
                docs_count, chunks_count, qa_count, retrieve_count)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                day, st["db_bytes"], st["wal_bytes"], st["uploads_bytes"], st["backups_bytes"],
                st["disk_used"], st["disk_free"], st["disk_total"],
                int(counts["docs"]), int(counts["chunks"]), int(counts["qa"]), int(counts["retrieve"]),
            ),
        )
    return True


def storage_history(days: int = 14) -> list[dict]:
    """近 N 天的容量快照（按日期升序，最多 N 条）。"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM metric_snapshots ORDER BY day DESC LIMIT ?", (max(1, int(days)),)
        ).fetchall()
    out: list[dict] = []
    for r in reversed(rows):
        total = int(r["disk_total"] or 0)
        used = int(r["disk_used"] or 0)
        out.append({
            "day": r["day"],
            "db_bytes": int(r["db_bytes"] or 0),
            "wal_bytes": int(r["wal_bytes"] or 0),
            "uploads_bytes": int(r["uploads_bytes"] or 0),
            "backups_bytes": int(r["backups_bytes"] or 0),
            "disk_used": used,
            "disk_free": int(r["disk_free"] or 0),
            "disk_total": total,
            "disk_used_pct": round(used / total * 100, 1) if total else 0.0,
            "docs_count": int(r["docs_count"] or 0),
            "chunks_count": int(r["chunks_count"] or 0),
            "qa_count": int(r["qa_count"] or 0),
            "retrieve_count": int(r["retrieve_count"] or 0),
        })
    return out
