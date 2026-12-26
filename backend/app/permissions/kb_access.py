"""知识库与文档访问判定：可见范围、有效档位、库级/文档级 ACL、授权管理权。"""
from __future__ import annotations

from fastapi import HTTPException

from ..database import get_db
from .common import (
    RANK,
    ROLE_FLOOR_LEVEL,
    ROLE_MAX_LEVEL,
    _cached,
    _deny,
    is_admin,
    min_level,
    norm_level,
)
from .users import get_team_role


def visible_kb_ids(user_id: int) -> list[int]:
    """返回当前用户可见的知识库 id（个人库 + 有权限的团队库）。"""
    return _cached(("vkb", int(user_id)), lambda: _compute_visible_kb_ids(int(user_id)))


def accessible_kb_ids(user_id: int) -> list[int]:
    """可直接访问的知识库范围（点开某个库 / 检索指定库 / Token 授权树）。

    在「日常可见」基础上，系统管理员额外获得所有团队知识库的兜底访问权
    （仍不含他人个人知识库）。列表展示用 visible_kb_ids，避免管理员的知识库页
    被全站数据淹没；这里的宽范围只用于确实要操作某个团队库的链路。
    """
    uid = int(user_id)
    return _cached(("akb", uid), lambda: _compute_accessible_kb_ids(uid))


def _compute_accessible_kb_ids(uid: int) -> list[int]:
    vis = list(visible_kb_ids(uid))
    with get_db() as conn:
        row = conn.execute("SELECT is_admin FROM users WHERE id=?", (uid,)).fetchone()
        if not (row and row["is_admin"]):
            return vis
        extra = [int(r["id"]) for r in conn.execute(
            "SELECT id FROM knowledge_bases WHERE team_id IS NOT NULL ORDER BY id DESC"
        ).fetchall()]
    seen = set(vis)
    return vis + [k for k in extra if k not in seen]


def _compute_visible_kb_ids(uid: int) -> list[int]:
    """当前用户「日常可见」的知识库：自己的库 + 所属团队的库 + 被单独授权的库。

    系统管理员**不再**在这里拿到全库列表（旧实现直接返回所有 knowledge_bases）：
    否则「知识库」页会混进他人个人库、以及自己并未加入的团队库，既看不清也不是
    管理员该待的地方。管理员对「所有团队库」的兜底管理走「团队与权限」页
    （/api/teams?all=true → /api/teams/{id}/kbs），那里能看到全部团队并接管；
    对单个库的兜底访问权限仍由 _kb_access 的 admin 分支保证（直达链接 / 团队页
    点开照常可读可管），只是不再铺到日常列表里。
    """
    with get_db() as conn:
        rows = conn.execute(
            """SELECT k.id, k.user_id, k.team_id, k.owner_id, k.visibility, k.default_access
               FROM knowledge_bases k
               WHERE k.user_id = ? OR k.owner_id = ? OR k.team_id IN (
                   SELECT team_id FROM team_members WHERE user_id = ?
               ) OR EXISTS (SELECT 1 FROM kb_acl a WHERE a.kb_id = k.id AND a.user_id = ?)
               OR EXISTS (SELECT 1 FROM doc_acl da JOIN documents d ON d.id=da.doc_id
                          WHERE d.kb_id=k.id AND da.user_id=?)
               ORDER BY k.id DESC""",
            (uid, uid, uid, uid, uid),
        ).fetchall()
    out = []
    for r in rows:
        acc = _kb_access(uid, dict(r))
        if _action_allowed(acc["level"], acc["allow_download"], "search") or effective_doc_ids(uid, "search", [int(r["id"])]):
            out.append(int(r["id"]))
    return out


def _kb_access(user_id: int, kb: dict) -> dict:
    """计算用户在某库上的基础档位与下载开关（不含文档级覆盖）。"""
    uid = int(user_id)
    owner = int(kb.get("owner_id") or kb["user_id"])
    if kb.get("team_id") is None:
        if uid == owner:
            return {"level": "manage", "allow_download": True, "source": "personal_owner"}
        return {"level": "none", "allow_download": False, "source": "personal_other"}

    team_id = int(kb["team_id"])
    if uid == owner:
        return {"level": "manage", "allow_download": True, "source": "kb_owner"}

    role = get_team_role(uid, team_id)
    # 系统管理员兜底可见/可接管：避免团队列表里能看到库、点进去却 404
    with get_db() as conn:
        admin_row = conn.execute("SELECT is_admin FROM users WHERE id=?", (uid,)).fetchone()
    if admin_row and admin_row["is_admin"]:
        return {"level": "manage", "allow_download": True, "source": "admin"}

    role_key = role or "guest"
    cap = ROLE_MAX_LEVEL.get(role_key, "none")
    visibility = kb.get("visibility") or "team"
    if visibility in ("private", "restricted"):
        base = "none"
    else:
        base = norm_level(kb.get("default_access"), "read")
        # 角色保底档位：编辑/管理员/所有者可编辑，不再被库默认 read 压成只读；
        # 库默认 explicitly none（仅点名授权）时不抬高，保持白名单语义。
        floor = ROLE_FLOOR_LEVEL.get(role_key, "none")
        if base != "none" and RANK.get(floor, 0) > RANK.get(base, 0):
            base = floor
    level = min_level(base, cap)

    download = None
    with get_db() as conn:
        acl = conn.execute(
            "SELECT access_level, allow_download FROM kb_acl WHERE kb_id=? AND user_id=?",
            (kb["id"], uid),
        ).fetchone()
    if acl:
        # 库级 ACL 只能收紧或在同一角色上限内调整，不能把 viewer 提权成 manage
        level = min_level(norm_level(acl["access_level"], "none"), cap)
        download = None if acl["allow_download"] is None else bool(acl["allow_download"])
    if download is None:
        download = RANK.get(level, 0) >= RANK["edit"]
    return {"level": level, "allow_download": download, "source": f"team:{role or 'guest'}"}


def _action_allowed(level: str, allow_download: bool, action: str) -> bool:
    rank = RANK.get(level, 0)
    if action == "search":
        return rank >= RANK["snippet"]
    if action == "read":
        return rank >= RANK["read"]
    if action == "download":
        return rank >= RANK["read"] and bool(allow_download)
    if action == "edit":
        return rank >= RANK["edit"]
    if action == "manage":
        return rank >= RANK["manage"]
    return False


def effective_access(user_id: int, kb_id: int, doc_id: int | None = None) -> dict:
    """返回用户对某库/某文档的有效权限集合。"""
    with get_db() as conn:
        row = conn.execute("SELECT * FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone()
    if row is None:
        return {"level": "none", "allow_download": False, "can_search": False,
                "can_read": False, "can_download": False, "can_edit": False,
                "can_manage": False, "can_manage_acl": False, "source": "missing"}
    kb = dict(row)
    acc = _kb_access(user_id, kb)
    level, download, source = acc["level"], acc["allow_download"], acc["source"]

    # 文档级 ACL 只对普通团队成员生效；库创建者/管理员不被自己的例外规则降权
    if doc_id is not None and source not in ("personal_owner", "kb_owner", "admin"):
        with get_db() as conn:
            da = conn.execute(
                "SELECT access_level, allow_download FROM doc_acl WHERE doc_id=? AND user_id=?",
                (doc_id, int(user_id)),
            ).fetchone()
        if da:
            # 文档级例外可特批查看/下载，但最高不超过 edit，禁止借文档 ACL 提权到 manage
            level = min_level(norm_level(da["access_level"], "none"), "edit")
            if da["allow_download"] is not None:
                download = bool(da["allow_download"])
            source += "+doc_acl"

    return {
        "level": level,
        "allow_download": download,
        "can_search": _action_allowed(level, download, "search"),
        "can_read": _action_allowed(level, download, "read"),
        "can_download": _action_allowed(level, download, "download"),
        "can_edit": _action_allowed(level, download, "edit"),
        "can_manage": _action_allowed(level, download, "manage"),
        "can_manage_acl": _action_allowed(level, download, "manage"),
        "source": source,
    }


def _denied_status(action: str) -> int:
    # 读/检索/下载越权按不存在处理，防枚举；写/管理越权明确 403
    return 403 if action in ("edit", "manage") else 404


def require_kb_access(user_id: int, kb_id: int, action: str = "read") -> dict:
    acc = effective_access(user_id, kb_id)
    if not _action_allowed(acc["level"], acc["allow_download"], action):
        # 白名单模式：库级默认 none，但文档级 ACL 可能单独放行了若干文档
        if action in ("search", "read") and effective_doc_ids(user_id, action, [kb_id]):
            return acc
        _deny(user_id, action, f"kb={kb_id} action={action}", kb_id=kb_id, resource_type="kb", resource_id=kb_id)
        raise HTTPException(status_code=_denied_status(action),
                            detail="无编辑权限" if action == "edit" else "知识库不存在")
    return acc


def require_doc_access(user_id: int, doc_id: int, action: str = "read") -> dict:
    """文档级强制判定；无权一律写 denied 审计，读/下载按不存在处理防猜测 id 绕过。"""
    from .. import token_scope
    # API Token 文档白名单（MCP / REST Token 场景），与团队权限同时生效
    if not token_scope.doc_allowed(user_id, doc_id):
        _deny(user_id, action, f"doc={doc_id} action={action} token_scope",
              resource_type="doc", resource_id=doc_id)
        raise HTTPException(status_code=404, detail="文档不存在")
    with get_db() as conn:
        row = conn.execute(
            "SELECT d.id, d.kb_id, d.user_id, d.filename, k.team_id "
            "FROM documents d LEFT JOIN knowledge_bases k ON k.id=d.kb_id WHERE d.id=?",
            (doc_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    acc = effective_access(user_id, int(row["kb_id"]), doc_id)
    if not _action_allowed(acc["level"], acc["allow_download"], action):
        _deny(
            user_id, action, f"doc={doc_id} action={action}",
            kb_id=int(row["kb_id"]), team_id=int(row["team_id"] or 0),
            resource_type="doc", resource_id=doc_id,
        )
        raise HTTPException(status_code=_denied_status(action),
                            detail="无编辑权限" if action == "edit" else "文档不存在")
    return acc


def effective_doc_ids(user_id: int, action: str = "search", kb_ids: list[int] | None = None) -> list[int]:
    """返回用户在可见范围内满足 action 的全部文档 id。"""
    key = ("docs", int(user_id), action, tuple(kb_ids) if kb_ids is not None else None)
    return _cached(key, lambda: _compute_effective_doc_ids(int(user_id), action, kb_ids))


def _compute_effective_doc_ids(uid: int, action: str, kb_ids: list[int] | None) -> list[int]:
    with get_db() as conn:
        rows = conn.execute(
            """SELECT d.id, d.kb_id, k.user_id AS kb_owner, k.team_id, k.owner_id,
                      k.visibility, k.default_access,
                      ka.access_level AS kb_acl_level, ka.allow_download AS kb_acl_dl,
                      da.access_level AS doc_acl_level, da.allow_download AS doc_acl_dl
               FROM documents d
               JOIN knowledge_bases k ON k.id = d.kb_id
               LEFT JOIN kb_acl ka ON ka.kb_id = k.id AND ka.user_id = ?
               LEFT JOIN doc_acl da ON da.doc_id = d.id AND da.user_id = ?
               WHERE d.user_id = k.user_id""",
            (uid, uid),
        ).fetchall()
    kb_cache: dict[int, dict] = {}
    out: list[int] = []
    for r in rows:
        kid = int(r["kb_id"])
        if kb_ids is not None and kid not in kb_ids:
            continue
        if kid not in kb_cache:
            kb_cache[kid] = _kb_access(uid, dict(r))
        acc = kb_cache[kid]
        level, download = acc["level"], acc["allow_download"]
        if r["doc_acl_level"] and acc["source"] not in ("personal_owner", "kb_owner", "admin"):
            level = min_level(norm_level(r["doc_acl_level"], "none"), "edit")
            if r["doc_acl_dl"] is not None:
                download = bool(r["doc_acl_dl"])
        if _action_allowed(level, download, action):
            out.append(int(r["id"]))
    return out


def can_manage_kb_acl(user: dict | int, kb_id: int) -> bool:
    """授权权：库创建者（或管理员在接管场景）可管理该库 ACL。"""
    uid = int(user["id"]) if isinstance(user, dict) else int(user)
    admin = is_admin(user) if isinstance(user, dict) else False
    with get_db() as conn:
        row = conn.execute("SELECT owner_id, user_id FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone()
    if row is None:
        return False
    return uid == int(row["owner_id"] or row["user_id"]) or admin


def require_manage_kb_acl(user: dict, kb_id: int) -> None:
    if not can_manage_kb_acl(user, kb_id):
        uid = user["id"] if isinstance(user, dict) else int(user)
        _deny(uid, "acl_change", f"kb={kb_id}", kb_id=kb_id,
              resource_type="kb", resource_id=kb_id)
        raise HTTPException(status_code=403, detail="仅该知识库创建者或管理员可管理权限")


def kb_owner_id(user_id: int, kb_id: int) -> int:
    """团队库的数据归属 id（documents/chunks.user_id），个人库即 user_id。"""
    with get_db() as conn:
        row = conn.execute("SELECT user_id FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone()
    return int(row["user_id"]) if row else int(user_id)
