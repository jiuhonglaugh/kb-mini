"""失效期望文档引用扫描与批量重绑。"""
from __future__ import annotations

import json

from fastapi import HTTPException

from .. import auth
from ..database import get_db
from .common import _json_loads, _parse_expected_docs, _require_editable


# ---------------------------------------------------------------- 失效文档引用重绑
def _old_doc_name_guess(conn, case_row: dict, doc_id: int) -> str:
    """用例期望文档里没存名字时，尝试从差评来源的问答引用快照里找旧文件名。"""
    qa_id = int(case_row.get("source_qa_id") or 0)
    if qa_id <= 0:
        return ""
    qa = conn.execute("SELECT sources_json FROM qa_history WHERE id=?", (qa_id,)).fetchone()
    if qa is None:
        return ""
    try:
        items = json.loads(qa["sources_json"] or "[]")
    except (TypeError, ValueError):
        return ""
    if not isinstance(items, list):
        return ""
    for it in items:
        if isinstance(it, dict) and int(it.get("doc_id") or 0) == doc_id:
            return str(it.get("filename") or "")
    return ""


def stale_doc_refs(user: dict) -> dict:
    """扫描当前用户评测集中「期望命中文档」已失效的用例，并给出同名文档重绑候选。

    失效判定：expected_docs 中的 doc_id 在 documents 表里已不存在（删除 / 误删）。
    候选匹配：按旧文件名（用例快照名，缺失时从差评来源问答的引用快照兜底）在同库文档里找同名文件；
    唯一候选时给出 suggest_doc_id，多选题留空由用户手选。
    """
    uid = int(user["id"])
    items: list[dict] = []
    total_refs = 0
    with get_db() as conn:
        docs = {
            int(r["id"]): {"doc_id": int(r["id"]), "filename": r["filename"] or "", "kb_id": int(r["kb_id"] or 0)}
            for r in conn.execute("SELECT id, filename, kb_id FROM documents").fetchall()
        }
        kb_names = {int(r["id"]): r["name"] for r in conn.execute("SELECT id, name FROM knowledge_bases").fetchall()}
        if user.get("is_super_admin"):
            ds_rows = conn.execute("SELECT id, user_id, name, kb_id, kb_ids FROM eval_datasets").fetchall()
        else:
            ds_rows = conn.execute(
                "SELECT id, user_id, name, kb_id, kb_ids FROM eval_datasets WHERE user_id=?", (uid,)
            ).fetchall()
        for ds in ds_rows:
            try:
                ds_kb_ids = [int(x) for x in _json_loads(ds["kb_ids"], [])]
            except (TypeError, ValueError):
                ds_kb_ids = []
            ds_kb_ids = [k for k in ds_kb_ids if k > 0]
            if int(ds["kb_id"] or 0) > 0 and int(ds["kb_id"]) not in ds_kb_ids:
                ds_kb_ids = [int(ds["kb_id"])] + ds_kb_ids
            cases = conn.execute(
                "SELECT * FROM eval_cases WHERE dataset_id=? ORDER BY sort_order, id", (ds["id"],)
            ).fetchall()
            for c in cases:
                case = dict(c)
                docs_ref = _parse_expected_docs(case["expected_docs"])
                refs = []
                for d in docs_ref:
                    if d["doc_id"] in docs:
                        continue
                    old_name = d.get("name") or _old_doc_name_guess(conn, case, d["doc_id"])
                    cands = []
                    if old_name:
                        scoped = [x for x in docs.values() if ds_kb_ids and x["kb_id"] in ds_kb_ids]
                        pool = scoped if scoped else list(docs.values())
                        cands = [
                            {**x, "kb_name": kb_names.get(x["kb_id"], "")}
                            for x in pool
                            if x["filename"] == old_name
                        ]
                    refs.append({
                        "doc_id": d["doc_id"], "name": old_name,
                        "candidates": cands,
                        "suggest_doc_id": cands[0]["doc_id"] if len(cands) == 1 else None,
                    })
                if refs:
                    total_refs += len(refs)
                    items.append({
                        "case_id": int(case["id"]), "dataset_id": int(ds["id"]),
                        "dataset_name": ds["name"] or "", "query": case["query"],
                        "owner_id": int(ds["user_id"] or 0), "refs": refs,
                    })
    return {"items": items, "total_refs": total_refs}


def rebind_doc_refs(payload: dict, user: dict) -> dict:
    """把失效的期望文档 doc_id 批量重绑到新文档（保留用例其它判据，去重）。

    payload.items: [{case_id, from_doc_id, to_doc_id}]；用例需归属本人（或超管），
    from_doc_id 必须在用例期望文档里，to_doc_id 必须是现存文档。
    """
    _require_editable(user)
    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise HTTPException(status_code=400, detail="缺少要重绑的条目 items")
    uid = int(user["id"])
    details: list[dict] = []
    with get_db() as conn:
        for it in items:
            if not isinstance(it, dict):
                raise HTTPException(status_code=400, detail="重绑条目格式无效")
            try:
                case_id = int(it.get("case_id"))
                from_id = int(it.get("from_doc_id"))
                to_id = int(it.get("to_doc_id"))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail="重绑条目参数无效")
            row = conn.execute(
                """SELECT c.*, d.user_id AS ds_owner FROM eval_cases c
                   JOIN eval_datasets d ON d.id=c.dataset_id WHERE c.id=?""",
                (case_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail=f"评测用例 {case_id} 不存在")
            if int(row["ds_owner"]) != uid and not user.get("is_super_admin"):
                raise HTTPException(status_code=403, detail=f"无权修改评测用例 {case_id}")
            newdoc = conn.execute("SELECT id, filename FROM documents WHERE id=?", (to_id,)).fetchone()
            if newdoc is None:
                raise HTTPException(status_code=404, detail=f"目标文档 {to_id} 不存在")
            docs = _parse_expected_docs(row["expected_docs"])
            if not any(d["doc_id"] == from_id for d in docs):
                raise HTTPException(status_code=400, detail=f"用例 {case_id} 的期望文档里没有 {from_id}")
            seen: set[int] = set()
            new_docs: list[dict] = []
            for d in docs:
                nd = {"doc_id": to_id, "name": newdoc["filename"] or d.get("name") or ""} \
                    if d["doc_id"] == from_id else d
                if nd["doc_id"] in seen:
                    continue
                seen.add(nd["doc_id"])
                new_docs.append(nd)
            conn.execute(
                "UPDATE eval_cases SET expected_docs=? WHERE id=?",
                (json.dumps(new_docs, ensure_ascii=False), case_id),
            )
            details.append({"case_id": case_id, "from_doc_id": from_id, "to_doc_id": to_id})
    auth.audit(
        uid, "web", "eval_rebind",
        "; ".join(f"case={d['case_id']} doc={d['from_doc_id']}->{d['to_doc_id']}" for d in details),
    )
    return {"ok": True, "updated": len(details), "details": details}
