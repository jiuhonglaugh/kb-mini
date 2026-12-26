"""用户与团队身份判定：只读用户、系统能力、管理范围、团队角色查询。"""
from __future__ import annotations

from fastapi import HTTPException

from .. import auth
from ..database import get_db
from .common import CAPABILITIES, _channel, is_admin


def is_readonly_user(user: dict) -> bool:
    """只读用户：非管理员，且当前没有任何可写入资源。

    判定口径（任一满足即非只读）：
    - 是系统管理员；
    - 拥有任意知识库（个人库或自建团队库，即库的创建者/所有者）；
    - 在任意团队中是 owner / admin / editor / contributor；
    - 具备 team.create 能力（可建团队并成为 owner）。
    只读用户在前端隐藏「解析与切块」菜单，后端拒绝切块/解析方法的写操作。
    """
    if is_admin(user):
        return False
    uid = int(user["id"])
    with get_db() as conn:
        if conn.execute(
            "SELECT 1 FROM knowledge_bases WHERE owner_id=? OR (team_id IS NULL AND user_id=?) LIMIT 1",
            (uid, uid),
        ).fetchone():
            return False
        if conn.execute(
            "SELECT 1 FROM team_members WHERE user_id=? AND role IN ('owner','admin','editor','contributor') LIMIT 1",
            (uid,),
        ).fetchone():
            return False
        if conn.execute(
            "SELECT 1 FROM user_capabilities WHERE user_id=? AND capability='team.create' AND scope_type='global' LIMIT 1",
            (uid,),
        ).fetchone():
            return False
    return True


def require_developer(user: dict, action: str = "develop") -> None:
    """解析与切块（自定义切块/解析方法开发）仅对非只读用户开放。"""
    if not is_readonly_user(user):
        return
    auth.audit(
        user["id"], _channel(), "access_denied", f"chunk_dev {action}",
        status="denied", capability="chunk.dev",
    )
    raise HTTPException(status_code=403, detail="只读用户不可使用解析与切块功能")


def global_capabilities(user: dict) -> list[str]:
    """返回用户的全局系统能力 key 列表（供前端菜单与表单判定，不含团队定向授权）。"""
    if is_admin(user):
        return list(CAPABILITIES.keys())
    with get_db() as conn:
        rows = conn.execute(
            "SELECT DISTINCT capability FROM user_capabilities WHERE user_id=? AND scope_type='global'",
            (int(user["id"]),),
        ).fetchall()
    return [r["capability"] for r in rows]


def has_capability(user: dict, capability: str, scope: tuple[str, int] | None = None) -> bool:
    """系统能力判定（全局能力，只有管理员可授）。scope 参数保留兼容，不再按团队定向授权。"""
    if is_admin(user):
        return True
    if capability not in CAPABILITIES:
        return False
    uid = int(user["id"])
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM user_capabilities WHERE user_id=? AND capability=? AND scope_type='global'",
            (uid, capability),
        ).fetchone()
    return row is not None


def team_allows_kb_create(team_id: int) -> bool:
    """团队级开关：是否允许本团队 owner/admin 创建团队知识库（系统管理员可改）。"""
    with get_db() as conn:
        row = conn.execute(
            "SELECT allow_kb_create FROM teams WHERE id=?", (int(team_id),)
        ).fetchone()
    return bool(row["allow_kb_create"]) if row is not None else False


def can_create_team_kb(user: dict, team_id: int) -> bool:
    """创建团队知识库：系统管理员恒可；团队 owner/admin 且团队开关开启时可。"""
    if is_admin(user):
        return True
    if get_team_role(int(user["id"]), int(team_id)) not in ("owner", "admin"):
        return False
    return team_allows_kb_create(int(team_id))


def require_team_kb_create(user: dict, team_id: int) -> None:
    if can_create_team_kb(user, team_id):
        return
    if get_team_role(int(user["id"]), int(team_id)) not in ("owner", "admin"):
        detail = "仅团队 owner/admin 可在本团队创建知识库"
    else:
        detail = "本团队未开放「创建知识库」，请联系系统管理员开启"
    auth.audit(user["id"], _channel(), "access_denied", f"team={team_id} team_kb.create",
               status="denied", team_id=int(team_id), resource_type="team", resource_id=int(team_id))
    raise HTTPException(status_code=403, detail=detail)


def _descendant_user_ids(uid: int) -> list[int]:
    """created_by 关系树中 uid 的全部后代用户 id（不含自己）。"""
    with get_db() as conn:
        rows = conn.execute("SELECT id, created_by FROM users").fetchall()
    children: dict[int, list[int]] = {}
    for r in rows:
        parent = int(r["created_by"] or 0)
        children.setdefault(parent, []).append(int(r["id"]))
    out: list[int] = []
    stack = [int(uid)]
    seen = {int(uid)}
    while stack:
        cur = stack.pop()
        for c in children.get(cur, []):
            if c not in seen:
                seen.add(c)
                out.append(c)
                stack.append(c)
    return out


def managed_user_ids(user: dict) -> list[int]:
    """可管理的用户 id：系统管理员=全部；持 user.manage=自己+创建的用户树；其他=仅自己。"""
    uid = int(user["id"])
    if is_admin(user):
        with get_db() as conn:
            return [int(r["id"]) for r in conn.execute("SELECT id FROM users ORDER BY id")]
    if has_capability(user, "user.manage"):
        return [uid, *_descendant_user_ids(uid)]
    return [uid]


def can_manage_user(actor: dict, target_id: int) -> bool:
    """actor 能否管理 target（改能力/禁用/重置密码/删除）。管理员全局；user.manage 仅自己的子用户。"""
    if is_admin(actor):
        return True
    tid = int(target_id)
    if tid == int(actor["id"]):
        return False
    return has_capability(actor, "user.manage") and tid in _descendant_user_ids(int(actor["id"]))


def audit_visible_user_ids(user: dict) -> list[int]:
    """审计日志可查询的用户集合：管理员=全部；其他已授权用户=本人 + 自己创建的子用户树。

    审计日志为受控权限（audit.view，需管理员授予）；默认仅显示自己的记录，
    拥有子用户的「父用户」可以按用户筛选查看子用户（含多级子用户）的记录。
    """
    uid = int(user["id"])
    if is_admin(user):
        with get_db() as conn:
            return [int(r["id"]) for r in conn.execute("SELECT id FROM users ORDER BY id")]
    return [uid, *_descendant_user_ids(uid)]


def _channel() -> str:
    from .. import token_scope
    return token_scope.current_channel()


def require_capability(user: dict, capability: str, scope: tuple[str, int] | None = None) -> None:
    if not has_capability(user, capability, scope):
        auth.audit(
            user["id"], _channel(), "access_denied",
            f"capability={capability}", status="denied", capability=capability,
        )
        raise HTTPException(status_code=403, detail=f"缺少权限：{CAPABILITIES.get(capability, capability)}")


def get_team_role(user_id: int, team_id: int) -> str | None:
    with get_db() as conn:
        row = conn.execute(
            "SELECT role FROM team_members WHERE team_id=? AND user_id=?", (team_id, user_id)
        ).fetchone()
    return row["role"] if row else None


def get_team(team_id: int) -> dict | None:
    with get_db() as conn:
        row = conn.execute("SELECT * FROM teams WHERE id=?", (team_id,)).fetchone()
    return dict(row) if row else None
