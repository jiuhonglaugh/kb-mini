"""解析方法分组：列表、保存与删除（仅允许删除空分组）。"""
from __future__ import annotations

from fastapi import HTTPException

from ...database import get_db


def list_parse_method_groups(user_id: int) -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id,name,sort_order FROM parse_method_groups WHERE user_id=? ORDER BY sort_order ASC, rowid ASC",
            (user_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def save_parse_method_group(user_id: int, payload: dict) -> dict:
    gid = str(payload.get("id") or "").strip()
    name = (payload.get("name") or "").strip() or "未命名分组"
    sort_order = int(payload.get("sort_order") or 0)
    with get_db() as conn:
        exists = conn.execute(
            "SELECT id FROM parse_method_groups WHERE user_id=? AND id=?", (user_id, gid)
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO parse_method_groups(id,user_id,name,sort_order) VALUES(?,?,?,?)",
                (gid, user_id, name, sort_order),
            )
        else:
            conn.execute(
                "UPDATE parse_method_groups SET name=?,sort_order=? WHERE user_id=? AND id=?",
                (name, sort_order, user_id, gid),
            )
    return {"id": gid, "name": name, "sort_order": sort_order}


def delete_parse_method_group(user_id: int, group_id: str) -> None:
    with get_db() as conn:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM parse_methods WHERE user_id=? AND group_id=?",
            (user_id, group_id),
        ).fetchone()[0]
        if cnt:
            raise HTTPException(
                status_code=400, detail=f"分组内仍有 {cnt} 个解析方法，请先移出后再删除"
            )
        conn.execute(
            "DELETE FROM parse_method_groups WHERE user_id=? AND id=?", (user_id, group_id)
        )
