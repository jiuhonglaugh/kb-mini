"""团队路由共用的鉴权与序列化辅助（原 team_router.py 头部提取）。"""
from __future__ import annotations

from fastapi import HTTPException

from ... import auth, permissions, token_scope
from ...database import get_db


def _channel() -> str:
    return token_scope.current_channel()


def _team_or_404(team_id: int) -> dict:
    t = permissions.get_team(team_id)
    if t is None:
        raise HTTPException(status_code=404, detail="团队不存在")
    return t


def _require_team_admin_or_owner(user: dict, team_id: int) -> None:
    if permissions.is_admin(user):
        return
    role = permissions.get_team_role(user["id"], team_id)
    if role not in ("owner", "admin"):
        auth.audit(user["id"], _channel(), "access_denied", f"team={team_id} require owner/admin",
                   status="denied", team_id=team_id, resource_type="team", resource_id=team_id)
        raise HTTPException(status_code=403, detail="仅团队 owner/admin 或系统管理员可执行此操作")


def _teams_of(user: dict, all_teams: bool = False) -> list[dict]:
    with get_db() as conn:
        if all_teams and permissions.is_admin(user):
            rows = conn.execute("SELECT * FROM teams ORDER BY id DESC").fetchall()
        else:
            rows = conn.execute(
                """SELECT t.* FROM teams t
                   LEFT JOIN team_members m ON m.team_id=t.id AND m.user_id=?
                   WHERE m.user_id IS NOT NULL OR t.creator_id=? ORDER BY t.id DESC""",
                (user["id"], user["id"]),
            ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        with get_db() as conn:
            d["member_count"] = conn.execute(
                "SELECT COUNT(*) FROM team_members WHERE team_id=?", (d["id"],)
            ).fetchone()[0]
            d["kb_count"] = conn.execute(
                "SELECT COUNT(*) FROM knowledge_bases WHERE team_id=?", (d["id"],)
            ).fetchone()[0]
            role = conn.execute(
                "SELECT role FROM team_members WHERE team_id=? AND user_id=?",
                (d["id"], user["id"]),
            ).fetchone()
        d["my_role"] = role["role"] if role else ("admin" if permissions.is_admin(user) else "")
        d["can_create_kb"] = permissions.can_create_team_kb(user, d["id"])
        d["can_manage_members"] = permissions.is_admin(user) or d["my_role"] in ("owner", "admin")
        d["allow_kb_create"] = bool(d.get("allow_kb_create", 1))
        out.append(d)
    return out
