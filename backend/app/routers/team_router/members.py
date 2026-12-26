"""团队成员与角色：成员列表 / 候选用户 / 添加 / 改角色 / 移出（owner 任命归系统管理员）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, permissions
from ...database import get_db
from ...schemas import OkOut, TeamMemberIn, TeamMemberRoleIn
from .common import _channel, _require_team_admin_or_owner, _team_or_404

router = APIRouter()


# ---------- 成员与角色（团队 owner/admin 自治，owner 任命归系统管理员） ----------
@router.get("/teams/{team_id}/members")
def list_members(team_id: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    if permissions.get_team_role(user["id"], team_id) is None and not permissions.is_admin(user):
        raise HTTPException(status_code=403, detail="不是该团队成员")
    with get_db() as conn:
        rows = conn.execute(
            """SELECT m.user_id, u.username, m.role, m.joined_at, u.disabled
               FROM team_members m JOIN users u ON u.id=m.user_id
               WHERE m.team_id=? ORDER BY m.role, u.username""",
            (team_id,),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.get("/teams/{team_id}/member-candidates")
def list_member_candidates(team_id: int, user=Depends(auth.current_user)):
    """可加入本团队的用户候选：未入队用户；当前用户创建的用户排在最前。"""
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    uid = int(user["id"])
    with get_db() as conn:
        rows = conn.execute(
            """SELECT u.id, u.username, u.created_by, c.username AS created_by_name,
                      CASE WHEN u.created_by=? THEN 1 ELSE 0 END AS mine
               FROM users u
               LEFT JOIN users c ON c.id=u.created_by
               WHERE u.disabled=0 AND u.is_admin=0 AND NOT EXISTS (
                   SELECT 1 FROM team_members m WHERE m.team_id=? AND m.user_id=u.id
               )
               ORDER BY mine DESC, u.username COLLATE NOCASE""",
            (uid, team_id),
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        d["created_by_me"] = bool(d.pop("mine", 0))
        items.append(d)
    return {"items": items}


@router.post("/teams/{team_id}/members")
def add_member(team_id: int, payload: TeamMemberIn, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    if payload.role not in permissions.TEAM_ROLES:
        raise HTTPException(status_code=400, detail="无效角色")
    if payload.role == "owner" and not permissions.is_admin(user):
        raise HTTPException(status_code=403, detail="仅系统管理员可任命团队 owner")
    target = auth.get_user_by_name(payload.username.strip())
    if target is None:
        raise HTTPException(status_code=404, detail="用户不存在")
    with get_db() as conn:
        conn.execute(
            """INSERT INTO team_members(team_id, user_id, role) VALUES(?,?,?)
               ON CONFLICT(team_id, user_id) DO UPDATE SET role=excluded.role""",
            (team_id, target["id"], payload.role),
        )
    auth.audit(user["id"], _channel(), "team_member_add",
               f"team={team_id} user={target['id']} role={payload.role}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    return {"ok": True, "user_id": target["id"], "role": payload.role}


@router.put("/teams/{team_id}/members/{user_id}")
def update_member_role(team_id: int, user_id: int, payload: TeamMemberRoleIn,
                       user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    if payload.role not in permissions.TEAM_ROLES:
        raise HTTPException(status_code=400, detail="无效角色")
    with get_db() as conn:
        row = conn.execute(
            "SELECT role FROM team_members WHERE team_id=? AND user_id=?", (team_id, user_id)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="成员不存在")
        if not permissions.is_admin(user):
            if row["role"] == "owner" or payload.role == "owner":
                raise HTTPException(status_code=403, detail="仅系统管理员可变更 owner 角色")
        if row["role"] == "owner" and payload.role != "owner":
            owners = conn.execute(
                "SELECT COUNT(*) FROM team_members WHERE team_id=? AND role='owner'", (team_id,)
            ).fetchone()[0]
            if owners <= 1:
                raise HTTPException(status_code=409, detail="团队必须保留至少一位 owner")
        conn.execute(
            "UPDATE team_members SET role=? WHERE team_id=? AND user_id=?",
            (payload.role, team_id, user_id),
        )
    auth.audit(user["id"], _channel(), "team_member_update",
               f"team={team_id} user={user_id} role={payload.role}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    return {"ok": True}


@router.delete("/teams/{team_id}/members/{user_id}", response_model=OkOut)
def remove_member(team_id: int, user_id: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    is_self = int(user["id"]) == int(user_id)
    if not is_self:
        _require_team_admin_or_owner(user, team_id)
    with get_db() as conn:
        row = conn.execute(
            "SELECT role FROM team_members WHERE team_id=? AND user_id=?", (team_id, user_id)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="成员不存在")
        if row["role"] == "owner" and not permissions.is_admin(user):
            raise HTTPException(status_code=403, detail="仅系统管理员可移出 owner，请先联系管理员转让")
        if row["role"] == "owner":
            owners = conn.execute(
                "SELECT COUNT(*) FROM team_members WHERE team_id=? AND role='owner'", (team_id,)
            ).fetchone()[0]
            if owners <= 1:
                raise HTTPException(status_code=409, detail="请先转让 owner 身份再退出")
        conn.execute("DELETE FROM team_members WHERE team_id=? AND user_id=?", (team_id, user_id))
    auth.audit(user["id"], _channel(), "team_member_remove", f"team={team_id} user={user_id}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    return OkOut(message="已移出团队")
