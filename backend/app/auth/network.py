"""客户端 IP 解析：供 ASGI 中间件 / MCP 工具层 / 认证依赖统一复用。"""
from __future__ import annotations

from fastapi import Request

from ..config import settings


def resolve_ip(headers, direct_host: str = "") -> str:
    """从请求头解析真实客户端 IP，供 ASGI 中间件 / MCP 工具层 / 认证依赖统一复用。

    headers: 大小写不敏感的映射（Starlette Headers 或 dict），含 X-Forwarded-For / X-Real-IP。
    direct_host: TCP 直连侧的 host，作为不信任代理头时的回退。

    - 信任反代（默认）：X-Forwarded-For 首段 > X-Real-IP > 直连 host。
    - 不信任反代：只用直连 host，避免客户端伪造头污染审计。
    """
    def hget(name: str) -> str:
        if not headers:
            return ""
        v = headers.get(name)  # Starlette Headers：大小写不敏感
        if v is None:  # 普通 dict：大小写不敏感兜底（ASGI 层转成的小写 str dict）
            target = name.lower()
            for k, val in headers.items():
                kk = k.decode("latin-1", "ignore") if isinstance(k, bytes) else str(k)
                if kk.lower() == target:
                    v = val
                    break
        if isinstance(v, bytes):
            v = v.decode("latin-1", "ignore")
        return (v or "").strip()

    if getattr(settings, "trust_proxy_headers", True):
        fwd = hget("X-Forwarded-For")
        if fwd:
            first = fwd.split(",")[0].strip()
            if first:
                return first
        real = hget("X-Real-IP")
        if real:
            return real
    return direct_host or ""


def client_ip(request: Request) -> str:
    return resolve_ip(request.headers, request.client.host if request.client else "")
