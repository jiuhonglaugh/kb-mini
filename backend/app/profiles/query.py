"""接口注册表：列表/读取、默认与种子接口、作用域解析。"""
from __future__ import annotations

import sqlite3

from fastapi import HTTPException

from ..database import get_db
from . import common as C


def list_profiles(owner_id: int, kind: str, scope: str = C.SCOPE_USER) -> list[dict]:
    t = C._table(kind)
    where, oid = C._owner_clause(scope, owner_id)
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT * FROM {t} WHERE {where} ORDER BY is_default DESC, id DESC", (oid,)
        ).fetchall()
    if not rows and C._scope(scope) == C.SCOPE_USER and kind in (C.KIND_EMBEDDING, C.KIND_QA):
        ensure_seed_profile(owner_id, kind)
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM {t} WHERE {where} ORDER BY is_default DESC, id DESC", (oid,)
            ).fetchall()
    return [C._out(r, kind) for r in rows]


def get_profile(owner_id: int, kind: str, profile_id: int, scope: str = C.SCOPE_USER) -> dict:
    t = C._table(kind)
    where, oid = C._owner_clause(scope, owner_id)
    with get_db() as conn:
        row = conn.execute(
            f"SELECT * FROM {t} WHERE id=? AND {where}", (profile_id, oid)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="接口不存在")
    return C._out(row, kind)


def get_profile_raw(owner_id: int, kind: str, profile_id: int,
                    scope: str = C.SCOPE_USER) -> sqlite3.Row | None:
    """执行层用：返回含真实密钥的原始行（限定作用域归属）；不存在返回 None。"""
    t = C._table(kind)
    where, oid = C._owner_clause(scope, owner_id)
    with get_db() as conn:
        return conn.execute(
            f"SELECT * FROM {t} WHERE id=? AND {where}", (profile_id, oid)
        ).fetchone()


def get_profile_by_id(kind: str, profile_id: int) -> sqlite3.Row | None:
    """按主键取接口原始行（不校验归属）；调用方需自行校验可用性。"""
    t = C._table(kind)
    with get_db() as conn:
        return conn.execute(f"SELECT * FROM {t} WHERE id=?", (profile_id,)).fetchone()


def can_use_profile(user_id: int, row: sqlite3.Row | None) -> bool:
    """当前用户是否可选用该接口：个人接口看归属，团队接口看是否团队成员/管理员。"""
    if row is None:
        return False
    if (row["scope"] or C.SCOPE_USER) == C.SCOPE_USER:
        return int(row["user_id"]) == int(user_id)
    with get_db() as conn:
        admin = conn.execute("SELECT is_admin FROM users WHERE id=?", (user_id,)).fetchone()
        if admin and admin["is_admin"]:
            return True
        mem = conn.execute(
            "SELECT 1 FROM team_members WHERE team_id=? AND user_id=?",
            (int(row["team_id"]), int(user_id)),
        ).fetchone()
    return mem is not None


def default_profile(owner_id: int, kind: str, scope: str = C.SCOPE_USER) -> sqlite3.Row | None:
    t = C._table(kind)
    where, oid = C._owner_clause(scope, owner_id)
    with get_db() as conn:
        return conn.execute(
            f"SELECT * FROM {t} WHERE {where} AND is_default=1 LIMIT 1", (oid,)
        ).fetchone()


def ensure_seed_profile(user_id: int, kind: str) -> sqlite3.Row | None:
    """用户尚无任何接口时，用全局旧配置隐式创建一条默认个人接口（兼容新用户/自动化）。"""
    from ..config import settings
    t = C._table(kind)
    if kind not in (C.KIND_EMBEDDING, C.KIND_QA):
        # 重排序接口不提供全局种子（无接口即不重排）
        return None
    with get_db() as conn:
        existing = conn.execute(
            f"SELECT * FROM {t} WHERE scope='user' AND user_id=? ORDER BY id LIMIT 1", (user_id,)
        ).fetchone()
        if existing:
            return existing
        if conn.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone() is None:
            return None
        if kind == C.KIND_EMBEDDING:
            cur = conn.execute(
                """INSERT INTO embedding_profiles
                   (scope, user_id, created_by, name, base_url, api_key, model, dimensions,
                    batch_size, timeout, max_retries, is_default)
                   VALUES('user', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (user_id, user_id, "默认向量化接口", settings.embedding_base_url, settings.embedding_api_key,
                 settings.embedding_model, settings.embedding_dimensions, settings.embedding_batch_size,
                 settings.embedding_timeout, settings.embedding_max_retries),
            )
        else:
            cur = conn.execute(
                """INSERT INTO qa_profiles
                   (scope, user_id, created_by, name, base_url, api_key, model, enabled, timeout, is_default)
                   VALUES('user', ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (user_id, user_id, "默认问答接口", settings.qa_base_url, settings.qa_api_key,
                 settings.qa_model, int(settings.qa_enabled), settings.qa_timeout),
            )
        return conn.execute(f"SELECT * FROM {t} WHERE id=?", (cur.lastrowid,)).fetchone()


def ensure_team_seed_profile(team_id: int, from_user_id: int, kind: str) -> sqlite3.Row | None:
    """团队还没有任何接口时，从指定用户的默认个人接口复制一条「团队默认接口」。

    触发时机：首次为团队建库（或首次以团队身份问答复用团队问答接口时），
    之后由团队 owner/admin 在团队设置里维护，不再依赖原创建者的个人账号。
    """
    t = C._table(kind)
    with get_db() as conn:
        existing = conn.execute(
            f"SELECT * FROM {t} WHERE scope='team' AND team_id=? ORDER BY id LIMIT 1", (team_id,)
        ).fetchone()
    if existing:
        return existing
    seed = default_profile(from_user_id, kind, C.SCOPE_USER) or ensure_seed_profile(from_user_id, kind)
    if seed is None:
        return None
    with get_db() as conn:
        if kind == C.KIND_EMBEDDING:
            cur = conn.execute(
                """INSERT INTO embedding_profiles
                   (scope, user_id, team_id, created_by, name, base_url, api_key, model, dimensions,
                    batch_size, timeout, max_retries, probe_text, is_default)
                   VALUES('team', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (from_user_id, team_id, from_user_id, "团队默认向量化接口", seed["base_url"], seed["api_key"],
                 seed["model"], seed["dimensions"], seed["batch_size"], seed["timeout"],
                 seed["max_retries"], seed["probe_text"]),
            )
        else:
            cur = conn.execute(
                """INSERT INTO qa_profiles
                   (scope, user_id, team_id, created_by, name, base_url, api_key, model, enabled, timeout, is_default)
                   VALUES('team', ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (from_user_id, team_id, from_user_id, "团队默认问答接口", seed["base_url"], seed["api_key"],
                 seed["model"], seed["enabled"], seed["timeout"]),
            )
        return conn.execute(f"SELECT * FROM {t} WHERE id=?", (cur.lastrowid,)).fetchone()


def resolve_profile(user_id: int, kind: str, profile_id: int | None) -> sqlite3.Row:
    """个人作用域解析：按 id 取接口；未指定则取默认；无默认则取任意一个；都没有则用全局配置隐式建默认。"""
    if profile_id is not None:
        row = get_profile_raw(user_id, kind, profile_id)
        if row is None:
            raise HTTPException(status_code=404, detail="指定的接口不存在")
        return row
    row = default_profile(user_id, kind)
    if row is None:
        with get_db() as conn:
            row = conn.execute(
                f"SELECT * FROM {C._table(kind)} WHERE scope='user' AND user_id=? ORDER BY id LIMIT 1", (user_id,)
            ).fetchone()
    if row is None:
        row = ensure_seed_profile(user_id, kind)
    if row is None:
        raise HTTPException(status_code=400, detail="尚未配置任何接口，请先在系统设置中添加")
    return row


def resolve_team_profile(team_id: int, kind: str, profile_id: int | None = None) -> sqlite3.Row | None:
    """团队作用域解析：显式指定 → 团队默认 → 任意一条团队接口 → None（由调用方回退全局配置）。"""
    if profile_id is not None:
        row = get_profile_raw(team_id, kind, profile_id, C.SCOPE_TEAM)
        if row is None:
            raise HTTPException(status_code=404, detail="指定的团队接口不存在")
        return row
    row = default_profile(team_id, kind, C.SCOPE_TEAM)
    if row is None:
        with get_db() as conn:
            row = conn.execute(
                f"SELECT * FROM {C._table(kind)} WHERE scope='team' AND team_id=? ORDER BY id LIMIT 1",
                (team_id,),
            ).fetchone()
    return row
