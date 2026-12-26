"""MCP HTTP 层鉴权中间件：在 ASGI 层强制校验 API Token。

身份只在工具内部通过 ctx 解析（来自凭证），这里提前拦截无 Token 请求，
避免未授权者建立会话、探测工具元数据。工具内部仍做二次校验作为双保险。
"""
from __future__ import annotations

import json

from .. import auth
from ..config import settings
from .middleware import McpAuthMiddleware

__all__ = ["McpAuthMiddleware", "json", "auth", "settings"]
