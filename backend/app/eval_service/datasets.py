"""评测集与用例管理：评测集增删改查、用例增删改与批量导入。"""
from __future__ import annotations

import json
import re

from fastapi import HTTPException

from ..database import get_db
from .common import (
    MAX_CASES,
    _case_input,
    _get_dataset,
    _json_loads,
    _normalize_case,
    _require_editable,
    _split_keywords,
)
from .runs import _normalize_run_summary


def list_datasets(user: dict) -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(
            """SELECT d.*,
                      (SELECT COUNT(*) FROM eval_cases c WHERE c.dataset_id=d.id) AS case_count,
                      (SELECT MAX(created_at) FROM eval_runs r WHERE r.dataset_id=d.id) AS last_run_at,
                      (SELECT COUNT(*) FROM eval_runs r WHERE r.dataset_id=d.id) AS run_count
               FROM eval_datasets d
               WHERE d.user_id=? OR ?
               ORDER BY d.updated_at DESC, d.id DESC""",
            (user["id"], 1 if user.get("is_super_admin") else 0),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["kb_ids"] = _json_loads(d.get("kb_ids"), [])
            d["owner"] = int(d["user_id"]) != int(user["id"])
            out.append(d)
        return out


def get_dataset(dataset_id: int, user: dict, with_cases: bool = True) -> dict:
    with get_db() as conn:
        d = _get_dataset(conn, dataset_id, user)
        if with_cases:
            rows = conn.execute(
                "SELECT * FROM eval_cases WHERE dataset_id=? ORDER BY sort_order, id",
                (dataset_id,),
            ).fetchall()
            d["cases"] = [_normalize_case(dict(r)) for r in rows]
            d["case_count"] = len(d["cases"])
        else:
            d["case_count"] = conn.execute(
                "SELECT COUNT(*) FROM eval_cases WHERE dataset_id=?", (dataset_id,)
            ).fetchone()[0]
        d["run_count"] = conn.execute(
            "SELECT COUNT(*) FROM eval_runs WHERE dataset_id=?", (dataset_id,)
        ).fetchone()[0]
        runs = conn.execute(
            "SELECT * FROM eval_runs WHERE dataset_id=? ORDER BY id DESC LIMIT 10",
            (dataset_id,),
        ).fetchall()
        d["recent_runs"] = [_normalize_run_summary(dict(r)) for r in runs]
        return d


def create_dataset(payload: dict, user: dict) -> dict:
    _require_editable(user)
    name = str(payload.get("name") or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="评测集名称不能为空")
    kb_id = int(payload.get("kb_id") or 0)
    kb_ids = payload.get("kb_ids") or []
    if not isinstance(kb_ids, list):
        kb_ids = []
    kb_ids = [int(x) for x in kb_ids if str(x).isdigit()]
    cases = payload.get("cases") or []
    if not isinstance(cases, list):
        cases = []
    if len(cases) > MAX_CASES:
        raise HTTPException(status_code=400, detail=f"单个评测集最多 {MAX_CASES} 条用例")
    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO eval_datasets (user_id, name, description, kb_id, kb_ids)
               VALUES(?,?,?,?,?)""",
            (user["id"], name, str(payload.get("description") or "").strip(),
             kb_id, json.dumps(kb_ids)),
        )
        ds_id = cur.lastrowid
        for idx, c in enumerate(cases):
            q, docs, kw, note = _case_input(c)
            conn.execute(
                """INSERT INTO eval_cases (dataset_id, query, expected_docs, expected_kw, note, sort_order)
                   VALUES(?,?,?,?,?,?)""",
                (ds_id, q, docs, kw, note, idx),
            )
    return get_dataset(ds_id, user)


def update_dataset(dataset_id: int, payload: dict, user: dict) -> dict:
    _require_editable(user)
    with get_db() as conn:
        d = _get_dataset(conn, dataset_id, user)
        if int(d["user_id"]) != int(user["id"]):
            raise HTTPException(status_code=403, detail="不可修改他人的评测集")
        name = str(payload.get("name") or d["name"]).strip()
        if not name:
            raise HTTPException(status_code=400, detail="评测集名称不能为空")
        kb_ids = payload.get("kb_ids", d["kb_ids"]) or []
        kb_ids = [int(x) for x in kb_ids if str(x).isdigit()] if isinstance(kb_ids, list) else []
        conn.execute(
            """UPDATE eval_datasets SET name=?, description=?, kb_id=?, kb_ids=?,
               updated_at=datetime('now') WHERE id=?""",
            (name, str(payload.get("description") if payload.get("description") is not None
                       else d["description"] or "").strip(),
             int(payload.get("kb_id") if payload.get("kb_id") is not None else d["kb_id"]),
             json.dumps(kb_ids), dataset_id),
        )
    return get_dataset(dataset_id, user)


def delete_dataset(dataset_id: int, user: dict) -> None:
    _require_editable(user)
    with get_db() as conn:
        d = _get_dataset(conn, dataset_id, user)
        if int(d["user_id"]) != int(user["id"]):
            raise HTTPException(status_code=403, detail="不可删除他人的评测集")
        conn.execute("DELETE FROM eval_datasets WHERE id=?", (dataset_id,))


def add_case(dataset_id: int, payload: dict, user: dict) -> dict:
    _require_editable(user)
    q, docs, kw, note = _case_input(payload)
    with get_db() as conn:
        _get_dataset(conn, dataset_id, user)
        n = conn.execute("SELECT COUNT(*) FROM eval_cases WHERE dataset_id=?", (dataset_id,)).fetchone()[0]
        if n >= MAX_CASES:
            raise HTTPException(status_code=400, detail=f"单个评测集最多 {MAX_CASES} 条用例")
        cur = conn.execute(
            """INSERT INTO eval_cases (dataset_id, query, expected_docs, expected_kw, note, sort_order)
               VALUES(?,?,?,?,?,?)""",
            (dataset_id, q, docs, kw, note, n),
        )
        row = conn.execute("SELECT * FROM eval_cases WHERE id=?", (cur.lastrowid,)).fetchone()
        conn.execute("UPDATE eval_datasets SET updated_at=datetime('now') WHERE id=?", (dataset_id,))
        return _normalize_case(dict(row))


def add_cases_bulk(dataset_id: int, payload: dict, user: dict) -> list[dict]:
    """批量导入：每行「问题<TAB>期望关键词或期望文档名」，也支持只填问题+关键词。"""
    _require_editable(user)
    raw = str(payload.get("text") or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="请粘贴要导入的用例文本")
    with get_db() as conn:
        _get_dataset(conn, dataset_id, user)
        n = conn.execute("SELECT COUNT(*) FROM eval_cases WHERE dataset_id=?", (dataset_id,)).fetchone()[0]
        docs = conn.execute(
            """SELECT d.id, d.filename FROM documents d
               JOIN knowledge_bases k ON k.id=d.kb_id
               WHERE d.user_id=? OR k.user_id=?""",
            (user["id"], user["id"]),
        ).fetchall()
        by_name = {str(r["filename"]).strip().lower(): int(r["id"]) for r in docs}
        added = []
        for line in raw.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if n + len(added) >= MAX_CASES:
                break
            parts = re.split(r"[\t]+", line, maxsplit=1)
            q = parts[0].strip()
            exp = parts[1].strip() if len(parts) > 1 else ""
            if not q:
                continue
            # 期望列若匹配到已知文档名，按文档 ID 精确判定；否则当关键词处理
            matched_docs = []
            if exp:
                exp_lower = exp.lower()
                for name, doc_id in by_name.items():
                    if exp_lower == name or (len(name) >= 4 and name in exp_lower):
                        matched_docs.append({"doc_id": doc_id, "name": name})
            if matched_docs:
                docs_json, kw = json.dumps(matched_docs[:5], ensure_ascii=False), exp
            else:
                docs_json, kw = "[]", exp
            if not matched_docs and not _split_keywords(kw):
                continue
            cur = conn.execute(
                """INSERT INTO eval_cases (dataset_id, query, expected_docs, expected_kw, note, sort_order)
                   VALUES(?,?,?,?,?,?)""",
                (dataset_id, q, docs_json, kw, "", n + len(added)),
            )
            row = conn.execute("SELECT * FROM eval_cases WHERE id=?", (cur.lastrowid,)).fetchone()
            added.append(_normalize_case(dict(row)))
        if added:
            conn.execute("UPDATE eval_datasets SET updated_at=datetime('now') WHERE id=?", (dataset_id,))
        return added


def update_case(case_id: int, payload: dict, user: dict) -> dict:
    _require_editable(user)
    q, docs, kw, note = _case_input(payload)
    with get_db() as conn:
        row = conn.execute("SELECT * FROM eval_cases WHERE id=?", (case_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="用例不存在")
        _get_dataset(conn, row["dataset_id"], user)
        conn.execute(
            """UPDATE eval_cases SET query=?, expected_docs=?, expected_kw=?, note=? WHERE id=?""",
            (q, docs, kw, note, case_id),
        )
        conn.execute("UPDATE eval_datasets SET updated_at=datetime('now') WHERE id=?", (row["dataset_id"],))
        updated = conn.execute("SELECT * FROM eval_cases WHERE id=?", (case_id,)).fetchone()
        return _normalize_case(dict(updated))


def delete_case(case_id: int, user: dict) -> None:
    _require_editable(user)
    with get_db() as conn:
        row = conn.execute("SELECT * FROM eval_cases WHERE id=?", (case_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="用例不存在")
        _get_dataset(conn, row["dataset_id"], user)
        conn.execute("DELETE FROM eval_cases WHERE id=?", (case_id,))
