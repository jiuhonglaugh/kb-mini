"""每日运维指标快照 建表 DDL 片段。"""
from __future__ import annotations

DDL_OPS = """
-- 每日运维指标快照（概览·服务与任务 容量趋势；每天首次调度自动记录一条）
CREATE TABLE IF NOT EXISTS metric_snapshots (
    day            TEXT PRIMARY KEY,                 -- YYYY-MM-DD（本地日期）
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    db_bytes       INTEGER NOT NULL DEFAULT 0,
    wal_bytes      INTEGER NOT NULL DEFAULT 0,
    uploads_bytes  INTEGER NOT NULL DEFAULT 0,
    backups_bytes  INTEGER NOT NULL DEFAULT 0,
    disk_used      INTEGER NOT NULL DEFAULT 0,
    disk_free      INTEGER NOT NULL DEFAULT 0,
    disk_total     INTEGER NOT NULL DEFAULT 0,
    docs_count     INTEGER NOT NULL DEFAULT 0,
    chunks_count   INTEGER NOT NULL DEFAULT 0,
    qa_count       INTEGER NOT NULL DEFAULT 0,
    retrieve_count INTEGER NOT NULL DEFAULT 0
);"""
