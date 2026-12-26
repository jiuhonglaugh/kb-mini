"""接口注册表：新建、更新、引用检查与删除。"""
from __future__ import annotations

from fastapi import HTTPException

from ..database import get_db
from . import common as C
from .query import get_profile


def create_profile(owner_id: int, kind: str, payload: dict, scope: str = C.SCOPE_USER,
                   created_by: int = 0) -> dict:
    t = C._table(kind)
    scope = C._scope(scope)
    fields = dict(payload)
    name = str(fields.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="名称不能为空")
    is_default = bool(fields.pop("is_default", False))
    where, oid = C._owner_clause(scope, owner_id)

    with get_db() as conn:
        exists = conn.execute(
            f"SELECT 1 FROM {t} WHERE {where} AND name=?", (oid, name)
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="接口名称已存在")
        cols: dict[str, object] = {
            "scope": scope, "name": name,
            "user_id": int(owner_id) if scope == C.SCOPE_USER else int(created_by or owner_id),
            "team_id": int(owner_id) if scope == C.SCOPE_TEAM else 0,
            "created_by": int(created_by or owner_id),
        }
        if kind == C.KIND_EMBEDDING:
            cols.update({
                "base_url": str(fields.get("base_url", "")).strip(),
                "api_key": str(fields.get("api_key", "") or ""),
                "model": str(fields.get("model", "") or "").strip(),
                "dimensions": int(fields.get("dimensions", 0) or 0),
                "batch_size": int(fields.get("batch_size", 32) or 32),
                "timeout": float(fields.get("timeout", 30.0) or 30.0),
                "max_retries": int(fields.get("max_retries", 3) or 3),
                "probe_text": str(fields.get("probe_text", "") or "知识库向量化服务连通性探测"),
            })
            if not cols["base_url"]:
                raise HTTPException(status_code=400, detail="接口地址不能为空")
        elif kind == C.KIND_QA:
            cols.update({
                "base_url": str(fields.get("base_url", "")).strip(),
                "api_key": str(fields.get("api_key", "") or ""),
                "model": str(fields.get("model", "") or "").strip(),
                "enabled": 0 if fields.get("enabled") is False else 1,
                "timeout": float(fields.get("timeout", 60.0) or 60.0),
            })
            if not cols["base_url"] or not cols["model"]:
                raise HTTPException(status_code=400, detail="接口地址与模型名称不能为空")
        else:  # KIND_RERANK：地址必填，模型可空（部分服务单模型）
            en = fields.get("enabled")
            cols.update({
                "base_url": str(fields.get("base_url") or "").strip(),
                "api_key": str(fields.get("api_key") or ""),
                "model": str(fields.get("model") or "").strip(),
                "enabled": int(bool(en)) if en is not None else 1,
                "timeout": float(fields.get("timeout") or 15.0),
            })
            if not cols["base_url"]:
                raise HTTPException(status_code=400, detail="接口地址不能为空")

        has_default = conn.execute(
            f"SELECT 1 FROM {t} WHERE {where} AND is_default=1 LIMIT 1", (oid,)
        ).fetchone()
        if is_default or has_default is None:
            conn.execute(f"UPDATE {t} SET is_default=0 WHERE {where}", (oid,))
            cols["is_default"] = 1

        keys = list(cols.keys())
        marks = ",".join("?" for _ in keys)
        cur = conn.execute(
            f"INSERT INTO {t}({','.join(keys)}) VALUES({marks})",
            [cols[k] for k in keys],
        )
        pid = cur.lastrowid
    return get_profile(owner_id, kind, pid, scope)


def update_profile(owner_id: int, kind: str, profile_id: int, payload: dict,
                   scope: str = C.SCOPE_USER) -> dict:
    t = C._table(kind)
    scope = C._scope(scope)
    get_profile(owner_id, kind, profile_id, scope)  # 存在性 + 归属校验
    fields = dict(payload)
    is_default = fields.pop("is_default", None)
    where, oid = C._owner_clause(scope, owner_id)

    with get_db() as conn:
        sets: list[str] = []
        vals: list = []
        if "name" in fields and fields["name"] is not None:
            name = str(fields["name"]).strip()
            if not name:
                raise HTTPException(status_code=400, detail="名称不能为空")
            dup = conn.execute(
                f"SELECT 1 FROM {t} WHERE {where} AND name=? AND id<>?", (oid, name, profile_id)
            ).fetchone()
            if dup:
                raise HTTPException(status_code=409, detail="接口名称已存在")
            sets.append("name=?"); vals.append(name)

        text_fields = ("base_url", "api_key", "model")
        num_fields = {
            C.KIND_EMBEDDING: ("dimensions", "batch_size", "timeout", "max_retries", "probe_text"),
            C.KIND_QA: ("timeout",),
            C.KIND_RERANK: ("timeout",),
        }[kind]
        for k in text_fields:
            if k in fields and fields[k] is not None:
                # api_key 传空串或含掩码表示不改动
                if k == "api_key" and (str(fields[k]) == "" or "*" in str(fields[k])):
                    continue
                sets.append(f"{k}=?"); vals.append(str(fields[k]).strip() if k != "api_key" else str(fields[k]))
        for k in num_fields:
            if k in fields and fields[k] is not None:
                if k in ("dimensions", "batch_size", "max_retries"):
                    sets.append(f"{k}=?"); vals.append(int(fields[k]))
                elif k == "timeout":
                    sets.append(f"{k}=?"); vals.append(float(fields[k]))
                else:
                    sets.append(f"{k}=?"); vals.append(str(fields[k]))
        if kind in (C.KIND_QA, C.KIND_RERANK) and "enabled" in fields and fields["enabled"] is not None:
            sets.append("enabled=?"); vals.append(int(bool(fields["enabled"])))

        if is_default is True:
            conn.execute(f"UPDATE {t} SET is_default=0 WHERE {where}", (oid,))
            sets.append("is_default=1")
        elif is_default is False:
            # 不允许取消唯一的默认：若这是唯一默认则忽略
            cur_default = conn.execute(
                f"SELECT id FROM {t} WHERE {where} AND is_default=1", (oid,)
            ).fetchall()
            if not (len(cur_default) == 1 and cur_default[0]["id"] == profile_id):
                sets.append("is_default=0")

        if sets:
            vals.append(profile_id); vals.append(oid)
            conn.execute(f"UPDATE {t} SET {','.join(sets)} WHERE id=? AND {where}", vals)
    return get_profile(owner_id, kind, profile_id, scope)


def referenced_kbs(profile_id: int) -> list[str]:
    """返回引用该向量化接口的知识库名称（不区分作用域，团队库也算）。"""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT name FROM knowledge_bases WHERE embed_profile_id=? ORDER BY name", (profile_id,)
        ).fetchall()
    return [r["name"] for r in rows]


def delete_profile(owner_id: int, kind: str, profile_id: int, scope: str = C.SCOPE_USER) -> None:
    t = C._table(kind)
    scope = C._scope(scope)
    row = get_profile(owner_id, kind, profile_id, scope)
    where, oid = C._owner_clause(scope, owner_id)

    with get_db() as conn:
        if kind == C.KIND_EMBEDDING:
            kbs = conn.execute(
                "SELECT name FROM knowledge_bases WHERE embed_profile_id=?", (profile_id,)
            ).fetchall()
            if kbs:
                names = "、".join(r["name"] for r in kbs)
                raise HTTPException(
                    status_code=409,
                    detail=f"该接口被知识库引用：{names}。请先将这些知识库改绑到其他接口后再删除。",
                )
        conn.execute(f"DELETE FROM {t} WHERE id=? AND {where}", (profile_id, oid))
        # 删掉默认后若还有其他接口，自动把最早的一条设为默认
        if row["is_default"]:
            rest = conn.execute(
                f"SELECT id FROM {t} WHERE {where} ORDER BY id LIMIT 1", (oid,)
            ).fetchone()
            if rest:
                conn.execute(f"UPDATE {t} SET is_default=1 WHERE id=?", (rest["id"],))
