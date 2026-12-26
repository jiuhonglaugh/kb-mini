"""切块 / 解析方法管理与自定义代码工作台（chunk-dev / parse-dev）的网页 REST 路由。

按领域拆分为：
- `common.py`：共享 `router`（前缀 `/api`，标签 `devtools`）
- `chunk_methods.py`：切块方法及其分组的增删改查
- `parse_methods.py`：解析方法及其分组的增删改查
- `chunkers.py`：切块器列表、自定义切块插件管理与切块预览
- `chunk_dev.py`：切块开发沙箱（引用检查、运行切块代码、运行解析代码）
"""
from __future__ import annotations

from .common import router
from . import chunk_methods, parse_methods, chunkers as _chunkers_routes, chunk_dev

# 子模块导入即完成路由注册；再导出原有处理函数与常量，调用方零改动
from .chunk_methods import (
    clear_default_chunk_method,
    chunk_method_affected_documents,
    delete_chunk_method,
    delete_chunk_method_group,
    list_chunk_method_groups,
    list_chunk_methods,
    save_chunk_method,
    save_chunk_method_group,
    set_default_chunk_method,
)
from .parse_methods import (
    clear_default_parse_method,
    delete_parse_method,
    delete_parse_method_group,
    list_parse_method_groups,
    list_parse_methods,
    parse_method_affected_documents,
    save_parse_method,
    save_parse_method_group,
    set_default_parse_method,
)
from .chunkers import (
    add_chunker_plugin,
    chunk_preview,
    delete_chunker_plugin,
    list_chunkers,
)
from .chunk_dev import (
    _SAFE_BUILTINS,
    _SAFE_MODULES,
    chunk_dev_parse_run,
    chunk_dev_references,
    chunk_dev_run,
)

__all__ = [
    "router",
    "list_chunk_methods",
    "chunk_method_affected_documents",
    "save_chunk_method",
    "delete_chunk_method",
    "set_default_chunk_method",
    "clear_default_chunk_method",
    "list_chunk_method_groups",
    "save_chunk_method_group",
    "delete_chunk_method_group",
    "list_parse_methods",
    "parse_method_affected_documents",
    "save_parse_method",
    "delete_parse_method",
    "set_default_parse_method",
    "clear_default_parse_method",
    "list_parse_method_groups",
    "save_parse_method_group",
    "delete_parse_method_group",
    "list_chunkers",
    "add_chunker_plugin",
    "delete_chunker_plugin",
    "chunk_preview",
    "chunk_dev_references",
    "chunk_dev_run",
    "chunk_dev_parse_run",
    "_SAFE_BUILTINS",
    "_SAFE_MODULES",
]
