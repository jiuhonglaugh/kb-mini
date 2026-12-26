"""给 services 层的强制过滤辅助：文档与知识库范围收敛（fail-closed）。"""
from __future__ import annotations

from ..database import get_db
from .common import current_scope


def scoped_doc_ids(
    user_id: int, requested: list[int] | None = None
) -> tuple[bool, list[int] | None]:
    """返回 (受限, 有效doc_ids)。

    始终叠加团队权限可见范围（permissions.effective_doc_ids）；若还存在 API Token
    作用域，则再取交集。交集为空时返回 (True, [])；调用方必须短路成空结果，
    不可把 [] 传给 vectorstore（那里空=全部）。
    """
    from .. import permissions
    scope = current_scope()
    perm_allowed = set(permissions.effective_doc_ids(user_id, "search"))
    if scope is None:
        allowed = perm_allowed
    else:
        if scope.user_id != int(user_id):  # fail-closed
            return True, []
        allowed = perm_allowed & scope.doc_ids()
    if requested is None:
        return True, sorted(allowed)
    req = {int(d) for d in requested}
    return True, [d for d in req if d in allowed]


def doc_allowed(user_id: int, doc_id: int) -> bool:
    from .. import permissions
    scope = current_scope()
    perm_allowed = set(permissions.effective_doc_ids(user_id, "search"))
    if int(doc_id) not in perm_allowed:
        return False
    if scope is None:
        return True
    if scope.user_id != int(user_id):
        return False
    return int(doc_id) in scope.doc_ids()


def scoped_kb_ids(user_id: int, kb_ids: list[int] | None) -> list[int] | None:
    """按"是否含授权文档"过滤库列表；先按团队权限可见库收敛，再按 token 交集过滤。"""
    from .. import permissions
    scope = current_scope()
    vis_kbs = set(permissions.accessible_kb_ids(user_id))
    if kb_ids is not None:
        vis_kbs &= {int(k) for k in kb_ids}
    if scope is None:
        return sorted(vis_kbs)
    if scope.user_id != int(user_id):
        return []
    allowed = scope.doc_ids()
    if not allowed:
        return []
    marks = ",".join("?" for _ in allowed)
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT DISTINCT kb_id FROM documents WHERE id IN ({marks})",
            list(allowed),
        ).fetchall()
    ok = {int(r["kb_id"]) for r in rows}
    return [k for k in vis_kbs if k in ok]
