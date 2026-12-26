"""知识库级重排绑定与参数覆盖迁移。"""
from __future__ import annotations

import sqlite3


def _migrate_kb_rerank(conn: sqlite3.Connection) -> None:
    """知识库级重排绑定与参数覆盖：旧库幂等补列，不改动既有数据/默认值。"""
    kcols = {r["name"] for r in conn.execute("PRAGMA table_info(knowledge_bases)").fetchall()}
    for col, ddl in (
        ("rerank_profile_id", "INTEGER REFERENCES rerank_profiles(id) ON DELETE SET NULL"),
        ("rerank_candidate_multiplier", "INTEGER"),
        ("rerank_min_score", "REAL"),
    ):
        if col not in kcols:
            conn.execute(f"ALTER TABLE knowledge_bases ADD COLUMN {col} {ddl}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_kb_rerank_profile ON knowledge_bases(rerank_profile_id)")
