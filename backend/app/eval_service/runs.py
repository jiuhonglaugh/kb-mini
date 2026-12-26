"""评测运行：执行 A/B 双轨评测（或单轨）、落库、运行记录查询与删除。"""
from __future__ import annotations

import json
import time
from typing import Any

from fastapi import HTTPException

from .. import auth, params, profiles, services as _svc
from ..database import get_db
from .common import _get_dataset, _json_loads, _normalize_case, _require_editable
from .metrics import _run_track, _track_summary

_TRACKS = ("recall", "rerank")


def _normalize_run_summary(row: dict) -> dict:
    m = _json_loads(row.get("metrics_json"), {})
    # 单轨模式（仅未重排 / 仅已重排）只落了一轨指标，补齐空轨避免前端误判缺字段
    m.setdefault("recall", {})
    m.setdefault("rerank", {})
    return {
        "id": row["id"],
        "dataset_id": row["dataset_id"],
        "mode": row["mode"],
        "top_k": row["top_k"],
        "threshold": row["threshold"],
        "hybrid": int(row["hybrid"]),
        "case_count": row["case_count"],
        "valid_count": row["valid_count"],
        "elapsed_ms": row["elapsed_ms"],
        "created_at": row["created_at"],
        "metrics": m,
    }


def run_eval(dataset_id: int, payload: dict, user: dict) -> dict:
    """执行一次评测。mode=ab 时同题跑未重排与已重排两轨并给出增益。"""
    _require_editable(user)
    mode = str(payload.get("mode") or "ab")
    if mode not in ("ab", "recall", "rerank"):
        raise HTTPException(status_code=400, detail="运行模式仅支持 ab / recall / rerank")
    tracks = _TRACKS if mode == "ab" else (mode,)
    # 与网页召回 / 问答 / MCP 同一套解析（此前这里直接读全局 settings，绕过了个人设置与系统参数）
    prm = params.resolve(
        int(user["id"]), top_k=payload.get("top_k"), threshold=payload.get("threshold"),
        hybrid=payload.get("hybrid"),
    )
    top_k = max(1, min(20, prm["top_k"]))
    threshold = prm["threshold"]
    hybrid = prm["hybrid"]
    embed_profile_id = payload.get("embed_profile_id")
    rerank_profile_id = payload.get("rerank_profile_id")

    with get_db() as conn:
        ds = _get_dataset(conn, dataset_id, user)
        cases = conn.execute(
            "SELECT * FROM eval_cases WHERE dataset_id=? ORDER BY sort_order, id",
            (dataset_id,),
        ).fetchall()
    if not cases:
        raise HTTPException(status_code=400, detail="评测集还没有用例，请先添加至少一条用例")
    cases = [_normalize_case(dict(c)) for c in cases]
    valid_cases = [c for c in cases if c["criterion"] != "none"]
    if not valid_cases:
        raise HTTPException(status_code=400, detail="用例缺少期望文档或关键词，无法评分")

    kb_ids = payload.get("kb_ids")
    if kb_ids is None:
        kb_ids = ds["kb_ids"]
    kb_ids = [int(x) for x in kb_ids if str(x).isdigit()] if isinstance(kb_ids, list) else []
    kb_id = int(payload.get("kb_id") if payload.get("kb_id") is not None else ds["kb_id"])

    # 提前校验重排序接口可用性，避免逐题失败
    if "rerank" in tracks:
        team_id = None
        target_kbs: list[dict] = []
        try:
            # 未指定 kb_id / kb_ids 表示按可见范围检索全部知识库，这里同样要解析出目标库
            target_kbs = _svc._target_kb_rows(user["id"], kb_id or None, kb_ids or None)
        except HTTPException:
            target_kbs = []
        tids = {int(k["team_id"]) for k in target_kbs if k.get("team_id") is not None}
        if len(tids) == 1 and all(k.get("team_id") is not None for k in target_kbs):
            team_id = next(iter(tids))
        kb_rr_pid = _svc._kb_rerank_override(target_kbs)[0] if target_kbs else None
        if profiles.resolve_rerank_profile(user["id"], team_id, rerank_profile_id, kb_rr_pid) is None:
            raise HTTPException(
                status_code=400,
                detail="未配置可用的重排序接口，无法运行重排/AB 评测；请先在「系统设置 → 重排序接口」添加，或选择「仅未重排」模式",
            )

    opts = {
        "kb_id": kb_id or None, "kb_ids": kb_ids or None,
        "top_k": top_k, "threshold": threshold, "hybrid": hybrid,
        "embed_profile_id": int(embed_profile_id) if str(embed_profile_id or "").isdigit() else None,
        "rerank_profile_id": int(rerank_profile_id) if str(rerank_profile_id or "").isdigit() else None,
    }
    t_start = time.perf_counter()
    results: list[dict] = []
    for case in cases:
        expected_label = (
            "文档：" + "、".join(d["name"] or str(d["doc_id"]) for d in case["expected_docs"])
            if case["criterion"] == "doc" else "关键词：" + case["expected_kw"]
        )
        for track in tracks:
            m = _run_track(user, case, track, opts) if case["criterion"] != "none" else {
                "hits": [], "recall_at_k": 0, "mrr": 0, "ndcg": 0, "hit_rate": 0,
                "hit_count": 0, "relevant_total": 0, "low_count": 0,
                "applied": 0, "fallback_reason": "no_criterion", "elapsed_ms": 0,
            }
            results.append({
                "case_id": case["id"], "track": track, "query": case["query"],
                "expected": expected_label, **m,
            })
    total_ms = int((time.perf_counter() - t_start) * 1000)

    metrics: dict[str, Any] = {}
    for track in tracks:
        rows = [r for r in results if r["track"] == track]
        metrics[track] = _track_summary(rows)
    if mode == "ab":
        a, b = metrics["recall"], metrics["rerank"]
        metrics["delta"] = {
            "recall_at_k": round(b["recall_at_k"] - a["recall_at_k"], 4),
            "mrr": round(b["mrr"] - a["mrr"], 4),
            "ndcg": round(b["ndcg"] - a["ndcg"], 4),
            "hit_rate": round(b["hit_rate"] - a["hit_rate"], 4),
            "avg_elapsed_ms": b["avg_elapsed_ms"] - a["avg_elapsed_ms"],
        }
        by_case: dict[int, dict] = {}
        for r in results:
            by_case.setdefault(r["case_id"], {})[r["track"]] = r
        improved = regressed = same = 0
        for pair in by_case.values():
            a_r, b_r = pair.get("recall"), pair.get("rerank")
            if not a_r or not b_r:
                continue
            d = round(b_r["recall_at_k"] - a_r["recall_at_k"], 6) or round(b_r["ndcg"] - a_r["ndcg"], 6)
            if d > 0:
                improved += 1
            elif d < 0:
                regressed += 1
            else:
                same += 1
        metrics["delta"]["improved"] = improved
        metrics["delta"]["regressed"] = regressed
        metrics["delta"]["same"] = same

    rr_model = ""
    rr_profile_id = opts["rerank_profile_id"]
    if "rerank" in tracks:
        hit = next((r for r in results if r["track"] == "rerank" and r["applied"]), None)
        if hit:
            rr_model = hit["model"] or hit["profile_name"]
            rr_profile_id = rr_profile_id or hit["profile_id"] or None

    with get_db() as conn:
        cur = conn.execute(
            """INSERT INTO eval_runs
               (dataset_id, user_id, mode, kb_scope, top_k, threshold, hybrid,
                embed_profile_id, rerank_profile_id, rerank_model, case_count, valid_count,
                metrics_json, elapsed_ms)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (dataset_id, user["id"], mode, json.dumps(kb_ids), top_k, threshold,
             1 if hybrid else 0, opts["embed_profile_id"], rr_profile_id,
             rr_model, len(cases), len(valid_cases),
             json.dumps(metrics, ensure_ascii=False), total_ms),
        )
        run_id = cur.lastrowid
        for r in results:
            conn.execute(
                """INSERT INTO eval_results
                   (run_id, case_id, track, query, expected, hits_json, recall_at_k, mrr,
                    ndcg, hit_rate, hit_count, relevant_total, low_count, applied,
                    fallback_reason, elapsed_ms)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (run_id, r["case_id"], r["track"], r["query"], r["expected"],
                 json.dumps(r["hits"], ensure_ascii=False), r["recall_at_k"], r["mrr"],
                 r["ndcg"], r["hit_rate"], r["hit_count"], r["relevant_total"],
                 r["low_count"], r["applied"], r["fallback_reason"], r["elapsed_ms"]),
            )
    auth.audit(
        user["id"], "web", "eval_run",
        f"dataset={dataset_id} mode={mode} cases={len(valid_cases)}",
    )
    return get_run(run_id, user)


def list_runs(user: dict, dataset_id: int | None = None, limit: int = 30) -> list[dict]:
    limit = max(1, min(100, int(limit or 30)))
    with get_db() as conn:
        sql = """SELECT r.* FROM eval_runs r
                 LEFT JOIN eval_datasets d ON d.id=r.dataset_id
                 WHERE (r.user_id=? OR ?)"""
        args: list[Any] = [user["id"], 1 if user.get("is_super_admin") else 0]
        if dataset_id:
            sql += " AND r.dataset_id=?"
            args.append(dataset_id)
        sql += " ORDER BY r.id DESC LIMIT ?"
        args.append(limit)
        rows = conn.execute(sql, tuple(args)).fetchall()
        return [_normalize_run_summary(dict(r)) for r in rows]


def _get_run_row(conn, run_id: int, user: dict) -> dict:
    row = conn.execute(
        """SELECT r.*, d.name AS dataset_name FROM eval_runs r
           LEFT JOIN eval_datasets d ON d.id=r.dataset_id WHERE r.id=?""",
        (run_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="评测运行记录不存在")
    if int(row["user_id"]) != int(user["id"]) and not user.get("is_super_admin"):
        raise HTTPException(status_code=403, detail="无权访问他人的评测记录")
    return dict(row)


def get_run(run_id: int, user: dict) -> dict:
    with get_db() as conn:
        r = _get_run_row(conn, run_id, user)
        rows = conn.execute(
            "SELECT * FROM eval_results WHERE run_id=? ORDER BY case_id, track",
            (run_id,),
        ).fetchall()
    out = _normalize_run_summary(r)
    out["dataset_name"] = r.get("dataset_name") or ""
    out["kb_scope"] = _json_loads(r.get("kb_scope"), [])
    out["threshold"] = float(r["threshold"])
    out["hybrid"] = int(r["hybrid"])
    out["embed_profile_id"] = r["embed_profile_id"]
    out["rerank_profile_id"] = r["rerank_profile_id"]
    out["rerank_model"] = r.get("rerank_model") or ""
    # 按用例归并两轨，方便前端并排对照
    by_case: dict[int, dict] = {}
    for row in rows:
        d = dict(row)
        cid = int(d["case_id"])
        entry = by_case.setdefault(cid, {"case_id": cid, "query": d["query"], "expected": d["expected"]})
        entry[d["track"]] = {
            "recall_at_k": d["recall_at_k"], "mrr": d["mrr"], "ndcg": d["ndcg"],
            "hit_rate": d["hit_rate"], "hit_count": d["hit_count"],
            "relevant_total": d["relevant_total"], "low_count": d["low_count"],
            "applied": d["applied"], "fallback_reason": d["fallback_reason"],
            "elapsed_ms": d["elapsed_ms"], "hits": _json_loads(d["hits_json"], []),
        }
    out["cases"] = list(by_case.values())
    return out


def delete_run(run_id: int, user: dict) -> None:
    with get_db() as conn:
        r = _get_run_row(conn, run_id, user)
        if int(r["user_id"]) != int(user["id"]):
            raise HTTPException(status_code=403, detail="不可删除他人的评测记录")
        conn.execute("DELETE FROM eval_runs WHERE id=?", (run_id,))
