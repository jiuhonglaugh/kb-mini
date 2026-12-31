"""认证公共常量、请求级上下文（ContextVar）与 401 构造。"""
from __future__ import annotations

import contextvars
from typing import Any

from fastapi import HTTPException, status

COOKIE_NAME = "kb_session"
TOKEN_PREFIX = "kbk_"


def cookie_secure(request) -> bool:
    """按配置决定会话 Cookie 是否带 Secure 属性。

    auto（默认）：请求本身是 HTTPS；若直连对端是已配置的可信反向代理（TRUSTED_PROXIES）
    且透传 X-Forwarded-Proto: https 也算 HTTPS。直连客户端伪造的协议头不予采纳。
    本机 http://127.0.0.1:8010 直连开发时为 False，避免登录后 Cookie 被浏览器丢弃。
    """
    from ..config import settings
    from .network import is_trusted_proxy_peer

    mode = str(settings.cookie_secure or "auto").strip().lower()
    if mode == "true":
        return True
    if mode == "false":
        return False
    if request.url.scheme == "https":
        return True
    direct = request.client.host if request.client else ""
    if not is_trusted_proxy_peer(direct):
        return False
    proto = str(request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return proto == "https"

# 用户行以 dict 形式在层间传递（由 sqlite3.Row 转换而来）
UserRow = dict[str, Any]


# 当前请求的来源 IP：在认证依赖里写入，audit() 未显式传 ip 时自动带上。
# 这样 REST 侧每个审计调用不必重复传 request，MCP 工具层仍可显式传 IP。
_audit_ip: contextvars.ContextVar[str] = contextvars.ContextVar("audit_ip", default="")

# 请求级渠道覆盖标记：REST 用 API Token 调用时置 "rest"，让审计区分外部脚本调用。
# 空字符串表示不覆盖（沿用各调用点显式传入的 channel，如网页 "web" / MCP "mcp"）。
_audit_channel: contextvars.ContextVar[str] = contextvars.ContextVar("audit_channel", default="")


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="未登录或凭证无效",
        headers={"WWW-Authenticate": "Bearer"},
    )


def set_audit_ip(ip: str) -> None:
    _audit_ip.set(ip or "")


def get_audit_ip() -> str:
    return _audit_ip.get()


def set_audit_channel(channel: str) -> None:
    _audit_channel.set(channel or "")


def clear_audit_channel() -> None:
    _audit_channel.set("")


def effective_channel(channel: str = "web") -> str:
    """本次请求的实际渠道：REST+Token 被中间件标记为 rest，MCP 显式传 mcp，网页为 web。

    用于区分「测试问答页面」（web）与外部 Token / MCP 调用，历史记录只保存前者。
    """
    return _audit_channel.get() or channel
