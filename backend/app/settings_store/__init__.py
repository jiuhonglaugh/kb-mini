"""按用户隔离的设置存储：持久化到 app_meta 表，每个用户一份。

- 每个用户的配置存在 key = "user_settings:{user_id}"。
- 未保存过配置的用户回退到全局 settings 实例的当前值（兼容旧数据与新用户默认值）。
- API Key 可查看但做脱敏显示（前端不回显完整值）。
"""
from __future__ import annotations

import json

from ..config import settings
from ..database import get_db
from .common import (
    EDITABLE,
    LEGACY_KEY,
    _defaults,
    _mask,
    _read_stored,
    _user_key,
)
from .read import effective, get_all, load_saved_settings
from .runtime import embedding_fingerprint_mismatch_count, sources
from .write import _coerce, update

__all__ = [
    "EDITABLE",
    "LEGACY_KEY",
    "_coerce",
    "_defaults",
    "_mask",
    "_read_stored",
    "_user_key",
    "effective",
    "embedding_fingerprint_mismatch_count",
    "get_all",
    "load_saved_settings",
    "sources",
    "update",
    "json",
    "settings",
    "get_db",
]
