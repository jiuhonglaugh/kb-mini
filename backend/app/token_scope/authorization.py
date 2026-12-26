"""Token 文档授权读写、有效范围回显与授权树。"""
from __future__ import annotations

from fastapi import HTTPException

from ..database import get_db
from .common import current_scope


def set_permissions(user_id: int, token_id: int, doc_ids: list[int]) -> None:
    """整表替换某 token 的文档授权；校验文档都归属该用户。"""
    with get_db() as conn:
        tok = conn.execute(
            "SELECT id FROM api_tokens WHERE id=? AND user_id=?", (token_id, user_id)
        ).fetchone()
        if tok is None:
            raise HTTPException(status_code=404, detail="Token 不存在")
        ids = list({int(d) for d in doc_ids})
        if ids:
            from .. import permissions
            allowed = set(permissions.effective_doc_ids(user_id, "search"))
            if not set(ids).issubset(allowed):
                raise HTTPException(status_code=400, detail="授权列表含当前用户无权访问的文档")
        conn.execute("DELETE FROM token_doc_permissions WHERE token_id=?", (token_id,))
        if ids:
            conn.executemany(
                "INSERT INTO token_doc_permissions(token_id, doc_id) VALUES(?,?)",
                [(token_id, d) for d in ids],
            )
    # 若当前请求正处于该 token 的作用域，刷新缓存
    scope = current_scope()
    if scope is not None and scope.token_id == token_id:
        scope._doc_ids = set(ids)


def token_summary(user_id: int, token_id: int) -> dict:
    """返回实际有效（Token 白名单 ∩ 人员有效权限）的文档/库/团队数与失效数。"""
    from .. import permissions
    allowed = set(permissions.effective_doc_ids(user_id, "search"))
    with get_db() as conn:
        rows = conn.execute(
            """SELECT DISTINCT p.doc_id, d.kb_id, k.team_id
               FROM token_doc_permissions p
               JOIN documents d ON d.id=p.doc_id
               LEFT JOIN knowledge_bases k ON k.id=d.kb_id
               WHERE p.token_id=?""",
            (token_id,),
        ).fetchall()
    vis = [r for r in rows if int(r["doc_id"]) in allowed]
    team_ids = {int(r["team_id"]) for r in vis if r["team_id"] is not None}
    return {
        "doc_count": len(vis),
        "kb_count": len({int(r["kb_id"]) for r in vis}),
        "team_count": len(team_ids),
        "stale_count": len(rows) - len(vis),
    }


def permissions_out(user_id: int, token_id: int) -> dict:
    """回显 Token 授权；doc_ids/docs 仅为交集后的实际有效范围，另列失效授权供清理。"""
    from .. import permissions
    allowed = set(permissions.effective_doc_ids(user_id, "search"))
    with get_db() as conn:
        rows = conn.execute(
            """SELECT d.id AS doc_id, d.filename, d.kb_id, kb.name AS kb_name,
                      kb.team_id, t.name AS team_name
               FROM token_doc_permissions p
               JOIN documents d ON d.id=p.doc_id
               LEFT JOIN knowledge_bases kb ON kb.id=d.kb_id
               LEFT JOIN teams t ON t.id=kb.team_id
               WHERE p.token_id=? ORDER BY kb.name, d.filename""",
            (token_id,),
        ).fetchall()
    docs: list[dict] = []
    stale: list[dict] = []
    for r in rows:
        item = {
            "doc_id": int(r["doc_id"]),
            "filename": r["filename"],
            "kb_id": int(r["kb_id"]),
            "kb_name": r["kb_name"] or "",
            "team_id": int(r["team_id"]) if r["team_id"] is not None else None,
            "team_name": r["team_name"] if r["team_id"] is not None else "个人空间",
        }
        (docs if int(r["doc_id"]) in allowed else stale).append(item)
    team_ids = sorted({d["team_id"] for d in docs if d["team_id"] is not None})
    return {
        "doc_ids": [d["doc_id"] for d in docs],
        "docs": docs,
        "stale_doc_ids": [d["doc_id"] for d in stale],
        "stale_docs": stale,
        "team_ids": team_ids,
        "team_count": len(team_ids),
        "kb_count": len({d["kb_id"] for d in docs}),
    }


def doc_tree(user_id: int) -> list[dict]:
    """团队→多库→文档三层授权树，只列当前用户有效可见的文档。

    每个库回显用户有效访问档位与下载开关，便于前端呈现
    「Token 白名单 ∩ 人员有效权限」后的真实可访问范围。
    """
    from .. import permissions
    vis = set(permissions.accessible_kb_ids(user_id))
    allowed = set(permissions.effective_doc_ids(user_id, "search"))
    if not vis:
        return []
    marks = ",".join("?" for _ in vis)
    with get_db() as conn:
        rows = conn.execute(
            f"""SELECT k.id AS kb_id, k.name AS kb_name, k.team_id,
                       t.name AS team_name,
                       d.id AS doc_id, d.filename
                FROM knowledge_bases k
                LEFT JOIN teams t ON t.id=k.team_id
                LEFT JOIN documents d ON d.kb_id=k.id AND d.user_id=k.user_id
                WHERE k.id IN ({marks}) ORDER BY k.id DESC, d.id DESC""",
            list(vis),
        ).fetchall()
    groups: dict[int, dict] = {}
    kbs: dict[int, dict] = {}
    for r in rows:
        kid = int(r["kb_id"])
        tid = int(r["team_id"]) if r["team_id"] is not None else 0
        if tid not in groups:
            groups[tid] = {
                "team_id": tid or None,
                "team_name": r["team_name"] if tid else "个人空间",
                "scope_key": f"team:{tid}" if tid else "personal",
                "kbs": [],
            }
        if kid not in kbs:
            acc = permissions.effective_access(user_id, kid)
            kbs[kid] = {
                "kb_id": kid,
                "kb_name": r["kb_name"],
                "team_id": tid or None,
                "access_level": acc["level"],
                "allow_download": acc["allow_download"],
                "can_search": acc["can_search"],
                "can_read": acc["can_read"],
                "can_download": acc["can_download"],
                "docs": [],
            }
            groups[tid]["kbs"].append(kbs[kid])
        if r["doc_id"] is not None and int(r["doc_id"]) in allowed:
            kbs[kid]["docs"].append({"doc_id": int(r["doc_id"]), "filename": r["filename"]})
    # 个人空间在前，团队按 id 倒序
    return sorted(groups.values(), key=lambda g: (g["team_id"] is not None, -(g["team_id"] or 0)))
