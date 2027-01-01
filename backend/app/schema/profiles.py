"""向量化、问答、重排序与 OCR 接口注册表 建表 DDL 片段。"""
from __future__ import annotations

DDL_PROFILES = """
-- 向量化接口：分作用域管理；scope=user 个人私有（个人库用），scope=team 团队共享（团队库用）
CREATE TABLE IF NOT EXISTS embedding_profiles (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    scope        TEXT NOT NULL DEFAULT 'user',   -- user | team
    user_id      INTEGER NOT NULL DEFAULT 0,     -- scope=user 时为所有者；scope=team 时仅记录创建者
    team_id      INTEGER NOT NULL DEFAULT 0,     -- scope=team 时所属团队
    created_by   INTEGER NOT NULL DEFAULT 0,
    name         TEXT NOT NULL,
    base_url     TEXT NOT NULL,
    api_key      TEXT NOT NULL DEFAULT '',
    model        TEXT NOT NULL DEFAULT '',
    dimensions   INTEGER NOT NULL DEFAULT 0,
    batch_size   INTEGER NOT NULL DEFAULT 32,
    timeout      REAL NOT NULL DEFAULT 30.0,
    max_retries  INTEGER NOT NULL DEFAULT 3,
    probe_text   TEXT NOT NULL DEFAULT '知识库向量化服务连通性探测',
    is_default   INTEGER NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_ep_user ON embedding_profiles(user_id);

-- 问答服务接口：同样分个人私有 / 团队共享
CREATE TABLE IF NOT EXISTS qa_profiles (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    scope      TEXT NOT NULL DEFAULT 'user',     -- user | team
    user_id    INTEGER NOT NULL DEFAULT 0,
    team_id    INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER NOT NULL DEFAULT 0,
    name       TEXT NOT NULL,
    base_url   TEXT NOT NULL,
    api_key    TEXT NOT NULL DEFAULT '',
    model      TEXT NOT NULL,
    enabled    INTEGER NOT NULL DEFAULT 1,
    timeout    REAL NOT NULL DEFAULT 60.0,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_qp_user ON qa_profiles(user_id);

-- 重排序接口：分个人私有 / 团队共享；不参与向量指纹，切换无需重建索引
CREATE TABLE IF NOT EXISTS rerank_profiles (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    scope      TEXT NOT NULL DEFAULT 'user',   -- user | team
    user_id    INTEGER NOT NULL DEFAULT 0,     -- scope=user 为所有者；scope=team 仅记录创建者
    team_id    INTEGER NOT NULL DEFAULT 0,     -- scope=team 所属团队
    created_by INTEGER NOT NULL DEFAULT 0,
    name       TEXT NOT NULL,
    base_url   TEXT NOT NULL,
    api_key    TEXT NOT NULL DEFAULT '',
    model      TEXT NOT NULL DEFAULT '',
    enabled    INTEGER NOT NULL DEFAULT 1,
    timeout    REAL NOT NULL DEFAULT 15.0,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_rp_user ON rerank_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_rp_team ON rerank_profiles(team_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_rp_user_name ON rerank_profiles(user_id, name) WHERE scope='user';
CREATE UNIQUE INDEX IF NOT EXISTS uq_rp_team_name ON rerank_profiles(team_id, name) WHERE scope='team';

-- OCR 接口：engine=local 走本地 ONNX 模型（model_id 对应 app/ocr/catalog.py 清单）；
-- engine=vision 走 OpenAI 兼容的多模态模型（base_url / api_key / model）。
CREATE TABLE IF NOT EXISTS ocr_profiles (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    scope      TEXT NOT NULL DEFAULT 'user',   -- user | team
    user_id    INTEGER NOT NULL DEFAULT 0,
    team_id    INTEGER NOT NULL DEFAULT 0,
    created_by INTEGER NOT NULL DEFAULT 0,
    name       TEXT NOT NULL,
    engine     TEXT NOT NULL DEFAULT 'local',  -- local | vision
    model_id   TEXT NOT NULL DEFAULT '',       -- 本地模型清单 id（engine=local）
    base_url   TEXT NOT NULL DEFAULT '',       -- engine=vision
    api_key    TEXT NOT NULL DEFAULT '',
    model      TEXT NOT NULL DEFAULT '',       -- engine=vision 的多模态模型名
    options    TEXT NOT NULL DEFAULT '{}',     -- 本地引擎扩展参数（如 {"threads":3}）
    enabled    INTEGER NOT NULL DEFAULT 1,
    timeout    REAL NOT NULL DEFAULT 60.0,
    is_default INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_op_user ON ocr_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_op_team ON ocr_profiles(team_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_op_user_name ON ocr_profiles(user_id, name) WHERE scope='user';
CREATE UNIQUE INDEX IF NOT EXISTS uq_op_team_name ON ocr_profiles(team_id, name) WHERE scope='team';"""
