"""团队知识库总览 / 个人库转入团队 / 知识库所有权接管与转让。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, permissions
from ...database import get_db
from ...schemas import KBOwnershipIn
from .common import _channel, _team_or_404

router = APIRouter()


# ---------- 团队知识库总览 / 个人库转入 / 所有权接管 ----------
@router.get("/teams/{team_id}/kbs")
def list_team_kbs(team_id: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    if permissions.get_team_role(user["id"], team_id) is None and not permissions.is_admin(user):
        raise HTTPException(status_code=403, detail="不是该团队成员")
    with get_db() as conn:
        rows = conn.execute(
            """SELECT k.id, k.name, k.description, k.owner_id, k.visibility, k.default_access,
                      k.default_allow_download, k.created_at, u.username AS owner_name,
                      (SELECT COUNT(*) FROM documents d WHERE d.kb_id=k.id) AS doc_count,
                      (SELECT COUNT(*) FROM chunks c WHERE c.kb_id=k.id) AS chunk_count
               FROM knowledge_bases k LEFT JOIN users u ON u.id=k.owner_id
               WHERE k.team_id=? ORDER BY k.id DESC""",
            (team_id,),
        ).fetchall()
    items = []
    for r in rows:
        d = dict(r)
        eff = permissions.effective_access(user["id"], int(d["id"]))
        d["effective_access"] = eff
        items.append(d)
    return {"items": items}


@router.post("/teams/{team_id}/kbs/{kb_id}/import")
def import_kb_to_team(team_id: int, kb_id: int, user=Depends(auth.current_user)):
    _team_or_404(team_id)
    team = _team_or_404(team_id)
    user_row = auth.get_user_by_id(user["id"])
    permissions.require_team_kb_create(dict(user_row), team_id)
    default_access = permissions.norm_level(team.get("default_kb_access"), "read")
    with get_db() as conn:
        kb = conn.execute("SELECT * FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone()
        if kb is None:
            raise HTTPException(status_code=404, detail="知识库不存在")
        if int(kb["owner_id"] or kb["user_id"]) != int(user["id"]) and not permissions.is_admin(user):
            raise HTTPException(status_code=403, detail="仅知识库创建者或管理员可转入团队")
        if kb["team_id"] is not None:
            raise HTTPException(status_code=409, detail="该知识库已属于团队，不能重复转入")
        dup = conn.execute(
            "SELECT 1 FROM knowledge_bases WHERE team_id=? AND name=? AND id<>?",
            (team_id, kb["name"], kb_id),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="团队内已有同名知识库，请先改名")
        conn.execute(
            """UPDATE knowledge_bases
               SET team_id=?, scope_key=?, visibility='team', default_access=?,
                   default_allow_download=0, owner_id=COALESCE(owner_id, user_id)
               WHERE id=?""",
            (team_id, f"t:{team_id}", default_access, kb_id),
        )
        # 统一文档/切块数据归属为库创建者，确保成员列表、检索、下载链路一致
        owner_id = int(kb["owner_id"] or kb["user_id"])
        conn.execute("UPDATE documents SET user_id=? WHERE kb_id=? AND user_id<>?", (owner_id, kb_id, owner_id))
        conn.execute("UPDATE chunks SET user_id=? WHERE kb_id=? AND user_id<>?", (owner_id, kb_id, owner_id))
        permissions.clear_cache()
    auth.audit(user["id"], _channel(), "kb_import_team", f"kb={kb_id} team={team_id}",
               kb_id=kb_id, team_id=team_id, resource_type="kb", resource_id=kb_id)
    return {"ok": True, "kb_id": kb_id, "default_access": default_access, "default_allow_download": False}


@router.post("/kbs/{kb_id}/ownership")
def transfer_kb_ownership(kb_id: int, payload: KBOwnershipIn, user=Depends(auth.current_user)):
    """管理员专用：创建者离岗时接管/转让知识库授权权（不搬移数据行）。"""
    auth.require_admin(user)
    target = auth.get_user_by_id(payload.to_user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="目标用户不存在")
    with get_db() as conn:
        kb = conn.execute("SELECT * FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone()
        if kb is None:
            raise HTTPException(status_code=404, detail="知识库不存在")
        from_uid = int(kb["owner_id"] or kb["user_id"])
        conn.execute("UPDATE knowledge_bases SET owner_id=? WHERE id=?", (payload.to_user_id, kb_id))
        conn.execute(
            """INSERT INTO kb_ownership_logs(kb_id, from_user, to_user, operator, reason)
               VALUES(?,?,?,?,?)""",
            (kb_id, from_uid, payload.to_user_id, user["id"], payload.reason.strip()),
        )
    auth.audit(user["id"], _channel(), "kb_ownership_transfer",
               f"kb={kb_id} from={from_uid} to={payload.to_user_id}",
               kb_id=kb_id, team_id=int(kb["team_id"] or 0),
               resource_type="kb", resource_id=kb_id)
    return {"ok": True}
