"""ASGI 中间件：把 /mcp（无尾斜杠）规范化为 /mcp/，并在入口设置审计渠道与 IP。"""
from __future__ import annotations


class McpSlashMiddleware:
    def __init__(self, app, mcp_path: str = "/mcp"):
        self.app = app
        self.mcp_path = mcp_path.rstrip("/")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # 在 ASGI 入口标记审计渠道 + 来源 IP：REST 用 API Token（kbk_ 前缀）=> "rest"，
        # 网页 JWT/cookie => 清空沿用 "web"。ASGI 层设置可可靠传播到下游
        # threadpool 中的同步路由 / 依赖 / services，避免 contextvar 跨线程丢失。
        # 来源 IP 同样在此层统一解析（含 X-Forwarded-For / X-Real-IP 反代透传），
        # 否则留在认证依赖里设置会因跨线程丢失，导致审计记录空 IP。
        from .. import auth
        path = scope.get("path", "")
        raw_headers = scope.get("headers", [])
        headers = {k.lower(): v for k, v in raw_headers}
        auth_header = headers.get(b"authorization", b"").decode("latin-1")
        bearer = auth_header[7:].strip() if auth_header.startswith("Bearer ") else ""
        if path.rstrip("/") == self.mcp_path:
            auth.set_audit_channel("")  # MCP 工具层显式用 "mcp"，此处不覆盖
        elif bearer.startswith(auth.TOKEN_PREFIX):
            auth.set_audit_channel("rest")
        else:
            auth.set_audit_channel("")

        # ASGI scope 的 headers 是 bytes 元组，转成 str 映射交给统一解析器
        str_headers = {
            k.decode("latin-1"): v.decode("latin-1") for k, v in raw_headers
        }
        client = scope.get("client") or ("", 0)
        direct_host = client[0] if isinstance(client, (tuple, list)) and client else ""
        auth.set_audit_ip(auth.resolve_ip(str_headers, direct_host))

        if path == self.mcp_path:
            scope = dict(scope)
            scope["path"] = self.mcp_path + "/"
            scope["raw_path"] = (self.mcp_path + "/").encode("utf-8")
        await self.app(scope, receive, send)
