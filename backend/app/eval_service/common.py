"""评测服务共用：常量、JSON/关键词/期望文档解析、用例归一化与权限校验。"""
from __future__ import annotations

import json
import re
from typing import Any

from fastapi import HTTPException

from ..permissions import is_readonly_user

MAX_CASES = 50


def _json_loads(raw: Any, default: Any) -> Any:
    try:
        return json.loads(raw or "")
    except (TypeError, ValueError):
        return default


def _split_keywords(raw: str) -> list[str]:
    """兼容 `|` / 换行 / 分号，以及没有显式分隔符时用空格分隔的多个关键词。"""
    parts = re.split(r"[|\n；;]+", str(raw or ""))
    parts = [p.strip() for p in parts if p.strip()]
    if len(parts) == 1 and any(ch.isspace() for ch in parts[0]):
        return [x for x in parts[0].split() if x]
    return parts


def _parse_expected_docs(raw: Any) -> list[dict]:
    """兼容 [1,2]、[{"doc_id":1,"name":"a.pdf"}] 或 JSON 字符串。"""
    data = _json_loads(raw, []) if isinstance(raw, str) else (raw or [])
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    seen: set[int] = set()
    for entry in data:
        if isinstance(entry, dict):
            try:
                doc_id = int(entry.get("doc_id"))
            except (TypeError, ValueError):
                continue
            name = str(entry.get("name") or "")
        else:
            try:
                doc_id = int(entry)
            except (TypeError, ValueError):
                continue
            name = ""
        if doc_id > 0 and doc_id not in seen:
            seen.add(doc_id)
            out.append({"doc_id": doc_id, "name": name})
    return out


def _normalize_case(row: dict) -> dict:
    docs = _parse_expected_docs(row.get("expected_docs"))
    kw = str(row.get("expected_kw") or "")
    criterion = "doc" if docs else ("keyword" if _split_keywords(kw) else "none")
    return {
        "id": row["id"],
        "dataset_id": row["dataset_id"],
        "query": row["query"],
        "expected_docs": docs,
        "expected_kw": kw,
        "criterion": criterion,
        "note": row.get("note") or "",
        "source": row.get("source") or "manual",
        "source_qa_id": int(row.get("source_qa_id") or 0),
        "sort_order": row.get("sort_order") or 0,
        "created_at": row.get("created_at") or "",
    }


def _get_dataset(conn, dataset_id: int, user: dict) -> dict:
    row = conn.execute("SELECT * FROM eval_datasets WHERE id=?", (dataset_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="评测集不存在")
    if int(row["user_id"]) != int(user["id"]) and not user.get("is_super_admin"):
        raise HTTPException(status_code=403, detail="无权访问他人的评测集")
    d = dict(row)
    d["kb_ids"] = _json_loads(d.get("kb_ids"), [])
    return d


def _require_editable(user: dict) -> None:
    if is_readonly_user(user):
        raise HTTPException(status_code=403, detail="只读用户不可创建或修改评测集")


def _case_input(payload: dict) -> tuple[str, str, str, str]:
    query = str(payload.get("query") or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="问题不能为空")
    docs = _parse_expected_docs(payload.get("expected_docs"))
    kw = str(payload.get("expected_kw") or "").strip()
    if not docs and not _split_keywords(kw):
        raise HTTPException(
            status_code=400,
            detail="请至少填写一个期望命中文档或期望关键词，否则无法计算评测指标",
        )
    return query, json.dumps(docs, ensure_ascii=False), kw, str(payload.get("note") or "").strip()
