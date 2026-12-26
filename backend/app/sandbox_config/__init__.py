"""自定义解析沙箱的全局配置（管理员级，存 app_meta）。

控制两件事：
- allowed_packages：沙箱里允许 import 的顶层包名（按顶层名匹配，子模块自动放行）。
- blocked_ops：AST 静态扫描要拦截的操作（写文件 / 删文件 / 联网 / 起子进程）。

配置是全局的（所有用户共用），与按用户隔离的 settings_store 不同。
"""
from __future__ import annotations

import json

from ..database import get_db
from .constants import (
    BLOCKED_CALL_SUGGESTIONS,
    BLOCKED_IMPORT_SUGGESTIONS,
    BLOCKED_OPS_CATALOG,
    DEFAULT_ALLOWED,
    DEFAULT_BLOCKED,
    DEFAULT_BLOCKED_CALLS,
    DEFAULT_BLOCKED_IMPORTS,
    DEFAULT_CONFIG,
    KEY,
    PACKAGE_CATALOG,
)
from .store import _clean_names, get, public, save

__all__ = [
    "BLOCKED_CALL_SUGGESTIONS",
    "BLOCKED_IMPORT_SUGGESTIONS",
    "BLOCKED_OPS_CATALOG",
    "DEFAULT_ALLOWED",
    "DEFAULT_BLOCKED",
    "DEFAULT_BLOCKED_CALLS",
    "DEFAULT_BLOCKED_IMPORTS",
    "DEFAULT_CONFIG",
    "KEY",
    "PACKAGE_CATALOG",
    "_clean_names",
    "get",
    "public",
    "save",
    "json",
    "get_db",
]
