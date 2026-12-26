"""空间维度（审计 / Dashboard / 反馈共用）：范围解析、SQL 条件、空间内库与活动用户。"""
from __future__ import annotations

from fastapi import HTTPException

from ..database import get_db
from .common import is_admin
from .kb_access import visible_kb_ids
from .users import get_team, get_team_role


# ---------- 空间维度（审计 / Dashboard 共用） ----------
def resolve_scope(user: dict, scope: str | None) -> dict:
    """解析统计与审计的空间范围。

    - personal（默认）：本人个人空间
    - team:<id>：指定团队；成员可看自己的记录，团队 owner/admin 或管理员可看全团队
    - all：全系统，仅管理员可用
    """
    s = (scope or "personal").strip()
    uid = int(user["id"])
    admin = is_admin(user)
    if s in ("", "personal"):
        return {"mode": "personal", "scope": "personal", "team_id": None, "can_view_all": False}
    if s == "all":
        if not admin:
            raise HTTPException(status_code=403, detail="仅系统管理员可查看全系统数据")
        return {"mode": "all", "scope": "all", "team_id": None, "can_view_all": True}
    if s.startswith("team:"):
        try:
            tid = int(s.split(":", 1)[1])
        except ValueError:
            raise HTTPException(status_code=400, detail="团队范围格式无效")
        if get_team(tid) is None:
            raise HTTPException(status_code=404, detail="团队不存在")
        role = get_team_role(uid, tid)
        if role is None and not admin:
            raise HTTPException(status_code=403, detail="无权查看该团队数据")
        can_view_all = admin or role in ("owner", "admin")
        return {
            "mode": "team", "scope": f"team:{tid}", "team_id": tid,
            "can_view_all": can_view_all,
        }
    raise HTTPException(status_code=400, detail="空间范围无效")


def audit_scope_clause(info: dict, uid: int, alias: str = "a") -> tuple[str, list]:
    """生成审计日志的空间范围 WHERE 条件（调用方需 LEFT JOIN knowledge_bases k）。"""
    mode = info["mode"]
    conds: list[str] = []
    args: list[object] = []
    if mode == "personal":
        conds.append(f"COALESCE(NULLIF({alias}.team_id,0), k.team_id, 0)=0")
        conds.append(f"{alias}.user_id=?")
        args.append(uid)
    elif mode == "team":
        tid = int(info["team_id"])
        conds.append(
            f"({alias}.team_id=? OR k.team_id=? "
            f"OR {alias}.kb_id IN (SELECT id FROM knowledge_bases WHERE team_id=?))"
        )
        args.extend([tid, tid, tid])
        if not info["can_view_all"]:
            conds.append(f"{alias}.user_id=?")
            args.append(uid)
    return " AND ".join(conds), args


def scope_kb_ids(user: dict, info: dict) -> list[int]:
    """当前空间范围内该用户可见的知识库 id。"""
    uid = int(user["id"])
    mode = info["mode"]
    if mode == "all" and is_admin(user):
        with get_db() as conn:
            return [int(r["id"]) for r in conn.execute("SELECT id FROM knowledge_bases").fetchall()]
    vis = visible_kb_ids(uid)
    if mode == "personal":
        with get_db() as conn:
            team_kbs = {
                int(r["id"])
                for r in conn.execute(
                    "SELECT id FROM knowledge_bases WHERE team_id IS NOT NULL"
                ).fetchall()
            }
        return [k for k in vis if k not in team_kbs]
    if mode == "team":
        tid = int(info["team_id"])
        with get_db() as conn:
            team_kbs = {
                int(r["id"])
                for r in conn.execute(
                    "SELECT id FROM knowledge_bases WHERE team_id=?", (tid,)
                ).fetchall()
            }
        return [k for k in vis if k in team_kbs]
    return vis


def common_team_id(kb_ids: list[int] | None = None, kb_id: int | None = None) -> int:
    """若涉及的知识库全部属于同一团队，返回该 team_id，否则 0（跨团队/个人/跨库）。"""
    ids = [int(x) for x in (kb_ids or []) if int(x) > 0]
    if kb_id is not None and int(kb_id) > 0 and int(kb_id) not in ids:
        ids.append(int(kb_id))
    if not ids:
        return 0
    marks = ",".join("?" for _ in ids)
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT DISTINCT team_id FROM knowledge_bases WHERE id IN ({marks})", ids
        ).fetchall()
    tids = {int(r["team_id"]) for r in rows if r["team_id"] is not None}
    return next(iter(tids)) if len(tids) == 1 else 0


def scope_activity_user_ids(user: dict, info: dict) -> list[int] | None:
    """当前空间范围内的活动用户 id；None 表示不限用户（管理员全系统）。"""
    uid = int(user["id"])
    mode = info["mode"]
    if mode == "personal":
        return [uid]
    if mode == "team":
        with get_db() as conn:
            return [
                int(r["user_id"])
                for r in conn.execute(
                    "SELECT user_id FROM team_members WHERE team_id=?", (info["team_id"],)
                ).fetchall()
            ]
    return None if is_admin(user) else [uid]


# ---------- 全局空间选择器（/api/me/scopes） ----------
def scope_options(user: dict) -> list[dict]:
    """当前用户可选的空间范围列表（前端全局范围选择器用，Dashboard / 审计 / 反馈共用）。

    - 所有登录用户都有「个人空间」；
    - 所在或创建的团队各一项（管理员列出全部团队）；
    - 管理员额外有「全部空间」。
    """
    from ..routers import team_router

    admin = is_admin(user)
    items: list[dict] = [{"scope": "personal", "label": "个人空间", "team_id": None, "role": ""}]
    # 「全部空间」固定排在个人空间之后、各团队之前
    if admin:
        items.append({"scope": "all", "label": "全部空间", "team_id": None, "role": ""})
    for t in team_router._teams_of(user, all_teams=admin):
        items.append({
            "scope": f"team:{t['id']}",
            "label": t["name"],
            "team_id": t["id"],
            "role": t.get("my_role") or "",
        })
    return items


def default_scope(user: dict) -> str:
    """默认空间：管理员看全部，其他用户看个人。"""
    return "all" if is_admin(user) else "personal"
