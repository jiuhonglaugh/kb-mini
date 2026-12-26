"""团队、成员、邀请、系统能力、ACL 与归属变更 建表 DDL 片段。"""
from __future__ import annotations

DDL_TEAM = """
-- ===== 团队知识库扩展（P1） =====
-- 团队：user_id 仍为知识库创建者，team_id 表示归属；NULL=个人库
CREATE TABLE IF NOT EXISTS teams (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL UNIQUE,
    description   TEXT NOT NULL DEFAULT '',
    creator_id    INTEGER NOT NULL REFERENCES users(id),
    default_kb_access TEXT NOT NULL DEFAULT 'read',  -- none/snippet/read/edit
    allow_kb_create   INTEGER NOT NULL DEFAULT 1,    -- 是否允许本团队 owner/admin 创建知识库（系统管理员可改）
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS team_members (
    team_id    INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role       TEXT NOT NULL DEFAULT 'viewer',  -- owner/admin/editor/contributor/viewer/guest
    joined_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (team_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_tm_user ON team_members(user_id);

CREATE TABLE IF NOT EXISTS team_invites (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id     INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    code        TEXT NOT NULL UNIQUE,
    max_uses    INTEGER NOT NULL DEFAULT 10,
    used_count  INTEGER NOT NULL DEFAULT 0,
    expires_at  TEXT NOT NULL,
    created_by  INTEGER NOT NULL REFERENCES users(id),
    revoked     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

-- 系统能力：仅管理员可授予/撤销
CREATE TABLE IF NOT EXISTS user_capabilities (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    capability  TEXT NOT NULL,
    scope_type  TEXT NOT NULL DEFAULT 'global',  -- global / team
    scope_id    INTEGER NOT NULL DEFAULT 0,      -- scope_type=team 时为 team_id
    granted_by  INTEGER NOT NULL REFERENCES users(id),
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, capability, scope_type, scope_id)
);
CREATE INDEX IF NOT EXISTS idx_uc_user ON user_capabilities(user_id);

-- 知识库级 ACL：库创建者/管理员维护
CREATE TABLE IF NOT EXISTS kb_acl (
    kb_id          INTEGER NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    access_level   TEXT NOT NULL DEFAULT 'read',  -- none/snippet/read/edit/manage
    allow_download INTEGER,                       -- NULL 继承 / 0 禁 / 1 允许
    granted_by     INTEGER NOT NULL REFERENCES users(id),
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (kb_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_kb_acl_user ON kb_acl(user_id);

-- 文档级 ACL：只存与库默认不同的例外
CREATE TABLE IF NOT EXISTS doc_acl (
    doc_id         INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    access_level   TEXT NOT NULL DEFAULT 'read',
    allow_download INTEGER,                       -- NULL 继承 / 0 禁 / 1 允许
    granted_by     INTEGER NOT NULL REFERENCES users(id),
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (doc_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_doc_acl_user ON doc_acl(user_id);

CREATE TABLE IF NOT EXISTS kb_ownership_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kb_id       INTEGER NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    from_user   INTEGER NOT NULL REFERENCES users(id),
    to_user     INTEGER NOT NULL REFERENCES users(id),
    operator    INTEGER NOT NULL REFERENCES users(id),
    reason      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);"""
