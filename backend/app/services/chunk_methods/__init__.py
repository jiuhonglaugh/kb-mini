"""业务服务层 / 切块方法：网页与 MCP 共用，所有查询强制带 user_id，杜绝越权。"""
from .builtins import (
    BUILTIN_METHOD_IDS, _BUILTIN_CSV, _BUILTIN_GENERAL, _BUILTIN_JSON, _BUILTIN_LOG,
    _BUILTIN_MD, _BUILTIN_METHODS, _builtin_out,
)
from .common import _chunk_method_out
from .groups import delete_chunk_method_group, list_chunk_method_groups, save_chunk_method_group
from .methods import (
    delete_chunk_method, get_chunk_method, list_chunk_methods, save_chunk_method,
    set_default_chunk_method,
)

__all__ = [
    "BUILTIN_METHOD_IDS",
    "_BUILTIN_CSV",
    "_BUILTIN_GENERAL",
    "_BUILTIN_JSON",
    "_BUILTIN_LOG",
    "_BUILTIN_MD",
    "_BUILTIN_METHODS",
    "_builtin_out",
    "_chunk_method_out",
    "delete_chunk_method",
    "delete_chunk_method_group",
    "get_chunk_method",
    "list_chunk_method_groups",
    "list_chunk_methods",
    "save_chunk_method",
    "save_chunk_method_group",
    "set_default_chunk_method",
]
