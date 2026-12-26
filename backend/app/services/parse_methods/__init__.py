"""业务服务层 / 解析方法：网页与 MCP 共用，所有查询强制带 user_id，杜绝越权。"""
from .builtins import (
    _BUILTIN_PARSE_CSV, _BUILTIN_PARSE_DOCX, _BUILTIN_PARSE_GBK, _BUILTIN_PARSE_JSON,
    _BUILTIN_PARSE_METHODS, _BUILTIN_PARSE_PDF, _BUILTIN_PARSE_TEXT, _BUILTIN_PARSE_XLSX,
    _builtin_parse_out,
)
from .common import _parse_method_out
from .groups import delete_parse_method_group, list_parse_method_groups, save_parse_method_group
from .methods import (
    delete_parse_method, get_parse_method, list_parse_methods, save_parse_method,
    set_default_parse_method,
)

__all__ = [
    "_BUILTIN_PARSE_CSV",
    "_BUILTIN_PARSE_DOCX",
    "_BUILTIN_PARSE_GBK",
    "_BUILTIN_PARSE_JSON",
    "_BUILTIN_PARSE_METHODS",
    "_BUILTIN_PARSE_PDF",
    "_BUILTIN_PARSE_TEXT",
    "_BUILTIN_PARSE_XLSX",
    "_builtin_parse_out",
    "_parse_method_out",
    "delete_parse_method",
    "delete_parse_method_group",
    "get_parse_method",
    "list_parse_method_groups",
    "list_parse_methods",
    "save_parse_method",
    "save_parse_method_group",
    "set_default_parse_method",
]
