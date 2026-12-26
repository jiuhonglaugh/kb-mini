"""业务服务层 / 检索与召回：网页与 MCP 共用，所有查询强制带 user_id，杜绝越权。"""
from .common import (
    _SNAPSHOT_FIELDS,
    _SNAPSHOT_MAX_CONTENT,
    _SNAPSHOT_MAX_ITEMS,
    _recall_snapshot,
    _record_interaction,
    recall_metrics,
)
from .retrieve import retrieve

__all__ = [
    "_SNAPSHOT_FIELDS", "_SNAPSHOT_MAX_CONTENT", "_SNAPSHOT_MAX_ITEMS",
    "_recall_snapshot", "_record_interaction", "recall_metrics", "retrieve",
]
