"""解析方法：列表、读取、upsert、删除与默认设置。"""
from __future__ import annotations

import json

from fastapi import HTTPException

from ...database import get_db
from .. import method_scope as ms
from ..common import normalize_type
from .builtins import _BUILTIN_PARSE_METHODS, _builtin_parse_out
from .common import _parse_method_out


def list_parse_methods(user_id: int, team_id: int | None = None) -> list[dict]:
    """内置模板在前，随后是个人方法 + 我已加入团队的共享方法（team_id 可过滤团队）。"""
    tids = ms.my_team_ids(user_id)
    if team_id:
        tids = [int(team_id)] if int(team_id) in tids else []
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM parse_methods WHERE COALESCE(scope,'user')='user' AND user_id=? "
            "ORDER BY created_at ASC, rowid ASC",
            (user_id,),
        ).fetchall()
        team_rows = []
        if tids:
            marks = ",".join("?" for _ in tids)
            team_rows = conn.execute(
                f"SELECT * FROM parse_methods WHERE scope='team' AND team_id IN ({marks}) "
                "ORDER BY created_at ASC, rowid ASC",
                tids,
            ).fetchall()
    names = ms.team_names_map(tids)
    builtins = [_builtin_parse_out(*m) for m in _BUILTIN_PARSE_METHODS]
    return (
        builtins
        + [_parse_method_out(r, user_id, names) for r in rows]
        + [_parse_method_out(r, user_id, names) for r in team_rows]
    )


def get_parse_method(user_id: int, method_id: str) -> dict | None:
    """内置模板对所有用户可见；自定义方法 = 本人个人方法 或 所在团队的共享方法。"""
    for mid, name, ftype, code in _BUILTIN_PARSE_METHODS:
        if mid == method_id:
            return _builtin_parse_out(mid, name, ftype, code)
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM parse_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
            (user_id, method_id),
        ).fetchone()
        if row is None:
            row = conn.execute(
                """SELECT m.* FROM parse_methods m
                   JOIN team_members tm ON tm.team_id = m.team_id AND tm.user_id = ?
                   WHERE m.id=? AND m.scope='team' LIMIT 1""",
                (user_id, method_id),
            ).fetchone()
    if not row:
        return None
    teams = ms.team_names_map([int(row["team_id"] or 0)]) if row["scope"] == "team" else {}
    return _parse_method_out(row, user_id, teams)


def save_parse_method(user_id: int, payload: dict) -> dict:
    mid = str(payload.get("id") or "").strip()
    if not mid or mid.startswith("p_") and mid in {m[0] for m in _BUILTIN_PARSE_METHODS}:
        raise HTTPException(status_code=400, detail="方法 id 无效或为系统保留")
    scope, team_id = ms.norm_scope(payload.get("scope"), payload.get("team_id"))
    name = (payload.get("name") or "").strip() or "未命名解析"
    # 解析方法绑定单个文件类型；types 为空表示支持全部（兼容旧方法与通用解析）
    raw_types = payload.get("types") or []
    if isinstance(raw_types, str):
        raw_types = [raw_types]
    nt = normalize_type(raw_types[0]) if raw_types else ""
    types = [nt] if nt else []
    commit = bool(payload.get("commit"))
    group_id = str(payload.get("group_id") or "")
    try:
        sort_order = int(payload.get("sort_order") or 0)
    except (TypeError, ValueError):  # noqa: BLE001
        sort_order = 0
    with get_db() as conn:
        if scope == "team":
            row = conn.execute(
                "SELECT id, user_id FROM parse_methods WHERE id=? AND scope='team' AND team_id=?",
                (mid, team_id),
            ).fetchone()
            if row is not None:
                ms.require_team_method_edit(user_id, team_id, int(row["user_id"]))
                owner_uid = int(row["user_id"])
            else:
                ms.require_team_manager(user_id, team_id)
                clash = conn.execute(
                    "SELECT 1 FROM parse_methods WHERE id=? AND user_id=?", (mid, user_id)
                ).fetchone()
                if clash:
                    raise HTTPException(status_code=400, detail="该 id 已被你的个人方法占用，请换一个 id")
                owner_uid = user_id
        else:
            row = conn.execute(
                "SELECT id FROM parse_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                (user_id, mid),
            ).fetchone()
            owner_uid = user_id
        if row is None:
            conn.execute(
                """INSERT INTO parse_methods(id,user_id,name,code,draft_code,types,enabled,group_id,sort_order,scope,team_id)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (mid, owner_uid, name, payload.get("code", "") if commit else "",
                 payload.get("draft_code", ""), json.dumps(types, ensure_ascii=False),
                 1 if payload.get("enabled", True) else 0, group_id, sort_order, scope, team_id),
            )
        else:
            sets, vals = ["name=?"], [name]
            if commit:
                sets.append("code=?"); vals.append(payload.get("code", ""))
            sets.append("draft_code=?"); vals.append(payload.get("draft_code", ""))
            sets.append("types=?"); vals.append(json.dumps(types, ensure_ascii=False))
            sets.append("enabled=?"); vals.append(1 if payload.get("enabled", True) else 0)
            sets.append("group_id=?"); vals.append(group_id)
            sets.append("sort_order=?"); vals.append(sort_order)
            sets.append("updated_at=datetime('now')")
            if scope == "team":
                vals += [mid, team_id, owner_uid]
                conn.execute(
                    f"UPDATE parse_methods SET {','.join(sets)} WHERE id=? AND scope='team' AND team_id=? AND user_id=?",
                    vals,
                )
            else:
                vals += [user_id, mid]
                conn.execute(
                    f"UPDATE parse_methods SET {','.join(sets)} WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                    vals,
                )
        out = conn.execute(
            "SELECT * FROM parse_methods WHERE user_id=? AND id=?", (owner_uid, mid)
        ).fetchone()
    teams = ms.team_names_map([team_id]) if scope == "team" else {}
    return _parse_method_out(out, user_id, teams)


def delete_parse_method(user_id: int, method_id: str) -> None:
    if method_id in {m[0] for m in _BUILTIN_PARSE_METHODS}:
        raise HTTPException(status_code=400, detail="内置解析方法为系统提供，不可删除")
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM parse_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
            (user_id, method_id),
        ).fetchone()
        if row is not None:
            conn.execute(
                "DELETE FROM parse_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                (user_id, method_id),
            )
            return
        tids = ms.my_team_ids(user_id)
        if not tids:
            return
        marks = ",".join("?" for _ in tids)
        trow = conn.execute(
            f"SELECT id, team_id, user_id FROM parse_methods WHERE id=? AND scope='team' AND team_id IN ({marks})",
            [method_id, *tids],
        ).fetchone()
        if trow is None:
            return
        ms.require_team_method_edit(user_id, int(trow["team_id"]), int(trow["user_id"]))
        conn.execute(
            "DELETE FROM parse_methods WHERE id=? AND scope='team' AND team_id=? AND user_id=?",
            (method_id, int(trow["team_id"]), int(trow["user_id"])),
        )


def set_default_parse_method(user_id: int, method_id: str) -> dict:
    """把某自定义解析方法设为该用户的默认；method_id 为空则取消全部默认。

    默认是个人偏好：团队共享方法不支持设为个人默认（请在知识库解析设置里绑定）。
    """
    with get_db() as conn:
        if method_id:
            if method_id in {m[0] for m in _BUILTIN_PARSE_METHODS}:
                raise HTTPException(status_code=400, detail="内置方法不可设为默认")
            row = conn.execute(
                "SELECT id,code FROM parse_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                (user_id, method_id),
            ).fetchone()
            if not row:
                trow = conn.execute(
                    """SELECT m.id FROM parse_methods m
                       JOIN team_members tm ON tm.team_id = m.team_id AND tm.user_id = ?
                       WHERE m.id=? AND m.scope='team' LIMIT 1""",
                    (user_id, method_id),
                ).fetchone()
                if trow is not None:
                    raise HTTPException(
                        status_code=400,
                        detail="团队共享方法不能设为个人默认，请在知识库「解析设置」里按文件类型绑定它",
                    )
                raise HTTPException(status_code=404, detail="方法不存在")
            if not (row["code"] or "").strip():
                raise HTTPException(status_code=400, detail="该方法尚未提交代码，请先提交后再设为默认")
        conn.execute("UPDATE parse_methods SET is_default=0 WHERE user_id=? AND COALESCE(scope,'user')='user'", (user_id,))
        if method_id:
            conn.execute(
                "UPDATE parse_methods SET is_default=1 WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                (user_id, method_id),
            )
    return {"method_id": method_id}
