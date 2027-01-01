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

# 问题改写档位：off=关闭；fallback=低分兜底（首次召回无命中或最高分偏低才改写重检）；always=总是改写
REWRITE_MODES = ("off", "fallback", "always")
REWRITE_MODE_LABELS = {"off": "关闭", "fallback": "低分兜底", "always": "总是改写"}


def normalize_rewrite_mode(value) -> str:
    """把布尔 / 字符串档位归一为 off / fallback / always。"""
    if isinstance(value, bool):
        return "always" if value else "off"
    s = str(value or "").strip().lower()
    if s in ("always", "on", "true", "1", "yes"):
        return "always"
    if s in ("fallback", "low", "auto"):
        return "fallback"
    return "off"


@dataclass
class TokenScope:
    token_id: int
    user_id: int
    channel: str = "web"  # 当前请求来源：web / mcp，供 services 层写审计用
    _doc_ids: set[int] | None = field(default=None, repr=False)
    _rewrite: tuple[str, str] | None = field(default=None, repr=False)
    _mcp_images: bool | None = field(default=None, repr=False)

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

    def rewrite_setting(self) -> tuple[str, str]:
        """该 token 的问题改写档位与名称（一次请求内缓存）。"""
        if self._rewrite is None:
            with get_db() as conn:
                row = conn.execute(
                    "SELECT query_rewrite, name FROM api_tokens WHERE id=?",
                    (self.token_id,),
                ).fetchone()
            if row is None:
                self._rewrite = ("off", "")
            else:
                mode = normalize_rewrite_mode(row["query_rewrite"])
                self._rewrite = (mode, str(row["name"] or ""))
        return self._rewrite

    def mcp_images_setting(self) -> bool:
        """该 token 是否允许 MCP retrieve 命中图片块时附原图（一次请求内缓存，缺省开）。"""
        if self._mcp_images is None:
            with get_db() as conn:
                row = conn.execute(
                    "SELECT mcp_images FROM api_tokens WHERE id=?",
                    (self.token_id,),
                ).fetchone()
            self._mcp_images = True if row is None else bool(row["mcp_images"])
        return self._mcp_images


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


def current_token_rewrite() -> tuple[str, str]:
    """当前请求所处 Token 的 (问题改写档位, Token 名称)；网页用户返回 ("", "")。"""
    scope = _scope.get()
    if scope is None:
        return "", ""
    return scope.rewrite_setting()


def current_mcp_images() -> bool:
    """当前请求的 Token 是否允许 MCP 附原图；无 token 作用域（网页 / 内部调用）时返回 False。"""
    scope = _scope.get()
    if scope is None:
        return False
    return scope.mcp_images_setting()


def set_mcp_images(user_id: int, token_id: int, enabled: bool) -> None:
    """更新 Token 的「MCP 返回原图」开关；校验归属并刷新当前作用域缓存。"""
    from fastapi import HTTPException

    enabled = bool(enabled)
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE api_tokens SET mcp_images=? WHERE id=? AND user_id=?",
            (1 if enabled else 0, int(token_id), int(user_id)),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Token 不存在")
    scope = _scope.get()
    if scope is not None and scope.token_id == int(token_id):
        scope._mcp_images = enabled


def set_rewrite(user_id: int, token_id: int, mode: str) -> None:
    """更新 Token 的问题改写档位；校验归属并刷新当前作用域缓存。"""
    from fastapi import HTTPException

    mode = normalize_rewrite_mode(mode)
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE api_tokens SET query_rewrite=? WHERE id=? AND user_id=?",
            (mode, int(token_id), int(user_id)),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Token 不存在")
    scope = _scope.get()
    if scope is not None and scope.token_id == int(token_id):
        scope._rewrite = (mode, scope._rewrite[1] if scope._rewrite else "")
