"""数据库表结构 DDL（幂等创建）：与 migrations.py 的补列 / 重建逻辑配套使用。

按业务域拆分为多个 DDL 片段模块，此处按原顺序拼接为 SCHEMA，保持调用方零改动。
"""
from __future__ import annotations

from .identity import DDL_IDENTITY
from .profiles import DDL_PROFILES
from .knowledge import DDL_KNOWLEDGE
from .history import DDL_HISTORY
from .team import DDL_TEAM
from .eval import DDL_EVAL
from .feedback import DDL_FEEDBACK
from .ops import DDL_OPS

SCHEMA = "\n".join([
    DDL_IDENTITY,
    DDL_PROFILES,
    DDL_KNOWLEDGE,
    DDL_HISTORY,
    DDL_TEAM,
    DDL_EVAL,
    DDL_FEEDBACK,
    DDL_OPS,
]) + "\n"

__all__ = [
    "SCHEMA",
    "DDL_IDENTITY",
    "DDL_PROFILES",
    "DDL_KNOWLEDGE",
    "DDL_HISTORY",
    "DDL_TEAM",
    "DDL_EVAL",
    "DDL_FEEDBACK",
    "DDL_OPS",
]
