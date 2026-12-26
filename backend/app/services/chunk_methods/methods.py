"""切块方法：列表、读取、upsert、删除与默认设置。"""
from __future__ import annotations

import json

from fastapi import HTTPException

from ...database import get_db
from .. import method_scope as ms
from .builtins import BUILTIN_METHOD_IDS, _BUILTIN_METHODS, _builtin_out
from .common import _chunk_method_out


def list_chunk_methods(user_id: int, team_id: int | None = None) -> list[dict]:
    """内置方法在前，然后是个人方法 + 我已加入团队的共享方法。

    team_id 传了则只保留该团队的共享方法（个人方法仍返回，方便前端按范围筛选）。
    """
    builtins = [_builtin_out(*m) for m in _BUILTIN_METHODS]
    tids = ms.my_team_ids(user_id)
    if team_id:
        tids = [int(team_id)] if int(team_id) in tids else []
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM chunk_methods WHERE COALESCE(scope,'user')='user' AND user_id=? "
            "ORDER BY created_at ASC, rowid ASC",
            (user_id,),
        ).fetchall()
        team_rows = []
        if tids:
            marks = ",".join("?" for _ in tids)
            team_rows = conn.execute(
                f"SELECT * FROM chunk_methods WHERE scope='team' AND team_id IN ({marks}) "
                "ORDER BY created_at ASC, rowid ASC",
                tids,
            ).fetchall()
    names = ms.team_names_map(tids)
    return (
        builtins
        + [_chunk_method_out(r, user_id, names) for r in rows]
        + [_chunk_method_out(r, user_id, names) for r in team_rows]
    )


def get_chunk_method(user_id: int, method_id: str) -> dict | None:
    if not method_id:
        return None
    # 内置方法不属于任何用户，按 id 直接命中即可。
    for m in _BUILTIN_METHODS:
        if m[0] == method_id:
            return _builtin_out(*m)
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM chunk_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
            (user_id, method_id),
        ).fetchone()
        if row is None:
            # 团队共享方法：我是该团队成员即可使用
            row = conn.execute(
                """SELECT m.* FROM chunk_methods m
                   JOIN team_members tm ON tm.team_id = m.team_id AND tm.user_id = ?
                   WHERE m.id=? AND m.scope='team' LIMIT 1""",
                (user_id, method_id),
            ).fetchone()
    if not row:
        return None
    teams = ms.team_names_map([int(row["team_id"] or 0)]) if row["scope"] == "team" else {}
    return _chunk_method_out(row, user_id, teams)


def save_chunk_method(user_id: int, payload: dict) -> dict:
    """按 (id,user_id) upsert 切块方法。commit=True 时 code 也写入（正式逻辑）。

    payload.scope / payload.team_id 决定写到个人还是团队共享：
    - scope='user'（默认）：沿用原语义，只动自己的个人方法；
    - scope='team'：写入团队共享（新建需团队所有者/管理员；更新已有团队方法需其创建者或所有者/管理员）。
    """
    mid = str(payload.get("id") or "").strip()
    if not mid:
        raise HTTPException(status_code=400, detail="方法 id 不能为空")
    if mid in BUILTIN_METHOD_IDS:
        raise HTTPException(status_code=400, detail="内置切块方法为系统提供，不可编辑")
    scope, team_id = ms.norm_scope(payload.get("scope"), payload.get("team_id"))
    name = str(payload.get("name") or "").strip() or "未命名切块"
    types = payload.get("types") or []
    if isinstance(types, str):
        try:
            types = json.loads(types)
        except Exception:  # noqa: BLE001
            types = []
    types_json = json.dumps([str(t) for t in types], ensure_ascii=False)
    draft = str(payload.get("draft_code") or "")
    enabled = 1 if payload.get("enabled", True) else 0
    chunker_id = str(payload.get("chunker_id") or "text")
    group_id = str(payload.get("group_id") or "")
    try:
        sort_order = int(payload.get("sort_order") or 0)
    except (TypeError, ValueError):  # noqa: BLE001
        sort_order = 0
    commit = bool(payload.get("commit"))
    with get_db() as conn:
        if scope == "team":
            row = conn.execute(
                "SELECT id, user_id FROM chunk_methods WHERE id=? AND scope='team' AND team_id=?",
                (mid, team_id),
            ).fetchone()
            if row is not None:
                ms.require_team_method_edit(user_id, team_id, int(row["user_id"]))
                owner_uid = int(row["user_id"])
            else:
                ms.require_team_manager(user_id, team_id)
                clash = conn.execute(
                    "SELECT 1 FROM chunk_methods WHERE id=? AND user_id=?", (mid, user_id)
                ).fetchone()
                if clash:
                    raise HTTPException(status_code=400, detail="该 id 已被你的个人方法占用，请换一个 id")
                owner_uid = user_id
        else:
            row = conn.execute(
                "SELECT id FROM chunk_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                (user_id, mid),
            ).fetchone()
            owner_uid = user_id
        if row is None:
            code = str(payload.get("code") or "") if commit else ""
            conn.execute(
                """INSERT INTO chunk_methods(id,user_id,name,code,draft_code,types,chunker_id,enabled,group_id,sort_order,scope,team_id)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (mid, owner_uid, name, code, draft, types_json, chunker_id, enabled, group_id, sort_order, scope, team_id),
            )
        else:
            sets = ["name=?", "draft_code=?", "types=?", "chunker_id=?", "enabled=?", "group_id=?", "sort_order=?", "updated_at=datetime('now')"]
            vals = [name, draft, types_json, chunker_id, enabled, group_id, sort_order]
            if commit:
                code = str(payload.get("code") or "")
                sets.append("code=?")
                vals.append(code)
            if scope == "team":
                vals += [mid, team_id, owner_uid]
                conn.execute(
                    f"UPDATE chunk_methods SET {','.join(sets)} WHERE id=? AND scope='team' AND team_id=? AND user_id=?",
                    vals,
                )
            else:
                vals += [user_id, mid]
                conn.execute(
                    f"UPDATE chunk_methods SET {','.join(sets)} WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                    vals,
                )
        out = conn.execute(
            "SELECT * FROM chunk_methods WHERE user_id=? AND id=?", (owner_uid, mid)
        ).fetchone()
    teams = ms.team_names_map([team_id]) if scope == "team" else {}
    return _chunk_method_out(out, user_id, teams)


def delete_chunk_method(user_id: int, method_id: str) -> None:
    if method_id in BUILTIN_METHOD_IDS:
        raise HTTPException(status_code=400, detail="内置切块方法为系统提供，不可删除")
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM chunk_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
            (user_id, method_id),
        ).fetchone()
        if row is not None:
            conn.execute(
                "DELETE FROM chunk_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                (user_id, method_id),
            )
            return
        tids = ms.my_team_ids(user_id)
        if not tids:
            return
        marks = ",".join("?" for _ in tids)
        trow = conn.execute(
            f"SELECT id, team_id, user_id FROM chunk_methods WHERE id=? AND scope='team' AND team_id IN ({marks})",
            [method_id, *tids],
        ).fetchone()
        if trow is None:
            return
        ms.require_team_method_edit(user_id, int(trow["team_id"]), int(trow["user_id"]))
        conn.execute(
            "DELETE FROM chunk_methods WHERE id=? AND scope='team' AND team_id=? AND user_id=?",
            (method_id, int(trow["team_id"]), int(trow["user_id"])),
        )


def set_default_chunk_method(user_id: int, method_id: str) -> dict:
    """把某自定义切块方法设为该用户的默认；method_id 为空则取消全部默认。

    默认是「个人偏好」：团队共享方法不支持设为个人默认（请到知识库切块设置里按类型绑定）。
    """
    with get_db() as conn:
        if method_id:
            if method_id in BUILTIN_METHOD_IDS:
                raise HTTPException(status_code=400, detail="内置方法不可设为默认")
            row = conn.execute(
                "SELECT id,code FROM chunk_methods WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                (user_id, method_id),
            ).fetchone()
            if not row:
                trow = conn.execute(
                    """SELECT m.id FROM chunk_methods m
                       JOIN team_members tm ON tm.team_id = m.team_id AND tm.user_id = ?
                       WHERE m.id=? AND m.scope='team' LIMIT 1""",
                    (user_id, method_id),
                ).fetchone()
                if trow is not None:
                    raise HTTPException(
                        status_code=400,
                        detail="团队共享方法不能设为个人默认，请在知识库「切块设置」里按文件类型绑定它",
                    )
                raise HTTPException(status_code=404, detail="方法不存在")
            if not (row["code"] or "").strip():
                raise HTTPException(status_code=400, detail="该方法尚未提交代码，请先提交后再设为默认")
        conn.execute("UPDATE chunk_methods SET is_default=0 WHERE user_id=? AND COALESCE(scope,'user')='user'", (user_id,))
        if method_id:
            conn.execute(
                "UPDATE chunk_methods SET is_default=1 WHERE user_id=? AND id=? AND COALESCE(scope,'user')='user'",
                (user_id, method_id),
            )
    return {"method_id": method_id}
