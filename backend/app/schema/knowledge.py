"""知识库、文档、自定义切块/解析方法与切块 建表 DDL 片段。"""
from __future__ import annotations

DDL_KNOWLEDGE = """
-- 知识库：记录创建时的 embedding 指纹（快照），并绑定一个向量化接口
CREATE TABLE IF NOT EXISTS knowledge_bases (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    embed_model  TEXT NOT NULL,
    embed_dim    INTEGER NOT NULL,
    embed_url    TEXT NOT NULL,
    embed_profile_id INTEGER REFERENCES embedding_profiles(id) ON DELETE RESTRICT,
    index_status TEXT NOT NULL DEFAULT 'ready',  -- ready / reindex_required / reindexing / failed
    chunk_size   INTEGER NOT NULL,
    chunk_overlap INTEGER NOT NULL,
    chunk_method_id TEXT NOT NULL DEFAULT '',  -- 旧版：知识库统一默认切块方法 id（兼容保留）
    chunk_method_map TEXT NOT NULL DEFAULT '{}', -- 按文件类型绑定切块方法：{"txt":"m1","pdf":"m2"}；空/缺=系统切块器
    parse_method_map TEXT NOT NULL DEFAULT '{}', -- 按文件类型绑定解析方法：{"pdf":"p_pdf","docx":"p_docx"}；空/缺=内置解析
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(user_id, name)
);
CREATE INDEX IF NOT EXISTS idx_kb_user ON knowledge_bases(user_id);
-- idx_kb_profile 在迁移补列后创建（见 _migrate_profiles）

-- 文档
CREATE TABLE IF NOT EXISTS documents (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kb_id       INTEGER NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    filename    TEXT NOT NULL,
    file_path   TEXT,
    file_hash   TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'ready',  -- pending / ready / failed
    error       TEXT NOT NULL DEFAULT '',
    chunk_count INTEGER NOT NULL DEFAULT 0,
    chunker     TEXT NOT NULL DEFAULT '',  -- 实际使用的切块器 id
    embed_fingerprint TEXT NOT NULL DEFAULT '',  -- 向量指纹 model|dim，用于判断全库是否都已按当前接口重建
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_doc_kb ON documents(kb_id, user_id);

-- 自定义切块方法（切块开发页提交后入库，供上传/重建选用）
CREATE TABLE IF NOT EXISTS chunk_methods (
    id          TEXT NOT NULL,                -- 方法 id（前端生成，用户内唯一）
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    code        TEXT NOT NULL DEFAULT '',     -- 已提交代码（正式执行）
    draft_code  TEXT NOT NULL DEFAULT '',     -- 已保存草稿
    types       TEXT NOT NULL DEFAULT '[]',   -- JSON 数组：支持的文件类型
    chunker_id  TEXT NOT NULL DEFAULT 'text', -- 关联切块器（引用检查用）
    enabled     INTEGER NOT NULL DEFAULT 1,
    is_default  INTEGER NOT NULL DEFAULT 0,   -- 用户级默认切块方法（每用户最多一个）
    scope       TEXT NOT NULL DEFAULT 'user', -- user=个人方法（仅 user_id 可见）/team=团队共享（team_id 可见）
    team_id     INTEGER NOT NULL DEFAULT 0,   -- scope=team 时所属团队
    group_id    TEXT NOT NULL DEFAULT '',     -- 所属自定义分组 id；''=未分组
    sort_order  INTEGER NOT NULL DEFAULT 0,   -- 组内排序
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_chunk_methods_user ON chunk_methods(user_id);

-- 自定义切块方法分组（用户可自定义名称、折叠；内置方法不属于此表）
CREATE TABLE IF NOT EXISTS chunk_method_groups (
    id          TEXT NOT NULL,                -- 分组 id（前端生成，用户内唯一）
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_chunk_method_groups_user ON chunk_method_groups(user_id);

-- 自定义解析方法（把文件字节解析成文本，切块之前执行）
CREATE TABLE IF NOT EXISTS parse_methods (
    id          TEXT NOT NULL,                -- 方法 id（前端生成，用户内唯一）
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    code        TEXT NOT NULL DEFAULT '',     -- 已提交代码（正式执行）
    draft_code  TEXT NOT NULL DEFAULT '',     -- 已保存草稿
    types       TEXT NOT NULL DEFAULT '[]',   -- JSON 数组：支持的文件类型
    enabled     INTEGER NOT NULL DEFAULT 1,
    is_default  INTEGER NOT NULL DEFAULT 0,   -- 用户级默认解析方法（每用户最多一个）
    scope       TEXT NOT NULL DEFAULT 'user', -- user=个人方法 /team=团队共享（team_id 可见）
    team_id     INTEGER NOT NULL DEFAULT 0,   -- scope=team 时所属团队
    group_id    TEXT NOT NULL DEFAULT '',     -- 所属自定义分组 id；''=未分组
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_parse_methods_user ON parse_methods(user_id);

-- 自定义解析方法分组
CREATE TABLE IF NOT EXISTS parse_method_groups (
    id          TEXT NOT NULL,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    sort_order  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_parse_method_groups_user ON parse_method_groups(user_id);

-- 切块：embedding 以 float32 BLOB 存放，检索时 numpy 载入做暴力余弦
CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kb_id       INTEGER NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    doc_id      INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    content     TEXT NOT NULL,
    embedding   BLOB NOT NULL,
    char_start  INTEGER NOT NULL DEFAULT -1,  -- 源文本字符起点（定位用，-1=未定位）
    char_end    INTEGER NOT NULL DEFAULT -1,
    page        INTEGER NOT NULL DEFAULT 0,   -- PDF 页码（0=无）
    heading_path TEXT NOT NULL DEFAULT '',    -- MD 标题路径
    img_key     TEXT NOT NULL DEFAULT '',    -- 图片块归组键（图片资源名；空=普通文本块）
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_chunk_kb ON chunks(kb_id, user_id);
CREATE INDEX IF NOT EXISTS idx_chunk_doc ON chunks(doc_id);"""
