"""LLM 通用调用工具：模型列表探测、连通性测试、带重试的对话补全。

面向 OpenAI 兼容接口（智谱 / 通义 / DeepSeek / 本地 vLLM 等）。
集中处理鉴权头、错误解析与 429/5xx 退避重试，供问答与设置页测试共用。
"""
from __future__ import annotations

import time

import httpx

from ..config import settings
from .chat import chat_complete, test_connection
from .common import (
    QA_BACKOFF_BASE,
    QA_MAX_RETRIES,
    LLMError,
    _extract_error,
    _friendly,
    _headers,
)
from .embedding import test_embedding
from .models import list_models
from .vision import ocr_image_vision, test_vision

__all__ = [
    "QA_BACKOFF_BASE",
    "QA_MAX_RETRIES",
    "LLMError",
    "_extract_error",
    "_friendly",
    "_headers",
    "chat_complete",
    "list_models",
    "test_connection",
    "test_embedding",
    "test_vision",
    "ocr_image_vision",
    "time",
    "httpx",
    "settings",
]
