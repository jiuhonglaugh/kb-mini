"""用户认证与隔离：bcrypt 密码、JWT（网页 cookie）、API Token（MCP）（同名包拆分，调用方零改动）。

核心原则：用户身份永远从凭证解析，绝不从请求参数取 user_id。
"""
from __future__ import annotations

from .audit import audit
from .common import (
    COOKIE_NAME,
    TOKEN_PREFIX,
    UserRow,
    _audit_channel,
    _audit_ip,
    _unauthorized,
    clear_audit_channel,
    cookie_secure,
    effective_channel,
    get_audit_ip,
    set_audit_channel,
    set_audit_ip,
)
from .credentials import (
    _pw_bytes,
    _token_hash,
    create_api_token,
    create_jwt,
    decode_jwt,
    hash_password,
    resolve_api_token,
    verify_password,
)
from .dependencies import current_user, current_user_from_api_token
from .network import client_ip, resolve_ip
from .users import count_users, create_user, get_user_by_id, get_user_by_name, require_admin

__all__ = [
    "COOKIE_NAME", "TOKEN_PREFIX", "UserRow", "_audit_ip", "_audit_channel", "_unauthorized",
    "_pw_bytes", "hash_password", "verify_password", "create_jwt", "decode_jwt",
    "_token_hash", "create_api_token", "resolve_api_token",
    "get_user_by_id", "get_user_by_name", "count_users", "create_user", "require_admin",
    "set_audit_ip", "get_audit_ip", "set_audit_channel", "clear_audit_channel", "effective_channel",
    "cookie_secure",
    "current_user", "current_user_from_api_token",
    "resolve_ip", "client_ip", "audit",
]
