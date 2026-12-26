"""按用户隔离的设置存储：键名、可编辑字段与读取/脱敏基础工具。"""
from __future__ import annotations

import json

from ..config import settings
from ..database import get_db

# 全局旧配置 key（仅用于兼容历史数据；新的读写都按用户）
LEGACY_KEY = "admin_settings"


def _user_key(user_id: int) -> str:
    return f"user_settings:{user_id}"


# 可由用户修改并生效的字段（settings 字段名 -> 类型）
EDITABLE = {
    "embedding_base_url": str,
    "embedding_api_key": str,
    "embedding_model": str,
    "embedding_dimensions": int,
    "embedding_batch_size": int,
    "embedding_timeout": float,
    "qa_enabled": bool,
    "qa_base_url": str,
    "qa_api_key": str,
    "qa_model": str,
    "chunk_size": int,
    "chunk_overlap": int,
    "chunker": str,
    "chunker_plugins": list,
    "default_top_k": int,
    "default_threshold": float,
    "enable_hybrid": bool,
    "rerank_enabled": bool,
}


def _defaults() -> dict:
    """全局默认值：取自 settings 单例当前值。"""
    return {k: getattr(settings, k) for k in EDITABLE}


def _read_stored(user_id: int) -> dict:
    """读取该用户已保存的原始配置（未脱敏）；未保存则返回空字典。"""
    with get_db() as conn:
        row = conn.execute(
            "SELECT value FROM app_meta WHERE key=?", (_user_key(user_id),)
        ).fetchone()
    if not row:
        return {}
    try:
        stored = json.loads(row["value"])
        return stored if isinstance(stored, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _mask(v: str) -> str:
    if not v:
        return ""
    if len(v) <= 6:
        return "*" * len(v)
    return v[:3] + "*" * (len(v) - 6) + v[-3:]
