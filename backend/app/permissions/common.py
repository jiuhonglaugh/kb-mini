"""权限包公共部分：请求级缓存、档位与角色常量、基础判定小工具、拒绝审计。"""
from __future__ import annotations

import contextvars

from .. import auth
from ..database import get_db

# 请求级缓存：避免同一请求内多次联表计算可见范围；clear_scope() 时清空
_perm_cache: contextvars.ContextVar[dict | None] = contextvars.ContextVar("perm_cache", default=None)


def clear_cache() -> None:
    _perm_cache.set(None)


def _cached(key: tuple, compute):
    cache = _perm_cache.get()
    if cache is None:
        cache = {}
        _perm_cache.set(cache)
    if key not in cache:
        cache[key] = compute()
    return cache[key]

CAPABILITIES: dict[str, str] = {
    "team.create": "创建团队",
    "user.manage": "用户管理（仅限自己创建的子用户）",
    "audit.view": "查看审计日志（需管理员授予；默认仅本人及自己创建的子用户）",
}

LEVELS = ("none", "snippet", "read", "edit", "manage")
RANK = {name: i for i, name in enumerate(LEVELS)}
ROLE_MAX_LEVEL = {
    "owner": "manage",
    "admin": "manage",
    "editor": "edit",
    "contributor": "edit",
    "viewer": "read",
    "guest": "none",
}
# 团队角色对「团队可见」知识库的保底内容档位：编辑/管理员/所有者至少可编辑，
# 只读角色维持库默认档位。团队管理员不因此获得别人库的 ACL 管理权。
ROLE_FLOOR_LEVEL = {
    "owner": "edit",
    "admin": "edit",
    "editor": "edit",
    "contributor": "edit",
    "viewer": "read",
    "guest": "none",
}
TEAM_ROLES = tuple(ROLE_MAX_LEVEL)


def norm_level(value: str | None, default: str = "read") -> str:
    v = (value or "").strip().lower()
    return v if v in RANK else default


def min_level(a: str, b: str) -> str:
    return a if RANK.get(a, 0) <= RANK.get(b, 0) else b


def is_admin(user: dict) -> bool:
    return bool(user.get("is_admin"))


def is_super_admin(user: dict) -> bool:
    return bool(user.get("is_super_admin"))


def _channel() -> str:
    from .. import token_scope
    return token_scope.current_channel()


def _deny(user_id: int, action: str, detail: str, kb_id: int = 0,
          team_id: int = 0, resource_type: str = "", resource_id: int = 0) -> None:
    auth.audit(
        user_id, _channel(), "access_denied", detail,
        status="denied", kb_id=kb_id, team_id=team_id,
        resource_type=resource_type, resource_id=resource_id,
    )
