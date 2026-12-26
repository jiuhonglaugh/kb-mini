"""统一首页 Dashboard 的聚合数据接口（按域拆包）。

支持按空间维度（个人 / 团队 / 全部）查看统计；不返回任何密钥或原文向量，
只给聚合值与截断预览。

- `common.py`：时间窗/范围条件、文本裁剪、共享上下文 `DashCtx` 与空间标签
- `overview.py`：概览卡片、趋势、知识库分布、需重建索引、最近问答/审计、渠道分布
- `recall.py`：召回质量双轨分析（按库明细 / 汇总 / 趋势）
- `health.py`：当前用户默认向量化 / 问答接口健康状态
- `home.py`：`GET /api/dashboard`
- `ops_infra.py`：运维页系统级信息块（调度器 / 备份 / 存储）
- `ops.py`：`GET /api/dashboard/ops`
"""
from __future__ import annotations

from fastapi import APIRouter

from . import home, ops
from .common import (
    AUDIT_JOIN,
    CALL_ACTIONS,
    DashCtx,
    _activity_where,
    _audit_where_factory,
    _clip,
    _in_clause,
    _last_days,
    _ops_activity_clause,
    _parse_iso,
    _scope_label,
    _within,
)
from .health import build_health
from .home import dashboard
from .ops import dashboard_ops
from .ops_infra import build_backup_block, build_scheduler_block, build_storage_block
from .overview import (
    build_channel_stats,
    build_kb_distribution,
    build_needs_reindex,
    build_overview,
    build_recent_audit,
    build_recent_qa,
    build_trend,
)
from .recall import build_recall

router = APIRouter(prefix="/api", tags=["dashboard"])
router.include_router(home.router)
router.include_router(ops.router)

__all__ = [
    "router",
    "dashboard",
    "dashboard_ops",
    "build_health",
    "build_overview",
    "build_trend",
    "build_kb_distribution",
    "build_needs_reindex",
    "build_recent_qa",
    "build_recent_audit",
    "build_channel_stats",
    "build_recall",
    "build_scheduler_block",
    "build_backup_block",
    "build_storage_block",
    "DashCtx",
    "CALL_ACTIONS",
    "AUDIT_JOIN",
    "_last_days",
    "_clip",
    "_in_clause",
    "_activity_where",
    "_audit_where_factory",
    "_parse_iso",
    "_within",
    "_ops_activity_clause",
    "_scope_label",
]
