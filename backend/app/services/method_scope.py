"""切块 / 解析方法的共享范围（个人 / 团队）公共辅助。

设计：
- scope='user'：个人方法，只有创建者本人可见、可改（默认，和以前一样）；
- scope='team'：团队共享方法，team_id 指向团队，团队全体成员可见可使用，
  只有团队所有者 / 管理员（以及创建者本人，便于其继续维护）可改 / 可删；
- 内置方法 scope 视为 'builtin'，所有人可见、只读。
"""
from __future__ import annotations

from fastapi import HTTPException

from .. import permissions
from ..database import get_db

SCOPE_USER = "user"
SCOPE_TEAM = "team"


def norm_scope(scope, team_id) -> tuple[str, int]:
    """把入参归整为 (scope, team_id)：scope=team 必须带有效 team_id，否则按个人处理。"""
    try:
        tid = int(team_id or 0)
    except (TypeError, ValueError):
        tid = 0
    if str(scope or "").strip() == SCOPE_TEAM and tid > 0:
        return SCOPE_TEAM, tid
    return SCOPE_USER, 0


def my_team_ids(user_id: int) -> list[int]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT team_id FROM team_members WHERE user_id=? ORDER BY team_id", (int(user_id),)
        ).fetchall()
    return [int(r[0]) for r in rows]


def team_names_map(team_ids: list[int] | None = None) -> dict[int, dict]:
    """{team_id: {id, name}}；传 None 取全部团队（列表接口用来补 team_name）。"""
    with get_db() as conn:
        if team_ids is None:
            rows = conn.execute("SELECT id, name FROM teams ORDER BY id").fetchall()
        else:
            if not team_ids:
                return {}
            marks = ",".join("?" for _ in team_ids)
            rows = conn.execute(f"SELECT id, name FROM teams WHERE id IN ({marks})", [int(t) for t in team_ids]).fetchall()
    return {int(r["id"]): {"id": int(r["id"]), "name": r["name"]} for r in rows}


def _is_sys_admin(user_id: int) -> bool:
    with get_db() as conn:
        row = conn.execute("SELECT is_admin FROM users WHERE id=?", (int(user_id),)).fetchone()
    return bool(row and row["is_admin"])


def is_team_manager(user_id: int, team_id: int) -> bool:
    """团队所有者 / 管理员（可新建、管理团队共享方法）。系统管理员视为可管理。"""
    if permissions.get_team_role(int(user_id), int(team_id)) in ("owner", "admin"):
        return True
    return _is_sys_admin(user_id)


def can_manage_team_method(user_id: int, team_id: int, creator_id: int = 0) -> bool:
    """某个团队共享方法能否被该用户编辑 / 删除：所有者 / 管理员，或该方法创建者本人。"""
    role = permissions.get_team_role(int(user_id), int(team_id))
    if role in ("owner", "admin"):
        return True
    if creator_id and int(creator_id) == int(user_id) and role is not None:
        return True
    return _is_sys_admin(user_id)


def require_team_manager(user_id: int, team_id: int) -> None:
    if not is_team_manager(user_id, team_id):
        role = permissions.get_team_role(int(user_id), int(team_id))
        if role is None:
            raise HTTPException(status_code=403, detail="你不是该团队成员，无法创建团队共享方法")
        raise HTTPException(
            status_code=403,
            detail="团队共享方法只能由团队所有者 / 管理员创建或管理；可先建为个人方法，再请团队管理员在团队范围内共享",
        )


def require_team_method_edit(user_id: int, team_id: int, creator_id: int) -> None:
    if not can_manage_team_method(user_id, team_id, creator_id):
        raise HTTPException(
            status_code=403,
            detail="团队共享方法只有团队所有者 / 管理员或创建者本人可修改",
        )


def scope_summary(user_id: int) -> dict:
    """当前用户可用的方法范围列表（给前端范围选择器用）。"""
    tid = my_team_ids(user_id)
    names = team_names_map(tid)
    items = [{"scope": SCOPE_USER, "team_id": 0, "label": "我的方法", "can_edit": True}]
    for t in tid:
        info = names.get(t) or {"name": f"团队 {t}"}
        items.append({
            "scope": SCOPE_TEAM, "team_id": t, "label": info["name"],
            "can_edit": is_team_manager(user_id, t),
        })
    return {"items": items}
