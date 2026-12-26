"""切块方法分组：列表、保存与删除（仅允许删除空分组）。"""
from __future__ import annotations

from fastapi import HTTPException

from ...database import get_db


def list_chunk_method_groups(user_id: int) -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id,name,sort_order FROM chunk_method_groups WHERE user_id=? ORDER BY sort_order ASC, rowid ASC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def save_chunk_method_group(user_id: int, payload: dict) -> dict:
    gid = str(payload.get("id") or "").strip()
    if not gid:
        raise HTTPException(status_code=400, detail="分组 id 不能为空")
    if gid == "__builtin__":
        raise HTTPException(status_code=400, detail="该分组为系统保留")
    name = str(payload.get("name") or "").strip() or "未命名分组"
    try:
        sort_order = int(payload.get("sort_order") or 0)
    except (TypeError, ValueError):  # noqa: BLE001
        sort_order = 0
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM chunk_method_groups WHERE user_id=? AND id=?", (user_id, gid)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO chunk_method_groups(id,user_id,name,sort_order) VALUES(?,?,?,?)",
                (gid, user_id, name, sort_order),
            )
        else:
            conn.execute(
                "UPDATE chunk_method_groups SET name=?,sort_order=? WHERE user_id=? AND id=?",
                (name, sort_order, user_id, gid),
            )
    return {"id": gid, "name": name, "sort_order": sort_order}


def delete_chunk_method_group(user_id: int, group_id: str) -> None:
    """删除分组；仅允许删除空分组，组内仍有方法时拒绝。"""
    if group_id == "__builtin__":
        raise HTTPException(status_code=400, detail="该分组为系统保留")
    with get_db() as conn:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM chunk_methods WHERE user_id=? AND group_id=?",
            (user_id, group_id),
        ).fetchone()[0]
        if cnt:
            raise HTTPException(
                status_code=400,
                detail=f"分组内仍有 {cnt} 个方法，请先移出后再删除",
            )
        conn.execute(
            "DELETE FROM chunk_method_groups WHERE user_id=? AND id=?", (user_id, group_id)
        )
