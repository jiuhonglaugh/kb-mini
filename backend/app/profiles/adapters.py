"""接口注册表：执行层 cfg 转换与重排/问答接口解析。"""
from __future__ import annotations

import json
import sqlite3

from fastapi import HTTPException

from ..database import get_db
from . import common as C
from .query import can_use_profile, get_profile_by_id


def to_embedding_cfg(row: sqlite3.Row) -> dict:
    """转成 embedding.py / vectorstore 需要的 embedding_* 配置 dict（含真实密钥）。"""
    return {
        "embedding_base_url": row["base_url"],
        "embedding_api_key": row["api_key"],
        "embedding_model": row["model"],
        "embedding_dimensions": row["dimensions"],
        "embedding_batch_size": row["batch_size"],
        "embedding_timeout": row["timeout"],
        "embedding_max_retries": row["max_retries"],
        "embedding_probe_text": row["probe_text"],
    }


def to_qa_cfg(row: sqlite3.Row) -> dict:
    return {
        "qa_enabled": bool(row["enabled"]),
        "qa_base_url": row["base_url"],
        "qa_api_key": row["api_key"],
        "qa_model": row["model"],
        "qa_timeout": row["timeout"],
    }


def to_rerank_cfg(row: sqlite3.Row) -> dict:
    """转成 rerank.py 需要的配置 dict（含真实密钥）。"""
    return {
        "rerank_base_url": row["base_url"],
        "rerank_api_key": row["api_key"],
        "rerank_model": row["model"],
        "rerank_timeout": row["timeout"],
        "rerank_enabled": bool(row["enabled"]),
    }


def to_ocr_cfg(row: sqlite3.Row) -> dict:
    """转成 OCR 执行层配置 dict（含真实密钥）；options 还原为字典。"""
    try:
        options = json.loads(row["options"] or "{}")
    except Exception:  # noqa: BLE001
        options = {}
    if not isinstance(options, dict):
        options = {}
    return {
        "engine": row["engine"] or "local",
        "model_id": row["model_id"] or "",
        "base_url": row["base_url"],
        "api_key": row["api_key"],
        "model": row["model"],
        "options": options,
        "timeout": row["timeout"],
        "enabled": bool(row["enabled"]),
    }


def has_usable_qa_profile(user_id: int) -> bool:
    """是否存在可用的问答接口：本人已启用且填了 API Key 的个人问答接口，
    或所属团队里任一已启用且填了 Key 的团队问答接口（供前端「问答」按钮判定可用）。"""
    with get_db() as conn:
        row = conn.execute(
            "SELECT 1 FROM qa_profiles WHERE scope='user' AND user_id=? AND enabled=1 "
            "AND TRIM(COALESCE(api_key,''))<>'' LIMIT 1",
            (int(user_id),),
        ).fetchone()
        if row is not None:
            return True
        row = conn.execute(
            "SELECT 1 FROM qa_profiles qp JOIN team_members tm ON tm.team_id = qp.team_id "
            "WHERE qp.scope='team' AND tm.user_id=? AND qp.enabled=1 "
            "AND TRIM(COALESCE(qp.api_key,''))<>'' LIMIT 1",
            (int(user_id),),
        ).fetchone()
        return row is not None


def resolve_rerank_profile(
    user_id: int, team_id: int | None = None, explicit_id: int | None = None,
    kb_profile_id: int | None = None,
) -> sqlite3.Row | None:
    """重排序接口解析链（仅返回已启用的接口，都没有返回 None 表示跳过重排）。

    显式指定（须本人可用）-> 知识库绑定接口（须本人可用，不可用则回退）
    -> 同一团队的默认团队重排接口（无则任意一条团队接口）
    -> 个人默认重排接口（无则任意一条个人接口）-> None。
    """
    if explicit_id is not None:
        row = get_profile_by_id(C.KIND_RERANK, int(explicit_id))
        if row is None or not can_use_profile(user_id, row):
            raise HTTPException(status_code=404, detail="指定的重排序接口不存在")
        return row if int(row["enabled"] or 0) else None
    if kb_profile_id is not None:
        row = get_profile_by_id(C.KIND_RERANK, int(kb_profile_id))
        if row is not None and can_use_profile(user_id, row) and int(row["enabled"] or 0):
            return row
    if team_id:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM rerank_profiles WHERE scope='team' AND team_id=? AND enabled=1 "
                "ORDER BY is_default DESC, id ASC LIMIT 1",
                (int(team_id),),
            ).fetchone()
        if row is not None:
            return row
    with get_db() as conn:
        return conn.execute(
            "SELECT * FROM rerank_profiles WHERE scope='user' AND user_id=? AND enabled=1 "
            "ORDER BY is_default DESC, id ASC LIMIT 1",
            (int(user_id),),
        ).fetchone()
