"""团队 CRUD：列表 / 新建 / 详情 / 更新 / 解散（仅系统管理员可解散）。"""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, permissions
from ...database import get_db
from ...schemas import OkOut, TeamCreateIn, TeamUpdateIn
from .common import _channel, _require_team_admin_or_owner, _team_or_404, _teams_of

router = APIRouter()


# ---------- 团队 ----------
@router.get("/teams")
def list_teams(all: bool = False, user=Depends(auth.current_user)):
    return {"items": _teams_of(user, all_teams=all)}


@router.post("/teams")
def create_team(payload: TeamCreateIn, user=Depends(auth.current_user)):
    permissions.require_capability(user, "team.create")
    name = payload.name.strip()
    if permissions.norm_level(payload.default_kb_access, "read") not in ("none", "snippet", "read", "edit"):
        raise HTTPException(status_code=400, detail="default_kb_access 无效")
    try:
        with get_db() as conn:
            cur = conn.execute(
                "INSERT INTO teams(name, description, creator_id, default_kb_access) VALUES(?,?,?,?)",
                (name, payload.description.strip(), user["id"],
                 permissions.norm_level(payload.default_kb_access, "read")),
            )
            tid = cur.lastrowid
            conn.execute(
                "INSERT INTO team_members(team_id, user_id, role) VALUES(?,?,'owner')",
                (tid, user["id"]),
            )
    except sqlite3.IntegrityError as e:
        if "UNIQUE" in str(e).upper():
            raise HTTPException(status_code=409, detail=f"团队名称已存在：{name}，请换一个名称")
        raise
    auth.audit(user["id"], _channel(), "team_create", f"team={tid} name={name}",
               team_id=tid, resource_type="team", resource_id=tid)
    return _team_or_404(tid)


@router.get("/teams/{team_id}")
def get_team(team_id: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    if permissions.get_team_role(user["id"], team_id) is None and not permissions.is_admin(user):
        raise HTTPException(status_code=403, detail="不是该团队成员")
    return _team_or_404(team_id)


@router.put("/teams/{team_id}")
def update_team(team_id: int, payload: TeamUpdateIn, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    _require_team_admin_or_owner(user, team_id)
    sets, vals = [], []
    if payload.name is not None:
        sets.append("name=?"); vals.append(payload.name.strip())
    if payload.description is not None:
        sets.append("description=?"); vals.append(payload.description.strip())
    if payload.default_kb_access is not None:
        lvl = permissions.norm_level(payload.default_kb_access, "read")
        if lvl not in ("none", "snippet", "read", "edit"):
            raise HTTPException(status_code=400, detail="default_kb_access 无效")
        sets.append("default_kb_access=?"); vals.append(lvl)
    if payload.allow_kb_create is not None:
        # 建库开关属准入管理，只有系统管理员可开关
        if not permissions.is_admin(user):
            raise HTTPException(status_code=403, detail="仅系统管理员可开关团队建库权限")
        sets.append("allow_kb_create=?"); vals.append(1 if payload.allow_kb_create else 0)
    if sets:
        vals.append(team_id)
        try:
            with get_db() as conn:
                conn.execute(f"UPDATE teams SET {', '.join(sets)} WHERE id=?", vals)
        except sqlite3.IntegrityError as e:
            if "UNIQUE" in str(e).upper():
                raise HTTPException(status_code=409, detail="团队名称已被占用，请换一个名称")
            raise
    auth.audit(user["id"], _channel(), "team_update", f"team={team_id}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    if payload.allow_kb_create is not None:
        auth.audit(user["id"], _channel(), "acl_change",
                   f"team={team_id} allow_kb_create={int(payload.allow_kb_create)}",
                   team_id=team_id, resource_type="team", resource_id=team_id)
    return _team_or_404(team_id)


@router.delete("/teams/{team_id}", response_model=OkOut)
def delete_team(team_id: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    auth.require_admin(user)
    with get_db() as conn:
        n = conn.execute("SELECT COUNT(*) FROM knowledge_bases WHERE team_id=?", (team_id,)).fetchone()[0]
        if n:
            raise HTTPException(status_code=409, detail="团队下仍有知识库，请先删除或移出后再解散")
        # 团队解散：团队共享接口一并清理（个人接口不受影响）
        conn.execute("DELETE FROM embedding_profiles WHERE scope='team' AND team_id=?", (team_id,))
        conn.execute("DELETE FROM qa_profiles WHERE scope='team' AND team_id=?", (team_id,))
        conn.execute("DELETE FROM rerank_profiles WHERE scope='team' AND team_id=?", (team_id,))
        conn.execute("DELETE FROM ocr_profiles WHERE scope='team' AND team_id=?", (team_id,))
        conn.execute("DELETE FROM teams WHERE id=?", (team_id,))
    auth.audit(user["id"], _channel(), "team_delete", f"team={team_id}",
               team_id=team_id, resource_type="team", resource_id=team_id)
    return OkOut(message="团队已解散")
