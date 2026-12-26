"""Embedding 适配层（支持按用户配置）。

设计目标：
1. 兼容有 / 无认证：配置了 api_key 才加 Authorization 头。
2. 兼容两种响应格式：
   - 标准 OpenAI：请求 {"input": [...], "model": ...} -> {"data": [{"index", "embedding"}]}
   - 部分私有服务：请求 {"texts": [...]} -> {"embeddings": [[...]]}
   通过首次探测自动判定，之后固定使用探测到的格式。
3. 批量分组、失败重试、超时控制。
4. 探测模型名与向量维度，作为知识库的 embedding 指纹。

所有函数均接受可选 cfg（用户生效配置 dict）。cfg 为空时用全局 settings。
探测缓存按配置指纹隔离，不同用户的向量化配置互不干扰。
"""
from __future__ import annotations

import threading
from dataclasses import dataclass

import httpx
import numpy as np

from ..config import settings
from ..database import get_db
from .common import (
    EmbeddingInfo, _cfg_key, _g, _headers, _infos, _lock,
    fingerprint_matches, model_matches, normalize_model_name,
)
from .embed import EmbeddingCancelled, embed, embed_one
from .info import _probe, check_fingerprint, current_info, ensure_info, reset_info
from .transport import _detect_model_name, _embed_once, _parse_openai, _parse_texts, _post

__all__ = [
    "EmbeddingInfo", "EmbeddingCancelled",
    "_g", "_cfg_key", "_headers", "_infos", "_lock",
    "_post", "_parse_openai", "_parse_texts", "_embed_once", "_detect_model_name",
    "_probe", "ensure_info", "current_info", "reset_info", "check_fingerprint",
    "embed", "embed_one",
    "normalize_model_name", "model_matches", "fingerprint_matches",
]
