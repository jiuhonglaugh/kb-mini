"""当前用户的空间范围选项：任意登录用户可读，供顶栏全局「空间」选择器使用。

与 `/api/audit/scopes` 同源（`permissions.scope_options`），但不要求 audit.view 能力，
所以普通用户也能拿到自己可选的个人 / 团队空间，并据此得到按角色给好的默认值。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from .. import auth, permissions

router = APIRouter(prefix="/api/me", tags=["me"])


@router.get("/scopes")
def my_scopes(user=Depends(auth.current_user)):
    """返回可选的 space 列表与默认值。

    - items：`[{scope, label, team_id, role}]`，scope 取值 personal / team:<id> / all；
    - default：管理员为 all（全系统），普通用户为 personal。
    """
    return {"items": permissions.scope_options(user), "default": permissions.default_scope(user)}


@router.get("/permission-matrix")
def my_permission_matrix(user=Depends(auth.current_user)):
    """权限总览矩阵：角色 × 能力对照表 + 当前用户角色快照（任意登录用户可读）。"""
    return permissions.permission_matrix(user)
