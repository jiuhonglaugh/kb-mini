"""团队知识库扩展迁移与历史审计上下文回填。"""
from __future__ import annotations

import sqlite3


def _migrate_team(conn: sqlite3.Connection) -> None:
    """团队知识库扩展：旧库幂等补列与索引，不改动任何既有数据。"""
    tcols = {r["name"] for r in conn.execute("PRAGMA table_info(teams)").fetchall()}
    if "allow_kb_create" not in tcols:
        conn.execute("ALTER TABLE teams ADD COLUMN allow_kb_create INTEGER NOT NULL DEFAULT 1")
        # 旧版按人按团队授的 team_kb.create：迁移为对应团队开关开启（默认已开，幂等）
        conn.execute(
            "UPDATE teams SET allow_kb_create=1 WHERE id IN "
            "(SELECT scope_id FROM user_capabilities WHERE capability='team_kb.create' AND scope_type='team')"
        )
    # 团队内建库改为团队级开关，人身上的定向能力行一律清理
    conn.execute(
        "DELETE FROM user_capabilities WHERE capability IN ('team_kb.create','team.manage_all','team.manage_members')"
    )
    ucols = {r["name"] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "is_super_admin" not in ucols:
        conn.execute("ALTER TABLE users ADD COLUMN is_super_admin INTEGER NOT NULL DEFAULT 0")
    if "created_by" not in ucols:
        conn.execute("ALTER TABLE users ADD COLUMN created_by INTEGER NOT NULL DEFAULT 0")
    # 旧数据回填创建者：历史上由首个管理员创建但未记录 created_by 的账号归到超级管理员
    conn.execute(
        "UPDATE users SET created_by=(SELECT id FROM users WHERE is_super_admin=1 LIMIT 1) "
        "WHERE created_by=0 AND is_super_admin=0 "
        "AND EXISTS (SELECT 1 FROM users WHERE is_super_admin=1)"
    )
    # 能力字典收敛为 3 项：创建团队 / 用户管理 / 查看审计日志；旧 audit.view_all 归并为 audit.view
    conn.execute("UPDATE user_capabilities SET capability='audit.view' WHERE capability='audit.view_all'")
    conn.execute(
        "DELETE FROM user_capabilities WHERE capability NOT IN ('team.create','user.manage','audit.view')"
    )
    # 首个管理员自动成为超级管理员（唯一锚点，不可被其他管理员降级/禁用）
    conn.execute(
        "UPDATE users SET is_super_admin=1 WHERE is_admin=1 AND "
        "NOT EXISTS (SELECT 1 FROM users u2 WHERE u2.is_super_admin=1)"
    )
    kcols = {r["name"] for r in conn.execute("PRAGMA table_info(knowledge_bases)").fetchall()}
    for col, ddl in (
        ("team_id", "INTEGER REFERENCES teams(id) ON DELETE SET NULL"),
        ("owner_id", "INTEGER NOT NULL DEFAULT 0"),
        ("visibility", "TEXT NOT NULL DEFAULT 'team'"),
        ("default_access", "TEXT NOT NULL DEFAULT 'read'"),
        ("default_allow_download", "INTEGER NOT NULL DEFAULT 0"),
        ("scope_key", "TEXT NOT NULL DEFAULT ''"),
    ):
        if col not in kcols:
            conn.execute(f"ALTER TABLE knowledge_bases ADD COLUMN {col} {ddl}")
    # 老库补 owner_id / scope_key 语义：个人库归属原创建者
    conn.execute("UPDATE knowledge_bases SET owner_id=user_id WHERE owner_id=0 OR owner_id IS NULL")
    conn.execute(
        "UPDATE knowledge_bases SET scope_key='u:' || user_id WHERE scope_key='' OR scope_key IS NULL"
    )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_kb_scope_name ON knowledge_bases(scope_key, name)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_kb_team ON knowledge_bases(team_id)")
    tcols = {r["name"] for r in conn.execute("PRAGMA table_info(api_tokens)").fetchall()}
    for col, ddl in (
        ("scope_kb_id", "INTEGER"),
        ("team_id", "INTEGER"),
        ("query_rewrite", "TEXT NOT NULL DEFAULT 'off'"),
    ):
        if col not in tcols:
            conn.execute(f"ALTER TABLE api_tokens ADD COLUMN {col} {ddl}")
    acols = {r["name"] for r in conn.execute("PRAGMA table_info(audit_logs)").fetchall()}
    for col, ddl in (
        ("team_id", "INTEGER NOT NULL DEFAULT 0"),
        ("resource_type", "TEXT NOT NULL DEFAULT ''"),
        ("resource_id", "INTEGER NOT NULL DEFAULT 0"),
        ("capability", "TEXT NOT NULL DEFAULT ''"),
        ("rewrite", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if col not in acols:
            conn.execute(f"ALTER TABLE audit_logs ADD COLUMN {col} {ddl}")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_team ON audit_logs(team_id, created_at)")
    _backfill_audit_team(conn)


def _backfill_audit_team(conn: sqlite3.Connection) -> None:
    """一次性回填历史审计记录的 kb_id / team_id（幂等，通过 app_meta 标记）。"""
    if conn.execute(
        "SELECT 1 FROM app_meta WHERE key='audit_team_backfill_v1'"
    ).fetchone():
        return
    rows = conn.execute(
        "SELECT id, detail, kb_id, team_id FROM audit_logs WHERE kb_id=0 OR team_id=0"
    ).fetchall()
    # 延迟导入避免与 database 模块形成循环导入
    from ..database import resolve_audit_context
    upd = []
    for r in rows:
        kb_id, team_id = resolve_audit_context(
            conn, r["detail"] or "", int(r["kb_id"] or 0), int(r["team_id"] or 0)
        )
        if kb_id != int(r["kb_id"] or 0) or team_id != int(r["team_id"] or 0):
            upd.append((kb_id, team_id, r["id"]))
    if upd:
        conn.executemany(
            "UPDATE audit_logs SET kb_id=?, team_id=? WHERE id=?", upd
        )
    conn.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES('audit_team_backfill_v1','1')"
    )
