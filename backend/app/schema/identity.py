"""用户、API Token 与 Token 文档权限 建表 DDL 片段。"""
from __future__ import annotations

DDL_IDENTITY = """
-- 用户
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin      INTEGER NOT NULL DEFAULT 0,
    created_by    INTEGER NOT NULL DEFAULT 0,   -- 创建者 user_id（0=系统初始/管理员创建）；用于子用户归属
    disabled      INTEGER NOT NULL DEFAULT 0,
    last_login_at TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- API Token（MCP 用），只存哈希，明文仅创建时返回一次
CREATE TABLE IF NOT EXISTS api_tokens (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    token_hash  TEXT NOT NULL UNIQUE,
    prefix      TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    last_used_at TEXT,
    revoked     INTEGER NOT NULL DEFAULT 0,
    query_rewrite TEXT NOT NULL DEFAULT 'off',  -- 服务端问题改写档位：off / fallback / always
    mcp_images  INTEGER NOT NULL DEFAULT 1      -- MCP retrieve 命中图片块时是否附原图（image content）
);
CREATE INDEX IF NOT EXISTS idx_tokens_hash ON api_tokens(token_hash);

-- Token 文档权限：白名单。一个 token 可访问哪些文档（文档级授权）
-- 空 = 无权访问任何文档（旧 token 升级后即此状态，需重新授权）
CREATE TABLE IF NOT EXISTS token_doc_permissions (
    token_id  INTEGER NOT NULL REFERENCES api_tokens(id) ON DELETE CASCADE,
    doc_id    INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    PRIMARY KEY (token_id, doc_id)
);
CREATE INDEX IF NOT EXISTS idx_tokperm_doc ON token_doc_permissions(doc_id);"""
