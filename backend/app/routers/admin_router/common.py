"""管理路由公共依赖：权限守卫与用户输出组装。"""
from __future__ import annotations

from fastapi import Depends, HTTPException

from ... import auth, permissions
from ...schemas import UserOut


def _admin(user=Depends(auth.current_user)):
    auth.require_admin(user)
    return user


def _user_mgr(user=Depends(auth.current_user)):
    """用户管理入口：系统管理员，或获授 user.manage 的委派管理者（只能管自己创建的子用户）。"""
    if not (permissions.is_admin(user) or permissions.has_capability(user, "user.manage")):
        raise HTTPException(status_code=403, detail="仅管理员或获授「用户管理」能力者可用")
    return user


def _assert_can_touch(actor: dict, target_id: int) -> None:
    if permissions.is_admin(actor):
        return
    if not permissions.can_manage_user(actor, target_id):
        auth.audit(actor["id"], "web", "access_denied",
                   f"user={target_id} capability=user.manage", status="denied",
                   resource_type="user", resource_id=int(target_id))
        raise HTTPException(status_code=403, detail="只能管理自己创建的子用户")


def _resolve_key(provided: str | None, current: str) -> str:
    """表单里的 key 若是脱敏掩码或留空，说明未改动，使用当前已保存的真实 key。"""
    if provided is None or not str(provided).strip() or "*" in str(provided):
        return current
    return str(provided)


def _creator_name(row, created_by: int, fallback: str = "") -> str:
    if fallback:
        return fallback
    if "created_by_name" in row.keys() and row["created_by_name"]:
        return str(row["created_by_name"])
    if not created_by:
        return "系统"
    creator = auth.get_user_by_id(int(created_by))
    return creator["username"] if creator is not None else f"#{created_by}"


def _user_out(row, created_by_name: str = "") -> UserOut:
    created_by = int(row["created_by"]) if "created_by" in row.keys() else 0
    return UserOut(
        id=row["id"],
        username=row["username"],
        is_admin=bool(row["is_admin"]),
        created_at=row["created_at"],
        disabled=bool(row["disabled"]) if "disabled" in row.keys() else False,
        last_login_at=row["last_login_at"] if "last_login_at" in row.keys() else None,
        is_super_admin=bool(row["is_super_admin"]) if "is_super_admin" in row.keys() else False,
        created_by=created_by,
        created_by_name=_creator_name(row, created_by, created_by_name),
        capabilities=permissions.global_capabilities(dict(row)),
    )
