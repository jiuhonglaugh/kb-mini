"""检索评测集、用例与 A/B 运行结果 建表 DDL 片段。"""
from __future__ import annotations

DDL_EVAL = """
-- ===== 检索评测集与 A/B 运行（重排效果闭环） =====
CREATE TABLE IF NOT EXISTS eval_datasets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    kb_id       INTEGER NOT NULL DEFAULT 0,        -- 0=跨库；>0=指定知识库
    kb_ids      TEXT NOT NULL DEFAULT '[]',        -- 多库范围 JSON；空按 kb_id 或全库
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_eval_ds_user ON eval_datasets(user_id);

CREATE TABLE IF NOT EXISTS eval_cases (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id    INTEGER NOT NULL REFERENCES eval_datasets(id) ON DELETE CASCADE,
    query         TEXT NOT NULL,
    expected_docs TEXT NOT NULL DEFAULT '[]',      -- [{"doc_id":1,"name":"a.pdf"}] 期望命中文档
    expected_kw   TEXT NOT NULL DEFAULT '',        -- 期望关键词，多个用 | 或换行分隔
    note          TEXT NOT NULL DEFAULT '',
    sort_order    INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_eval_case_ds ON eval_cases(dataset_id, sort_order);

CREATE TABLE IF NOT EXISTS eval_runs (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id        INTEGER NOT NULL REFERENCES eval_datasets(id) ON DELETE CASCADE,
    user_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    mode              TEXT NOT NULL DEFAULT 'ab',  -- ab / recall / rerank
    kb_scope          TEXT NOT NULL DEFAULT '[]',
    top_k             INTEGER NOT NULL DEFAULT 5,
    threshold         REAL NOT NULL DEFAULT 0.0,
    hybrid            INTEGER NOT NULL DEFAULT 1,
    embed_profile_id  INTEGER,
    rerank_profile_id INTEGER,
    rerank_model      TEXT NOT NULL DEFAULT '',
    case_count        INTEGER NOT NULL DEFAULT 0,
    valid_count       INTEGER NOT NULL DEFAULT 0,
    metrics_json      TEXT NOT NULL DEFAULT '{}',
    elapsed_ms        INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_eval_run_ds ON eval_runs(dataset_id, created_at);

CREATE TABLE IF NOT EXISTS eval_results (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id         INTEGER NOT NULL REFERENCES eval_runs(id) ON DELETE CASCADE,
    case_id        INTEGER NOT NULL,
    track          TEXT NOT NULL,                 -- recall / rerank
    query          TEXT NOT NULL,
    expected       TEXT NOT NULL DEFAULT '',
    hits_json      TEXT NOT NULL DEFAULT '[]',
    recall_at_k    REAL NOT NULL DEFAULT 0,
    mrr            REAL NOT NULL DEFAULT 0,
    ndcg           REAL NOT NULL DEFAULT 0,
    hit_rate       INTEGER NOT NULL DEFAULT 0,
    hit_count      INTEGER NOT NULL DEFAULT 0,
    relevant_total INTEGER NOT NULL DEFAULT 0,
    low_count      INTEGER NOT NULL DEFAULT 0,
    applied        INTEGER NOT NULL DEFAULT 0,
    fallback_reason TEXT NOT NULL DEFAULT '',
    elapsed_ms     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_eval_res_run ON eval_results(run_id, track);"""
