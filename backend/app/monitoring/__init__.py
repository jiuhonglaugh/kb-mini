"""运维监控指标：存储采集、每日快照、延迟 / 安全 / 索引新鲜度 / 成本统计。

供概览「服务与任务」页使用（仅管理员），全部为只读聚合：
- 存储与磁盘：`collect_storage()` 实时统计，`ensure_snapshot()` 每日落一条快照到 metric_snapshots，
  `storage_history()` 给出近 N 天容量趋势；
- 延迟：`latency_stats()` 读 audit_logs 的耗时列（elapsed_ms / retrieval_ms / embed_ms / rerank_ms / llm_ms）；
- 安全：`security_stats()` 读 audit_logs 中 status='denied' 的记录（越权拒绝、登录失败）；
- 索引新鲜度：`freshness_stats()` 统计知识库索引状态、文档入库/失败、最久未更新的知识库；
- 成本：`cost_stats()` 统计检索 / 问答 / 重排调用量与模型返回的 token 用量。

对外仍通过 `from app import monitoring` / `monitoring.xxx` 统一引用，导出名与拆分前一致。
"""
from __future__ import annotations

from .common import (
    _cond_sql,
    _day_keys,
    _dir_stats,
    _iso_utc,
    _parse_sql_dt,
    _scope_in,
    _stat,
    _utc_now,
)
from .storage import collect_storage, ensure_snapshot, storage_history
from .latency import latency_stats
from .security import security_stats
from .freshness import freshness_stats
from .cost import cost_stats

__all__ = [
    "_cond_sql", "_day_keys", "_dir_stats", "_iso_utc", "_parse_sql_dt", "_scope_in", "_stat", "_utc_now",
    "collect_storage", "ensure_snapshot", "storage_history",
    "latency_stats", "security_stats", "freshness_stats", "cost_stats",
]
