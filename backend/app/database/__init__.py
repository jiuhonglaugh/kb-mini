"""SQLite 数据层：单文件存储，WAL 模式，所有业务表都带 user_id 以便强制隔离。"""
from __future__ import annotations

import re
import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

from ..config import DB_PATH
from ..schema import SCHEMA
from .connection import _local, connect, get_db
from .audit_context import (
    _AUDIT_DOC_RE,
    _AUDIT_KB_RE,
    _AUDIT_TEAM_RE,
    resolve_audit_context,
)
from ..migrations import (
    _dedup_token_names,
    _drop_kb_fk,
    _migrate_kb_rerank,
    _migrate_profile_scope,
    _migrate_profiles,
    _migrate_team,
    ensure_columns,
)
from .init import init_db

__all__ = [
    "_AUDIT_DOC_RE",
    "_AUDIT_KB_RE",
    "_AUDIT_TEAM_RE",
    "_dedup_token_names",
    "_drop_kb_fk",
    "_local",
    "_migrate_kb_rerank",
    "_migrate_profile_scope",
    "_migrate_profiles",
    "_migrate_team",
    "ensure_columns",
    "connect",
    "get_db",
    "init_db",
    "resolve_audit_context",
    "DB_PATH",
    "SCHEMA",
    "re",
    "sqlite3",
    "threading",
    "contextmanager",
    "Iterator",
]
