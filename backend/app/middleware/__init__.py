"""ASGI 中间件：把 /mcp（无尾斜杠）规范化为 /mcp/，避免 307 重定向。

307 会导致部分 MCP 客户端的 POST 请求（如 initialize）不跟随重定向而失败。
"""
from __future__ import annotations

from .security_headers import SecurityHeadersMiddleware
from .slash import McpSlashMiddleware

__all__ = ["McpSlashMiddleware", "SecurityHeadersMiddleware"]
