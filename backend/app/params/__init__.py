"""检索参数解析的唯一入口（收口顶部几处「可改参数」）。

优先级（高 → 低）：request > kb > personal > sysconfig > system。
返回值里的 `sources` 用 personal / sysconfig / system / request 标签，前端「本次生效参数」提示条直接按它显示。
"""
from __future__ import annotations

from .. import settings_store
from ..config import settings
from .normalize import (
    THRESHOLD_MAX,
    THRESHOLD_MIN,
    TOP_K_MAX,
    TOP_K_MIN,
    _clamp,
    _src,
    kb_rerank_override,
    normalize_threshold,
    normalize_top_k,
)
from .resolve import resolve

__all__ = [
    "THRESHOLD_MAX",
    "THRESHOLD_MIN",
    "TOP_K_MAX",
    "TOP_K_MIN",
    "_clamp",
    "_src",
    "kb_rerank_override",
    "normalize_threshold",
    "normalize_top_k",
    "resolve",
    "settings",
    "settings_store",
]
