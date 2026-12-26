"""系统能力字典与用户能力配置（配置权限仅系统管理员可改）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, permissions
from ...database import get_db
from ...schemas import CapabilitiesIn
from .common import _channel

router = APIRouter()


# ---------- 系统能力（管理员全局；user.manage 仅能管自己创建的子用户） ----------
def _require_user_manager(user: dict) -> None:
    if not (permissions.is_admin(user) or permissions.has_capability(user, "user.manage")):
        raise HTTPException(status_code=403, detail="仅管理员或获授「用户管理」能力者可用")


@router.get("/capabilities")
def list_capabilities(user=Depends(auth.current_user)):
    _require_user_manager(user)
    return {"items": [{"key": k, "label": v} for k, v in permissions.CAPABILITIES.items()]}


@router.get("/users/{user_id}/capabilities")
def get_user_capabilities(user_id: int, user=Depends(auth.current_user)):
    if not permissions.is_admin(user) and int(user_id) != int(user["id"]):
        raise HTTPException(status_code=403, detail="仅系统管理员可查看其他用户的权限")
    with get_db() as conn:
        rows = conn.execute(
            "SELECT capability, scope_type, scope_id, granted_by, created_at FROM user_capabilities WHERE user_id=?",
            (user_id,),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.put("/users/{user_id}/capabilities")
def set_user_capabilities(user_id: int, payload: CapabilitiesIn, user=Depends(auth.current_user)):
    # 配置权限只归系统管理员：普通用户（即使获授 user.manage）没有授权能力
    if not permissions.is_admin(user):
        auth.audit(user["id"], _channel(), "access_denied",
                   f"user={user_id} capability=config_permissions", status="denied",
                   resource_type="capability", resource_id=int(user_id))
        raise HTTPException(status_code=403, detail="仅系统管理员可给用户配置权限")
    target = auth.get_user_by_id(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    if target["is_admin"]:
        raise HTTPException(status_code=400, detail="管理员默认拥有全部权限，无需单独配置")
    if target["is_super_admin"] and not permissions.is_super_admin(user):
        raise HTTPException(status_code=403, detail="不能修改超级管理员的能力")
    items = []
    for it in payload.capabilities:
        cap = it.get("capability") if isinstance(it, dict) else None
        if cap not in permissions.CAPABILITIES:
            raise HTTPException(status_code=400, detail=f"未知能力：{cap}")
        scope_type = (it.get("scope_type") or "global") if isinstance(it, dict) else "global"
        scope_id = int(it.get("scope_id") or 0) if isinstance(it, dict) else 0
        if scope_type not in ("global", "team"):
            raise HTTPException(status_code=400, detail="scope_type 无效")
        items.append((user_id, cap, scope_type, scope_id, user["id"]))
    with get_db() as conn:
        conn.execute("DELETE FROM user_capabilities WHERE user_id=?", (user_id,))
        conn.executemany(
            """INSERT INTO user_capabilities(user_id, capability, scope_type, scope_id, granted_by)
               VALUES(?,?,?,?,?)""",
            items,
        )
    auth.audit(user["id"], _channel(), "acl_change",
               f"capabilities user={user_id} n={len(items)}",
               resource_type="capability", resource_id=user_id)
    return {"ok": True, "count": len(items)}
