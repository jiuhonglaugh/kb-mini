"""API Token 作用域：ContextVar 传递与请求生命周期管理。

设计要点（防绕过）：
- 用 ContextVar 把"当前请求的 token 权限范围"下沉传到 services 层，
  MCP 工具与 REST 路径共用同一套过滤逻辑，避免某个工具忘了过滤导致越权。
- scope=None 表示不受限（网页 JWT 用户 / 关闭 REST 限制的 token）。
- scope 存在但授权文档为空 = 无权访问任何文档；调用方必须短路成空结果，
  绝不能把空 doc_ids 传给 vectorstore（那里空列表=检索全部）。
- 所有辅助函数当用户与 scope 所属用户不一致时 fail-closed（按无权处理）。
"""
from __future__ import annotations

import contextvars
from dataclasses import dataclass, field

from ..database import get_db


@dataclass
class TokenScope:
    token_id: int
    user_id: int
    channel: str = "web"  # 当前请求来源：web / mcp，供 services 层写审计用
    _doc_ids: set[int] | None = field(default=None, repr=False)

    def doc_ids(self) -> set[int]:
        """该 token 授权的文档 id 集合（一次请求内缓存）。"""
        if self._doc_ids is None:
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT doc_id FROM token_doc_permissions WHERE token_id=?",
                    (self.token_id,),
                ).fetchall()
            self._doc_ids = {int(r["doc_id"]) for r in rows}
        return self._doc_ids


_scope: contextvars.ContextVar[TokenScope | None] = contextvars.ContextVar(
    "token_scope", default=None
)


def current_scope() -> TokenScope | None:
    return _scope.get()


def enter_scope(token_id: int, user_id: int, channel: str = "web") -> TokenScope:
    scope = TokenScope(
        token_id=int(token_id), user_id=int(user_id), channel=channel
    )
    _scope.set(scope)
    return scope


def clear_scope() -> None:
    _scope.set(None)
    from .. import permissions
    permissions.clear_cache()


def apply(user_id: int, token_id: int | None, channel: str = "web") -> None:
    """每次数据访问前显式设置范围：先清后设，避免线程复用导致残留。

    token_id=None（网页 JWT 用户）=> 不受限。
    channel 仅用于审计归因，不影响权限判断。
    """
    clear_scope()
    if token_id is not None:
        enter_scope(token_id, user_id, channel)


def current_channel() -> str:
    """当前访问渠道，供 services 层越权审计使用。"""
    scope = _scope.get()
    return scope.channel if scope is not None else "web"
