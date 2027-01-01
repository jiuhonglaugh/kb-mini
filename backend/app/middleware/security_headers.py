"""统一下发安全响应头（纯 ASGI 中间件，兼容流式响应与 MCP）。

- 默认下发 X-Content-Type-Options / X-Frame-Options / Referrer-Policy /
  Permissions-Policy / Content-Security-Policy。
- HSTS 仅在 HTTPS（或反代 X-Forwarded-Proto: https）请求上下发，避免本机 HTTP 误缓存。
- Server: uvicorn 由 ASGI 服务器层添加，需在 run.py / Dockerfile 加 --no-server-header。
"""
from __future__ import annotations

from ..config import settings

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    # style-src 必须允许 inline：① CodeMirror 在运行时注入 <style>（基础样式 + 语法高亮主题），
    # 严禁后编辑器只剩裸文本、无法滚动与高亮（「解析与切块」页）；② Vue 的 :style 内联样式
    # （进度条宽度、局部间距等）同样需要它。脚本执行仍被 script-src 'self' 严格限制。
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "worker-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "object-src 'none'; "
    "form-action 'self'"
)


def _is_https(scope: dict) -> bool:
    if scope.get("scheme") == "https":
        return True
    # 仅当直连对端是已配置的可信反向代理时才采纳 X-Forwarded-Proto，避免直连客户端伪造协议头
    from ..auth.network import is_trusted_proxy_peer

    client = scope.get("client") or ("", 0)
    direct_host = client[0] if isinstance(client, (tuple, list)) and client else ""
    if not is_trusted_proxy_peer(direct_host):
        return False
    for k, v in scope.get("headers") or []:
        if k.lower() == b"x-forwarded-proto":
            return v.decode("latin-1").split(",")[0].strip().lower() == "https"
    return False


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        https = _is_https(scope)
        extra = [
            (b"x-content-type-options", b"nosniff"),
            (b"referrer-policy", b"no-referrer"),
            (b"permissions-policy", b"geolocation=(), camera=(), microphone=()"),
        ]
        if settings.allow_iframe_embed:
            # 飞牛桌面客户端以 iframe 方式打开应用，需移除 X-Frame-Options 与
            # frame-ancestors 'none'，否则页面会被浏览器拦截成灰屏/白屏。
            csp = CSP.replace("frame-ancestors 'none'; ", "")
            extra.append((b"content-security-policy", csp.encode("ascii")))
        else:
            extra.append((b"x-frame-options", b"DENY"))
            extra.append((b"content-security-policy", CSP.encode("ascii")))
        if https and settings.hsts_max_age > 0:
            extra.append(
                (b"strict-transport-security",
                 f"max-age={settings.hsts_max_age}; includeSubDomains".encode("ascii"))
            )

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                existing = {k.lower() for k, _ in headers}
                for k, v in extra:
                    if k not in existing:
                        headers.append((k, v))
            await send(message)

        await self.app(scope, receive, send_with_headers)
