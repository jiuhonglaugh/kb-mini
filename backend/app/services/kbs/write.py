"""知识库服务：创建、修改、删除与权限/向量接口变更。"""
from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

from fastapi import HTTPException

from ... import auth, embedding, permissions, profiles, token_scope
from ...database import get_db
from ..common import _embed_cfg, _embed_error
from .common import _validate_kb_rerank, _validate_kb_rerank_params
from .query import get_kb


def create_kb(
    user_id: int,
    name: str,
    description: str = "",
    embed_profile_id: int | None = None,
    rerank_profile_id: int | None = None,
    rerank_candidate_multiplier: int | None = None,
    rerank_min_score: float | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    chunk_method_id: str = "",
    chunk_method_map: dict | None = None,
    parse_method_map: dict | None = None,
    team_id: int | None = None,
    visibility: str = "team",
    default_access: str = "read",
    default_allow_download: bool = False,
) -> dict:
    user_row = auth.get_user_by_id(user_id)
    user = dict(user_row) if user_row else {"id": user_id}
    scope_key = f"u:{user_id}"
    if team_id is not None:
        team_id = int(team_id)
        team = permissions.get_team(team_id)
        if team is None:
            raise HTTPException(status_code=404, detail="团队不存在")
        if permissions.get_team_role(user_id, team_id) is None and not permissions.is_admin(user):
            raise HTTPException(status_code=403, detail="不是该团队成员，无法创建团队知识库")
        permissions.require_team_kb_create(user, team_id)
        scope_key = f"t:{team_id}"
        if visibility not in ("team", "restricted", "private"):
            visibility = "team"
        default_access = permissions.norm_level(default_access, "read")
    else:
        visibility = "team"
        default_access = "read"
        default_allow_download = False

    if team_id is not None:
        # 团队库只能绑定「团队接口」：显式指定的 id 必须是本团队接口，否则忽略；
        # 优先团队默认 → 任意团队接口 → 团队还没有接口时，从创建者当前默认个人接口复制一份团队默认接口。
        profile_row = None
        if embed_profile_id is not None:
            profile_row = profiles.get_profile_raw(
                team_id, profiles.KIND_EMBEDDING, embed_profile_id, scope=profiles.SCOPE_TEAM
            )
        if profile_row is None:
            profile_row = profiles.resolve_team_profile(team_id, profiles.KIND_EMBEDDING)
        if profile_row is None:
            profile_row = profiles.ensure_team_seed_profile(team_id, user_id, profiles.KIND_EMBEDDING)
        if profile_row is None:
            raise HTTPException(status_code=400, detail="团队尚未配置向量化接口，请先在「团队与权限」中添加团队接口")
    else:
        profile_row = profiles.resolve_profile(user_id, profiles.KIND_EMBEDDING, embed_profile_id)
    cfg = _embed_cfg(user_id, profile_row)
    try:
        info = embedding.ensure_info(cfg)
    except Exception as e:  # noqa: BLE001 - 探测失败统一翻译成 503 + 原因
        raise _embed_error(profile_row, e)
    cs = chunk_size or cfg["chunk_size"]
    cov = chunk_overlap if chunk_overlap is not None else cfg["chunk_overlap"]
    rr_pid = _validate_kb_rerank(user_id, team_id, rerank_profile_id)
    rr_mult, rr_min = _validate_kb_rerank_params(rerank_candidate_multiplier, rerank_min_score)
    method_map_json = json.dumps(chunk_method_map or {}, ensure_ascii=False)
    parse_map_json = json.dumps(parse_method_map or {}, ensure_ascii=False)
    try:
        with get_db() as conn:
            cur = conn.execute(
                """INSERT INTO knowledge_bases
                   (user_id, name, description, embed_model, embed_dim, embed_url,
                    embed_profile_id, rerank_profile_id, rerank_candidate_multiplier, rerank_min_score,
                    index_status, chunk_size, chunk_overlap, chunk_method_id, chunk_method_map, parse_method_map,
                    team_id, owner_id, visibility, default_access, default_allow_download, scope_key)
                   VALUES(?,?,?,?,?,?,?,?,?,?,'ready',?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    user_id, name, description, info.model, info.dim, info.url,
                    profile_row["id"], rr_pid, rr_mult, rr_min,
                    cs, cov, chunk_method_id or "", method_map_json, parse_map_json,
                    team_id, user_id, visibility, default_access,
                    1 if default_allow_download else 0, scope_key,
                ),
            )
            kb_id = cur.lastrowid
    except sqlite3.IntegrityError as e:
        # 只把「同名」翻译成 409；其他写入错误（磁盘、权限、外键等）原样抛出，由全局处理给出原因
        if "UNIQUE" in str(e).upper():
            scope_name = "团队" if scope_key.startswith("t:") else "个人空间"
            raise HTTPException(status_code=409, detail=f"{scope_name}内已有同名知识库「{name}」，请换一个名称")
        raise
    return get_kb(user_id, kb_id)


def update_kb(
    user_id: int,
    kb_id: int,
    name: str | None = None,
    description: str | None = None,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
    embed_profile_id: int | None = None,
    rerank_profile_id: int | None = None,
    rerank_candidate_multiplier: int | None = None,
    rerank_min_score: float | None = None,
    force_rebind: bool = False,
    chunk_method_id: str | None = None,
    chunk_method_map: dict | None = None,
    parse_method_map: dict | None = None,
    visibility: str | None = None,
    default_access: str | None = None,
    default_allow_download: bool | None = None,
) -> dict:
    """修改知识库基本信息。换向量化接口时按指纹变化给出提示或要求强制确认。

    返回 dict 里带 rebind_warning / needs_reindex，供前端提示。
    """
    kb = get_kb(user_id, kb_id)
    permissions.require_kb_access(user_id, kb_id, "manage")
    owner = int(kb.get("owner_id") or kb["user_id"])
    sets: list[str] = []
    vals: list = []
    if name is not None:
        sets.append("name=?"); vals.append(name.strip())
    if description is not None:
        sets.append("description=?"); vals.append(description.strip())
    if chunk_size is not None:
        sets.append("chunk_size=?"); vals.append(chunk_size)
    if chunk_overlap is not None:
        sets.append("chunk_overlap=?"); vals.append(chunk_overlap)
    if chunk_method_id is not None:
        sets.append("chunk_method_id=?"); vals.append(chunk_method_id or "")
    if chunk_method_map is not None:
        sets.append("chunk_method_map=?"); vals.append(json.dumps(chunk_method_map or {}, ensure_ascii=False))
    if parse_method_map is not None:
        sets.append("parse_method_map=?"); vals.append(json.dumps(parse_method_map or {}, ensure_ascii=False))
    if rerank_profile_id is not None:
        sets.append("rerank_profile_id=?"); vals.append(_validate_kb_rerank(user_id, kb.get("team_id"), rerank_profile_id))
    if rerank_candidate_multiplier is not None or rerank_min_score is not None:
        mm, ms = _validate_kb_rerank_params(
            rerank_candidate_multiplier if rerank_candidate_multiplier is not None else kb.get("rerank_candidate_multiplier"),
            rerank_min_score if rerank_min_score is not None else kb.get("rerank_min_score"),
        )
        if rerank_candidate_multiplier is not None:
            sets.append("rerank_candidate_multiplier=?"); vals.append(mm)
        if rerank_min_score is not None:
            sets.append("rerank_min_score=?"); vals.append(ms)

    rebind_warning = ""
    new_fp_changed = False
    if embed_profile_id is not None and embed_profile_id != kb.get("embed_profile_id"):
        if kb.get("team_id"):
            # 团队库只能绑本团队的接口，不能绑到个人接口
            row = profiles.get_profile_raw(
                int(kb["team_id"]), profiles.KIND_EMBEDDING, embed_profile_id, scope=profiles.SCOPE_TEAM
            )
            if row is None:
                raise HTTPException(status_code=400, detail="团队知识库只能绑定本团队的向量化接口（请先在「团队与权限」中维护团队接口）")
        else:
            row = profiles.get_profile_raw(user_id, profiles.KIND_EMBEDDING, embed_profile_id)
            if row is None:
                raise HTTPException(status_code=404, detail="指定的向量化接口不存在")
        cfg = _embed_cfg(user_id, row)
        try:
            info = embedding.ensure_info(cfg)
        except Exception as e:  # noqa: BLE001
            raise _embed_error(row, e)
        # 指纹以「模型 + 维度」为准：地址变化但模型/维度不变视为兼容，无需重建；空库无向量可直接换
        with get_db() as conn:
            doc_count = conn.execute(
                "SELECT COUNT(*) FROM documents WHERE kb_id=? AND user_id=?", (int(kb_id), user_id)
            ).fetchone()[0]
        same_vector_space = doc_count == 0 or (
            embedding.model_matches(info.model, kb["embed_model"]) and info.dim == kb["embed_dim"]
        )
        sets.append("embed_profile_id=?"); vals.append(embed_profile_id)
        if same_vector_space:
            # 向量空间不变（可能仅换地址，或从异模型换回原模型）：
            # 更新快照地址，并把之前因换异模型而置的待重建状态恢复为 ready
            sets.append("embed_url=?"); vals.append(info.url)
            if doc_count == 0:
                sets.append("embed_model=?"); vals.append(info.model)
                sets.append("embed_dim=?"); vals.append(info.dim)
            sets.append("index_status='ready'")
        else:
            new_fp_changed = True
            if not force_rebind:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"新接口的模型/维度（{info.model}/{info.dim}维）与原知识库"
                        f"（{kb['embed_model']}/{kb['embed_dim']}维）不一致，"
                        "更换后必须重建索引。如确认更换请勾选强制修改。"
                    ),
                )
            sets.append("embed_model=?"); vals.append(info.model)
            sets.append("embed_dim=?"); vals.append(info.dim)
            sets.append("embed_url=?"); vals.append(info.url)
            sets.append("index_status='reindex_required'")

    acl_changed = []
    if visibility is not None or default_access is not None or default_allow_download is not None:
        if kb.get("team_id") is None:
            raise HTTPException(status_code=400, detail="个人知识库不支持团队可见性设置")
        _caller = auth.get_user_by_id(user_id)
        permissions.require_manage_kb_acl(dict(_caller) if _caller else {"id": user_id}, kb_id)
        if visibility is not None:
            if visibility not in ("team", "restricted", "private"):
                raise HTTPException(status_code=400, detail="visibility 无效")
            sets.append("visibility=?"); vals.append(visibility)
            acl_changed.append(f"visibility={visibility}")
        if default_access is not None:
            lvl = permissions.norm_level(default_access, "read")
            if lvl not in ("none", "snippet", "read", "edit"):
                raise HTTPException(status_code=400, detail="default_access 无效")
            sets.append("default_access=?"); vals.append(lvl)
            acl_changed.append(f"default_access={lvl}")
        if default_allow_download is not None:
            sets.append("default_allow_download=?"); vals.append(int(default_allow_download))
            acl_changed.append(f"default_allow_download={int(default_allow_download)}")

    if sets:
        vals.extend([kb_id, owner])
        try:
            with get_db() as conn:
                conn.execute(
                    f"UPDATE knowledge_bases SET {', '.join(sets)} WHERE id=? AND user_id=?",
                    vals,
                )
        except sqlite3.IntegrityError as e:
            if "UNIQUE" in str(e).upper():
                raise HTTPException(status_code=409, detail=f"已有同名知识库「{name or kb['name']}」，请换一个名称")
            raise
    if acl_changed:
        auth.audit(user_id, token_scope.current_channel(), "acl_change",
                   f"kb_default kb={kb_id} {', '.join(acl_changed)}",
                   kb_id=kb_id, team_id=int(kb["team_id"] or 0),
                   resource_type="kb", resource_id=kb_id)
    out = get_kb(user_id, kb_id)
    if new_fp_changed:
        out["rebind_warning"] = "接口已更换，向量空间变化，请对全部文档重建索引后再检索。"
    return out


def delete_kb(user_id: int, kb_id: int) -> None:
    permissions.require_kb_access(user_id, kb_id, "manage")
    with get_db() as conn:
        kb = conn.execute("SELECT * FROM knowledge_bases WHERE id=?", (kb_id,)).fetchone()
        if kb is None:
            raise HTTPException(status_code=404, detail="知识库不存在")
        owner = int(kb["user_id"])
        dirs = conn.execute(
            "SELECT file_path FROM documents WHERE kb_id=? AND user_id=?", (kb_id, owner)
        ).fetchall()
        conn.execute("DELETE FROM knowledge_bases WHERE id=? AND user_id=?", (kb_id, owner))
        conn.execute("DELETE FROM chunks WHERE kb_id=? AND user_id=?", (kb_id, owner))
    for d in dirs:
        if d["file_path"]:
            shutil.rmtree(Path(d["file_path"]).parent, ignore_errors=True)
