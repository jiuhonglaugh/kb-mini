"""审计路由的元信息接口：动作字典、可筛选空间维度、可筛选用户列表。"""
from __future__ import annotations

from fastapi import Depends

from ... import permissions
from ...database import get_db
from .common import _require_audit_access, router


@router.get("/actions")
def audit_action_dict(user=Depends(_require_audit_access)):
    """审计动作字典：动作名 → 中文标签 / 说明 / 分组。

    审计日志页的中文标签与 docs/审计动作.md 共用同一份字典（app/audit_actions.py），
    前端不再各自维护动作说明；新增动作只改字典这一处。
    """
    from ... import audit_actions as registry

    return {"actions": registry.all_actions()}


@router.get("/scopes")
def list_audit_scopes(user=Depends(_require_audit_access)):
    """当前用户可筛选的空间维度列表（供前端下拉）。所有人默认可用个人/所属团队；管理员多「全部」。"""
    return {"items": permissions.scope_options(user)}


@router.get("/users")
def list_audit_users(user=Depends(_require_audit_access)):
    """审计日志可筛选的用户列表：管理员=全部；普通用户=本人 + 自己创建的子用户树。"""
    uid = int(user["id"])
    ids = permissions.audit_visible_user_ids(user)
    if not ids:
        return {"items": []}
    marks = ",".join("?" for _ in ids)
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT id, username FROM users WHERE id IN ({marks}) ORDER BY id", ids
        ).fetchall()
    out = [{"id": int(r["id"]), "username": r["username"], "is_self": int(r["id"]) == uid} for r in rows]
    # 本人置顶，其余按 id（子用户树通常越晚创建越靠后）
    out.sort(key=lambda x: (not x["is_self"], x["id"]))
    return {"items": out}
