"""团队邀请码：创建 / 列表 / 删除 / 撤销 / 清理失效，以及凭码加入（入场固定 viewer）。"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException

from ... import auth
from ...database import get_db
from ...schemas import OkOut, TeamInviteIn, TeamJoinIn
from .common import _channel, _require_team_admin_or_owner, _team_or_404

router = APIRouter()


# ---------- 邀请码（入场固定 viewer） ----------
@router.post("/teams/{team_id}/invites")
def create_invite(team_id: int, payload: TeamInviteIn, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    code = secrets.token_urlsafe(12)
    expires = (datetime.now() + timedelta(days=payload.expires_days)).strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        conn.execute(
            """INSERT INTO team_invites(team_id, code, max_uses, expires_at, created_by)
               VALUES(?,?,?,?,?)""",
            (team_id, code, payload.max_uses, expires, user["id"]),
        )
    auth.audit(user["id"], _channel(), "team_invite_create", f"team={team_id}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    return {"code": code, "expires_at": expires, "max_uses": payload.max_uses, "role": "viewer"}


@router.get("/teams/{team_id}/invites")
def list_invites(team_id: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM team_invites WHERE team_id=? ORDER BY id DESC", (team_id,)
        ).fetchall()
    return {"items": [dict(r) for r in rows]}


@router.delete("/teams/{team_id}/invites/{invite_id}", response_model=OkOut)
def delete_invite(team_id: int, invite_id: int, user=Depends(auth.current_user)):
    """彻底删除一条邀请码记录（不论有效 / 已撤销 / 已用完）。已加入的成员不受影响。"""
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM team_invites WHERE id=? AND team_id=?", (invite_id, team_id)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="邀请码不存在或已被删除")
    auth.audit(user["id"], _channel(), "team_invite_delete", f"team={team_id} invite={invite_id}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    return OkOut(message="邀请码已删除")


@router.post("/teams/{team_id}/invites/{invite_id}/revoke", response_model=OkOut)
def revoke_invite(team_id: int, invite_id: int, user=Depends(auth.current_user)):
    """撤销（保留记录、立即失效）。记录会一直留在列表里，可在列表里再「删除」或「清理已失效」。"""
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE team_invites SET revoked=1 WHERE id=? AND team_id=?", (invite_id, team_id)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="邀请码不存在或已被删除")
    auth.audit(user["id"], _channel(), "team_invite_revoke", f"team={team_id} invite={invite_id}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    return OkOut(message="已撤销")


@router.post("/teams/{team_id}/invites/purge")
def purge_invites(team_id: int, user=Depends(auth.current_user)):
    """一键清理本团队已失效的邀请码（已撤销 / 已过期 / 次数用完），保留仍有效的。"""
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_db() as conn:
        cur = conn.execute(
            """DELETE FROM team_invites
               WHERE team_id=? AND (revoked=1 OR used_count>=max_uses OR expires_at < ?)""",
            (team_id, now),
        )
        deleted = cur.rowcount
    auth.audit(user["id"], _channel(), "team_invite_purge", f"team={team_id} n={deleted}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    return {"ok": True, "deleted": deleted}


@router.post("/teams/join")
def join_team(payload: TeamJoinIn, user=Depends(auth.current_user)):
    with get_db() as conn:
        inv = conn.execute(
            "SELECT * FROM team_invites WHERE code=?", (payload.code.strip(),)
        ).fetchone()
        if inv is None or inv["revoked"]:
            raise HTTPException(status_code=400, detail="邀请码无效或已撤销")
        if inv["expires_at"] < datetime.now().strftime("%Y-%m-%d %H:%M:%S"):
            raise HTTPException(status_code=400, detail="邀请码已过期")
        # 重复加入要显式提示，且不能消耗邀请码次数
        existing = conn.execute(
            "SELECT role FROM team_members WHERE team_id=? AND user_id=?",
            (inv["team_id"], user["id"]),
        ).fetchone()
        if existing:
            role_cn = {"owner": "所有者", "admin": "管理员", "editor": "编辑",
                       "contributor": "贡献者", "viewer": "只读成员", "guest": "访客"}.get(
                           existing["role"], existing["role"])
            raise HTTPException(
                status_code=409,
                detail=f"你已在该团队中（当前角色：{role_cn}），无需重复加入",
            )
        if inv["used_count"] >= inv["max_uses"]:
            raise HTTPException(status_code=400, detail="邀请码已用完")
        cur = conn.execute(
            "INSERT INTO team_members(team_id, user_id, role) VALUES(?,?,'viewer')",
            (inv["team_id"], user["id"]),
        )
        if cur.rowcount:
            conn.execute(
                "UPDATE team_invites SET used_count=used_count+1 WHERE id=?", (inv["id"],)
            )
    auth.audit(user["id"], _channel(), "team_invite_join", f"team={inv['team_id']}",
               team_id=int(inv["team_id"]), resource_type="team", resource_id=int(inv["team_id"]))
    return _team_or_404(int(inv["team_id"]))
