"""FastAPI 认证依赖：网页 JWT / cookie 与 MCP API Token。"""
from __future__ import annotations

from fastapi import HTTPException, Request, status

from ..config import settings
from .audit import audit
from .common import COOKIE_NAME, TOKEN_PREFIX, UserRow, _unauthorized, clear_audit_channel, set_audit_channel, set_audit_ip
from .credentials import decode_jwt, resolve_api_token
from .network import client_ip
from .users import get_user_by_id


def current_user(request: Request) -> UserRow:
    """网页认证：优先 Authorization: Bearer <JWT>，其次 httpOnly cookie。"""
    set_audit_ip(client_ip(request))
    # 每个 REST 请求开头清理 token 作用域，避免任何路径遗留的范围污染本次访问
    from .. import token_scope
    token_scope.clear_scope()
    token: str | None = None
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:].strip()
    if not token:
        token = request.cookies.get(COOKIE_NAME)

    if not token:
        raise _unauthorized()

    # 渠道标记：REST 用 API Token => "rest"（外部脚本/集成调用），网页会话 => 清空沿用 "web"。
    # MCP 不走本依赖（显式传 "mcp"），不受影响。
    if token.startswith(TOKEN_PREFIX):
        set_audit_channel("rest")
    else:
        clear_audit_channel()

    # 也允许网页端直接用 API Token 调 REST（方便脚本）
    if token.startswith(TOKEN_PREFIX):
        row = resolve_api_token(token)
        if row is None:
            raise _unauthorized()
        # 配置为 token 仅用于 MCP 时，拒绝一切带 token 的 REST 请求（网页 JWT 不受影响）。
        # 记一条 denied 审计，便于在审计页看到「谁在尝试用 token 走 REST」。
        if not settings.allow_api_token_rest:
            audit(
                row["id"], "rest", "token_rest_denied",
                detail=f"API Token(tid={row.get('tid')}) 尝试 REST {request.method} {request.url.path} 被拒绝",
                status="denied",
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="API Token 仅允许用于 MCP 接口，禁止通过 REST 调用（ALLOW_API_TOKEN_REST=false）",
            )
        return dict(row)

    payload = decode_jwt(token)
    if not payload or "sub" not in payload:
        raise _unauthorized()
    row = get_user_by_id(int(payload["sub"]))
    if row is None or row["disabled"]:
        raise _unauthorized()
    return dict(row)


def current_user_from_api_token(request: Request) -> UserRow:
    """MCP 专用：身份只认 API Token。"""
    set_audit_ip(client_ip(request))
    auth = request.headers.get("Authorization", "")
    token = ""
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    elif request.headers.get("X-API-Key"):
        token = request.headers.get("X-API-Key", "").strip()

    if not token.startswith(TOKEN_PREFIX):
        raise HTTPException(status_code=401, detail="MCP 需要有效的 API Token")

    row = resolve_api_token(token)
    if row is None:
        raise HTTPException(status_code=401, detail="API Token 无效或已吊销")
    return dict(row)
