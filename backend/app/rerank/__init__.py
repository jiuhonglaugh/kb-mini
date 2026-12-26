"""Rerank（重排序）执行层：调用外部 /rerank 接口对候选片段精排打分。

设计：
- 与 embedding.py / llm.py 对称的纯执行层：不碰数据库与权限，只接收 cfg。
- 请求采用 OpenAI 风格 /rerank（覆盖 Jina、Cohere、SiliconFlow、Xinference、vLLM、TEI 等）：
    POST {base_url}/rerank
    {"model": ..., "query": ..., "documents": [...], "top_n": N}
- 响应解析按顺序兼容多种形态：results / data / output.results / 顶层数组（TEI）。
- 分数归一化：全部在 [0,1] 内原样返回；出现越界值（logits 型模型）逐条 sigmoid。
- 失败（超时/网络/非 2xx/解析失败）统一抛 RerankError，由调用方决定降级（fail-open）。
- 轻量熔断：同一 profile 连续失败 3 次进入 60 秒冷却，期间直接跳过不发请求。
"""
from __future__ import annotations

import math
import threading
import time

import httpx

from ..config import settings
from .breaker import (
    _BREAKER_COOLDOWN,
    _BREAKER_THRESHOLD,
    RerankError,
    _breaker,
    _breaker_lock,
    circuit_open,
    note_failure,
    note_success,
    reset_breaker,
)
from .client import rerank_documents, test_rerank
from .parsing import (
    _endpoint,
    _extract_error,
    _extract_scores,
    _friendly_status,
    _headers,
    _parse_entries,
    normalize_scores,
)

__all__ = [
    "RerankError",
    "_BREAKER_THRESHOLD", "_BREAKER_COOLDOWN", "_breaker", "_breaker_lock",
    "circuit_open", "note_success", "note_failure", "reset_breaker",
    "_endpoint", "_headers", "_parse_entries", "_extract_scores",
    "normalize_scores", "_friendly_status", "_extract_error",
    "rerank_documents", "test_rerank",
]
