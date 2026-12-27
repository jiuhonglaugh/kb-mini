"""召回测试、问答历史、应用元信息与审计日志 建表 DDL 片段。"""
from __future__ import annotations

DDL_HISTORY = """
-- 召回测试记录
CREATE TABLE IF NOT EXISTS retrieval_tests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kb_id       INTEGER NOT NULL DEFAULT 0,  -- 0=跨库检索，不加外键
    query       TEXT NOT NULL,
    top_k       INTEGER NOT NULL,
    threshold   REAL NOT NULL,
    hybrid      INTEGER NOT NULL DEFAULT 1,
    results_json TEXT NOT NULL,
    channel     TEXT NOT NULL DEFAULT 'web',  -- 来源渠道：仅 web（测试问答页）写入历史，rest/mcp 不进入历史
    rerank      INTEGER NOT NULL DEFAULT 0,   -- 是否实际经过重排序（1=已重排）
    rerank_model TEXT NOT NULL DEFAULT '',    -- 实际使用的重排序模型名
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_test_kb ON retrieval_tests(kb_id, user_id);

-- 问答历史记录
CREATE TABLE IF NOT EXISTS qa_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kb_id       INTEGER NOT NULL DEFAULT 0,  -- 0=跨库检索，不加外键
    query       TEXT NOT NULL,
    answer      TEXT NOT NULL,
    top_k       INTEGER NOT NULL,
    threshold   REAL NOT NULL,
    model       TEXT NOT NULL DEFAULT '',
    sources_json TEXT NOT NULL DEFAULT '[]',
    channel     TEXT NOT NULL DEFAULT 'web',  -- 来源渠道：仅 web（测试问答页）写入历史，rest/mcp 不进入历史
    rerank      INTEGER NOT NULL DEFAULT 0,   -- 本次问答检索是否实际经过重排序
    rerank_model TEXT NOT NULL DEFAULT '',    -- 实际使用的重排序模型名
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_qa_kb ON qa_history(kb_id, user_id);

-- 应用元信息（如 embedding 指纹缓存）
CREATE TABLE IF NOT EXISTS app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- 审计日志（网页 / MCP / REST 调用 / 关键操作）
CREATE TABLE IF NOT EXISTS audit_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    channel    TEXT NOT NULL,   -- web / mcp / rest
    action     TEXT NOT NULL,
    detail     TEXT NOT NULL DEFAULT '',
    ip         TEXT NOT NULL DEFAULT '',
    status     TEXT NOT NULL DEFAULT 'success',  -- success / denied
    -- 召回质量指标：仅 retrieve / ask 动作写入，其余动作为默认值 0
    kb_id      INTEGER NOT NULL DEFAULT 0,
    hit_count  INTEGER NOT NULL DEFAULT 0,   -- 命中切块数
    top_score  REAL    NOT NULL DEFAULT 0,   -- 最高相似度
    avg_score  REAL    NOT NULL DEFAULT 0,   -- 平均相似度
    low_count  INTEGER NOT NULL DEFAULT 0,   -- 低于参考线的命中数（低分召回）
    rerank     INTEGER NOT NULL DEFAULT 0,   -- 0=未重排轨（融合分，recall_low_score）/ 1=重排轨（精排分，rerank_low_score）
    rewrite    INTEGER NOT NULL DEFAULT 0,   -- 问题改写：0=未改写 / 1=低分兜底改写生效 / 2=总是改写生效
    kb_name    TEXT NOT NULL DEFAULT '',     -- 本次召回命中的知识库名快照（多个以、分隔）
    doc_names  TEXT NOT NULL DEFAULT '',     -- 本次召回命中的文档名快照（多个以、分隔）
    recall_snapshot BLOB,                    -- 召回明细快照（zlib 压缩 JSON：查询/片段/双分数/重排元信息），旧记录为 NULL
    -- 耗时与成本指标（毫秒；retrieve/ask 写入，其余动作为 0）：
    elapsed_ms  INTEGER NOT NULL DEFAULT 0,  -- 本次操作总耗时（retrieve=检索总耗时；ask=检索+模型）
    retrieval_ms INTEGER NOT NULL DEFAULT 0, -- 仅 ask：检索阶段耗时
    embed_ms    INTEGER NOT NULL DEFAULT 0,  -- 查询向量化耗时
    rerank_ms   INTEGER NOT NULL DEFAULT 0,  -- 重排接口耗时
    llm_ms      INTEGER NOT NULL DEFAULT 0,  -- 仅 ask：问答模型耗时
    tokens_in   INTEGER NOT NULL DEFAULT 0,  -- 仅 ask：模型 usage.prompt_tokens（无 usage 时为 0）
    tokens_out  INTEGER NOT NULL DEFAULT 0,  -- 仅 ask：模型 usage.completion_tokens
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_logs(user_id, created_at);"""
