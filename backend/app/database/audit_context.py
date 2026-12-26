"""从审计详情 / 关联表推断 kb_id 与 team_id（供团队维度筛选与回填使用）。"""
from __future__ import annotations

import re
import sqlite3

# 审计详情里的线索：kb=12 / doc=34 / team=56
_AUDIT_KB_RE = re.compile(r"\bkb=(\d+)")
_AUDIT_DOC_RE = re.compile(r"\bdoc=(\d+)")
_AUDIT_TEAM_RE = re.compile(r"\bteam=(\d+)")


def resolve_audit_context(
    conn: sqlite3.Connection, detail: str, kb_id: int = 0, team_id: int = 0
) -> tuple[int, int]:
    """从审计详情与关联表补全 kb_id / team_id，供团队维度筛选使用。

    不猜测用户所属团队，避免把个人空间操作误归到团队；只认显式 kb/doc/team 线索。
    """
    kb_id = int(kb_id or 0)
    team_id = int(team_id or 0)
    detail = detail or ""
    if not kb_id:
        m = _AUDIT_KB_RE.search(detail)
        if m:
            kb_id = int(m.group(1))
        else:
            m = _AUDIT_DOC_RE.search(detail)
            if m:
                row = conn.execute(
                    "SELECT kb_id FROM documents WHERE id=?", (int(m.group(1)),)
                ).fetchone()
                if row:
                    kb_id = int(row["kb_id"] or 0)
    if not team_id and kb_id:
        row = conn.execute(
            "SELECT team_id FROM knowledge_bases WHERE id=?", (kb_id,)
        ).fetchone()
        if row and row["team_id"] is not None:
            team_id = int(row["team_id"])
    if not team_id:
        m = _AUDIT_TEAM_RE.search(detail)
        if m:
            team_id = int(m.group(1))
    return kb_id, team_id
