"""反馈闭环、外部渠道交互与调参应用记录 建表 DDL 片段。"""
from __future__ import annotations

DDL_FEEDBACK = """
-- ===== 用户反馈闭环（网页按钮 + Agent 模型自动回传） =====
-- 网页渠道：qa_id = qa_history.id，channel='web'，source='user'；
-- 外部渠道（MCP/REST）：interaction_id = agent_interactions.id，source='model'。
-- 冗余 query/kb_id/hit/top_score/rerank/cause/doc_names 快照，统计与列表无需再回读来源表。
CREATE TABLE IF NOT EXISTS feedback (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    qa_id          INTEGER NOT NULL DEFAULT 0,      -- web：qa_history.id（不对其建外键，避免表重建时外键被改写）
    interaction_id INTEGER NOT NULL DEFAULT 0,      -- 非 web：agent_interactions.id
    channel        TEXT NOT NULL DEFAULT 'web',     -- web / mcp / rest
    source         TEXT NOT NULL DEFAULT 'user',    -- user（人工反馈） / model（Agent 模型自动回传）
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kb_id          INTEGER NOT NULL DEFAULT 0,      -- 0=跨库/全部
    query          TEXT NOT NULL DEFAULT '',
    answer         TEXT NOT NULL DEFAULT '',        -- 本次回答快照（工作台关键词搜索可命中答案）
    rating         INTEGER NOT NULL,                -- 1=有帮助/有用 / -1=没帮助/无用
    reason         TEXT NOT NULL DEFAULT '',        -- 原因代码，逗号分隔（仅差评）
    comment        TEXT NOT NULL DEFAULT '',
    cause          TEXT NOT NULL DEFAULT '',        -- no_hit / low_score / normal
    hit            INTEGER NOT NULL DEFAULT 0,
    top_score      REAL NOT NULL DEFAULT 0,
    rerank         INTEGER NOT NULL DEFAULT 0,      -- 该次问答/检索是否经过重排序
    doc_names      TEXT NOT NULL DEFAULT '',        -- 命中片段所属文档名快照（去重前 5 个，以、分隔）
    handled        INTEGER NOT NULL DEFAULT 0,      -- 差评是否已处理（转用例 / 手动标记）
    handled_by     INTEGER NOT NULL DEFAULT 0,
    handled_at     TEXT,
    linked_case_id INTEGER NOT NULL DEFAULT 0,      -- 转成的评测用例 id
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_fb_kb ON feedback(kb_id, created_at);
CREATE INDEX IF NOT EXISTS idx_fb_user ON feedback(user_id, created_at);
CREATE UNIQUE INDEX IF NOT EXISTS uq_fb_qa_user ON feedback(qa_id, user_id) WHERE qa_id > 0;
CREATE UNIQUE INDEX IF NOT EXISTS uq_fb_interaction ON feedback(interaction_id, source) WHERE interaction_id > 0;

-- 外部渠道（MCP/REST）的检索交互记录：retrieve 返回 interaction_id，供 Agent 模型自动回传反馈
CREATE TABLE IF NOT EXISTS agent_interactions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    channel    TEXT NOT NULL DEFAULT 'mcp',   -- mcp / rest
    kb_id      INTEGER NOT NULL DEFAULT 0,
    query      TEXT NOT NULL DEFAULT '',
    hit        INTEGER NOT NULL DEFAULT 0,
    rerank     INTEGER NOT NULL DEFAULT 0,
    top_score  REAL NOT NULL DEFAULT 0,
    cause      TEXT NOT NULL DEFAULT '',      -- no_hit / low_score / normal
    doc_names  TEXT NOT NULL DEFAULT '',      -- 命中片段所属文档名快照（模型回传反馈时带入）
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_ai_user ON agent_interactions(user_id, created_at);

-- 调参应用记录（反馈→评测→调参闭环）：每次「一键应用」留一条，含应用前后配置快照；
-- 效果验证不落库（由 tuning_service 按 applied_at 前后各 window_days 天实时对比反馈与召回质量）。
CREATE TABLE IF NOT EXISTS tuning_applications (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    kb_id        INTEGER NOT NULL,
    user_id      INTEGER NOT NULL,
    code         TEXT NOT NULL DEFAULT '',      -- 来源规则 T1/T2/T3A/T3B/T7，手工应用为空
    rule_name    TEXT NOT NULL DEFAULT '',
    changes      TEXT NOT NULL DEFAULT '{}',    -- 本次应用的字段（JSON）
    before_json  TEXT NOT NULL DEFAULT '{}',    -- 应用前三项重排配置快照
    after_json   TEXT NOT NULL DEFAULT '{}',    -- 应用后三项重排配置快照
    window_days  INTEGER NOT NULL DEFAULT 14,   -- 观察窗口（应用前后各 N 天）
    status       TEXT NOT NULL DEFAULT 'applied',  -- applied / reverted
    applied_at   TEXT NOT NULL DEFAULT (datetime('now')),
    reverted_at  TEXT,
    reverted_by  INTEGER
);
CREATE INDEX IF NOT EXISTS idx_ta_kb ON tuning_applications(kb_id, applied_at);"""
