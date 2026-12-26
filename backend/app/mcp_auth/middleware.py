"""MCP HTTP 层鉴权中间件：在 ASGI 层强制校验 API Token。"""
from __future__ import annotations

import json

from .. import auth
from ..config import settings  # noqa: F401 - 保留模块命名空间


class McpAuthMiddleware:
    def __init__(self, app, mcp_path: str = "/mcp"):
        self.app = app
        self.mcp_path = mcp_path.rstrip("/")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if not (path == self.mcp_path or path.startswith(self.mcp_path + "/")):
            await self.app(scope, receive, send)
            return

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        auth_header = headers.get(b"authorization", b"").decode("latin-1")
        api_key = headers.get(b"x-api-key", b"").decode("latin-1")
        token = ""
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
        elif api_key:
            token = api_key.strip()

        row = auth.resolve_api_token(token) if token else None
        if row is None:
            body = json.dumps({"error": "unauthorized: 需要有效的 API Token"}).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            })
            await send({"type": "http.response.body", "body": body})
            return

        # 把解析出的用户放进 scope，工具内部再从 header 解析（双保险）
        scope = dict(scope)
        scope["mcp_user_id"] = row["id"]
        await self.app(scope, receive, send)
