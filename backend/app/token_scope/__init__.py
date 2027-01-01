"""API Token 的文档级权限：范围传递 + 授权读写 + 强制过滤辅助（同名包拆分，调用方零改动）。"""
from __future__ import annotations

from .authorization import doc_tree, permissions_out, set_permissions, token_summary
from .common import (
    REWRITE_MODE_LABELS,
    REWRITE_MODES,
    TokenScope,
    _scope,
    apply,
    clear_scope,
    current_channel,
    current_mcp_images,
    current_scope,
    current_token_rewrite,
    enter_scope,
    normalize_rewrite_mode,
    set_mcp_images,
    set_rewrite,
)
from .filtering import doc_allowed, scoped_doc_ids, scoped_kb_ids

__all__ = [
    "TokenScope", "_scope", "current_scope", "enter_scope", "clear_scope", "apply", "current_channel",
    "REWRITE_MODES", "REWRITE_MODE_LABELS", "normalize_rewrite_mode", "current_token_rewrite", "set_rewrite",
    "current_mcp_images", "set_mcp_images",
    "set_permissions", "token_summary", "permissions_out", "doc_tree",
    "scoped_doc_ids", "doc_allowed", "scoped_kb_ids",
]
