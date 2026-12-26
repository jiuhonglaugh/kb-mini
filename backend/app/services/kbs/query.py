"""知识库服务：列表与单库查询。"""
from __future__ import annotations

from fastapi import HTTPException

from ... import auth, permissions, token_scope
from ...database import get_db
from ..common import _kb_out
from .common import _KB_SELECT


def list_kbs(user_id: int) -> list[dict]:
    vis = permissions.visible_kb_ids(user_id)
    if not vis:
        return []
    marks = ",".join("?" for _ in vis)
    with get_db() as conn:
        rows = conn.execute(
            _KB_SELECT + f" WHERE k.id IN ({marks}) ORDER BY k.id DESC", vis
        ).fetchall()
    return [_kb_out(dict(r)) for r in rows]


def get_kb(user_id: int, kb_id: int) -> dict:
    with get_db() as conn:
        row = conn.execute(_KB_SELECT + " WHERE k.id=?", (kb_id,)).fetchone()
    if row is None:
        auth.audit(
            user_id, token_scope.current_channel(), "access_denied",
            f"get_kb kb={kb_id}", status="denied",
        )
        raise HTTPException(status_code=404, detail="知识库不存在")
    permissions.require_kb_access(user_id, kb_id, "search")
    return _kb_out(dict(row))
