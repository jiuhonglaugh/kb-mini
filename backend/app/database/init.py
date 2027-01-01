"""建表 + 幂等补列 / 重建 / 回填（可重复执行，旧库自动升级）。"""
from __future__ import annotations

from ..migrations import (
    _dedup_token_names,
    _drop_kb_fk,
    _migrate_kb_rerank,
    _migrate_profile_scope,
    _migrate_profiles,
    _migrate_team,
    ensure_columns,
)
from ..schema import SCHEMA
from .connection import get_db


def init_db() -> None:
    """建表 + 幂等补列 / 重建 / 回填（可重复执行，旧库自动升级）。"""
    with get_db() as conn:
        conn.executescript(SCHEMA)
        _drop_kb_fk(conn, "retrieval_tests")
        _drop_kb_fk(conn, "qa_history")
        # 轻量迁移：旧库补列（存在则跳过）
        ensure_columns(conn, "users", [("disabled", "INTEGER NOT NULL DEFAULT 0"), ("last_login_at", "TEXT")])
        ensure_columns(conn, "documents", [("chunker", "TEXT NOT NULL DEFAULT ''")])
        ensure_columns(conn, "knowledge_bases", [
            ("chunk_method_id", "TEXT NOT NULL DEFAULT ''"),
            ("chunk_method_map", "TEXT NOT NULL DEFAULT '{}'"),
            ("parse_method_map", "TEXT NOT NULL DEFAULT '{}'"),
        ])
        ensure_columns(conn, "chunk_methods", [
            ("group_id", "TEXT NOT NULL DEFAULT ''"),
            ("sort_order", "INTEGER NOT NULL DEFAULT 0"),
            ("is_default", "INTEGER NOT NULL DEFAULT 0"),
            ("scope", "TEXT NOT NULL DEFAULT 'user'"),
            ("team_id", "INTEGER NOT NULL DEFAULT 0"),
        ])
        ensure_columns(conn, "parse_methods", [
            ("is_default", "INTEGER NOT NULL DEFAULT 0"),
            ("scope", "TEXT NOT NULL DEFAULT 'user'"),
            ("team_id", "INTEGER NOT NULL DEFAULT 0"),
        ])
        ensure_columns(conn, "chunks", [
            ("char_start", "INTEGER NOT NULL DEFAULT -1"),
            ("char_end", "INTEGER NOT NULL DEFAULT -1"),
            ("page", "INTEGER NOT NULL DEFAULT 0"),
            ("heading_path", "TEXT NOT NULL DEFAULT ''"),
            ("img_key", "TEXT NOT NULL DEFAULT ''"),
        ])
        conn.execute("CREATE INDEX IF NOT EXISTS idx_chunk_img ON chunks(doc_id, img_key)")
        # 审计日志：status 成功 / 拒绝（旧记录按成功），以及召回质量指标列（旧记录为默认值 0）
        ensure_columns(conn, "audit_logs", [
            ("status", "TEXT NOT NULL DEFAULT 'success'"),
            ("kb_id", "INTEGER NOT NULL DEFAULT 0"),
            ("hit_count", "INTEGER NOT NULL DEFAULT 0"),
            ("top_score", "REAL NOT NULL DEFAULT 0"),
            ("avg_score", "REAL NOT NULL DEFAULT 0"),
            ("low_count", "INTEGER NOT NULL DEFAULT 0"),
            ("kb_name", "TEXT NOT NULL DEFAULT ''"),
            ("doc_names", "TEXT NOT NULL DEFAULT ''"),
            ("rerank", "INTEGER NOT NULL DEFAULT 0"),
            ("recall_snapshot", "BLOB"),
            # 耗时与成本指标（旧记录默认 0）
            ("elapsed_ms", "INTEGER NOT NULL DEFAULT 0"),
            ("retrieval_ms", "INTEGER NOT NULL DEFAULT 0"),
            ("embed_ms", "INTEGER NOT NULL DEFAULT 0"),
            ("rerank_ms", "INTEGER NOT NULL DEFAULT 0"),
            ("llm_ms", "INTEGER NOT NULL DEFAULT 0"),
            ("tokens_in", "INTEGER NOT NULL DEFAULT 0"),
            ("tokens_out", "INTEGER NOT NULL DEFAULT 0"),
        ])
        # 召回测试记录 / 问答历史补重排标记列（旧记录归未重排轨），问答历史另补渠道列
        ensure_columns(conn, "retrieval_tests", [
            ("rerank", "INTEGER NOT NULL DEFAULT 0"),
            ("rerank_model", "TEXT NOT NULL DEFAULT ''"),
            ("channel", "TEXT NOT NULL DEFAULT 'web'"),
        ])
        ensure_columns(conn, "qa_history", [
            ("rerank", "INTEGER NOT NULL DEFAULT 0"),
            ("rerank_model", "TEXT NOT NULL DEFAULT ''"),
            ("channel", "TEXT NOT NULL DEFAULT 'web'"),
        ])
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs(action, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_status ON audit_logs(status, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at)")
        _dedup_token_names(conn)
        ensure_columns(conn, "api_tokens", [("mcp_images", "INTEGER NOT NULL DEFAULT 1")])
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_tokens_user_name ON api_tokens(user_id, name)")
        _migrate_profiles(conn)
        _migrate_team(conn)
        _migrate_profile_scope(conn)
        _migrate_kb_rerank(conn)
        # 文档向量指纹：用于判断全库是否已按当前向量化接口重建（旧库按知识库快照回填）
        ensure_columns(conn, "documents", [("embed_fingerprint", "TEXT NOT NULL DEFAULT ''")])
        conn.execute(
            """UPDATE documents SET embed_fingerprint =
               (SELECT k.embed_model || '|' || k.embed_dim FROM knowledge_bases k
                WHERE k.id=documents.kb_id AND k.user_id=documents.user_id AND k.index_status='ready')
               WHERE status='ready' AND embed_fingerprint=''"""
        )
        # 检索评测：用例来源（manual=手工录入 / feedback=差评转入）
        ensure_columns(conn, "eval_cases", [
            ("source", "TEXT NOT NULL DEFAULT 'manual'"),
            ("source_qa_id", "INTEGER NOT NULL DEFAULT 0"),
        ])
        # 反馈闭环：检索交互也留文档名快照（模型自动回传的差评带入 doc_names，供 T6 点名过时文档）
        ensure_columns(conn, "agent_interactions", [("doc_names", "TEXT NOT NULL DEFAULT ''")])
        # 反馈补回答快照列（供工作台关键词搜索命中答案；旧记录从 qa_history 回填一次）
        fcols = {r["name"] for r in conn.execute("PRAGMA table_info(feedback)").fetchall()}
        if "answer" not in fcols:
            ensure_columns(conn, "feedback", [("answer", "TEXT NOT NULL DEFAULT ''")])
            conn.execute(
                """UPDATE feedback SET answer=COALESCE(
                       (SELECT qa_history.answer FROM qa_history WHERE qa_history.id=feedback.qa_id), '')
                   WHERE qa_id>0"""
            )
