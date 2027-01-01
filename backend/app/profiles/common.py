"""接口注册表：类型常量、作用域过滤与输出脱敏。"""
from __future__ import annotations

import json
import sqlite3

KIND_EMBEDDING = "embedding"
KIND_QA = "qa"
KIND_RERANK = "rerank"
KIND_OCR = "ocr"

SCOPE_USER = "user"
SCOPE_TEAM = "team"

_TABLE = {KIND_EMBEDDING: "embedding_profiles", KIND_QA: "qa_profiles", KIND_RERANK: "rerank_profiles",
          KIND_OCR: "ocr_profiles"}


def _table(kind: str) -> str:
    if kind not in _TABLE:
        raise ValueError(f"未知接口类型: {kind}")
    return _TABLE[kind]


def _scope(scope: str | None) -> str:
    return SCOPE_TEAM if scope == SCOPE_TEAM else SCOPE_USER


def _owner_clause(scope: str, owner_id: int) -> tuple[str, int]:
    """作用域过滤条件：个人用 user_id，团队用 team_id。"""
    if _scope(scope) == SCOPE_TEAM:
        return "scope='team' AND team_id=?", int(owner_id)
    return "scope='user' AND user_id=?", int(owner_id)


def _mask(v: str) -> str:
    v = str(v or "")
    if not v:
        return ""
    if len(v) <= 6:
        return "*" * len(v)
    return v[:3] + "*" * (len(v) - 6) + v[-3:]


def _out(row: sqlite3.Row, kind: str) -> dict:
    d = dict(row)
    d["api_key"] = _mask(d.get("api_key", ""))
    d["api_key_set"] = bool(d.get("api_key", ""))
    d["scope"] = d.get("scope") or SCOPE_USER
    for k in ("is_default", "enabled"):
        if k in d:
            d[k] = bool(d[k])
    if isinstance(d.get("options"), str):
        try:
            d["options"] = json.loads(d["options"] or "{}")
        except Exception:  # noqa: BLE001
            d["options"] = {}
    return d
