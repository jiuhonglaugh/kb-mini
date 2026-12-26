"""评测指标：单题单轨打分（Recall@K / MRR / nDCG@K / 命中率 / 低分条数）与整轨汇总。"""
from __future__ import annotations

import math
import time

from .. import services
from ..config import settings
from .common import _split_keywords


def _dcg(scores: list[float]) -> float:
    return sum(s / math.log2(i + 2) for i, s in enumerate(scores))


def _case_metrics(items: list[dict], expected_docs: list[dict], keywords: list[str], top_k: int,
                  low_line: float) -> dict:
    """计算单条用例在某条轨道上的指标。

    文档判据：期望文档集合为相关集，Recall@K = 命中期望文档数 / 期望文档数；
    关键词判据：期望关键词集合为相关集，Recall@K = top_k 覆盖关键词数 / 关键词总数。
    MRR 与 nDCG@K 统一按「片段是否相关」二元判定。
    """
    doc_map = {d["doc_id"]: d for d in expected_docs}
    kw_lower = [k.lower() for k in keywords]
    rel_flags: list[int] = []
    hits: list[dict] = []
    for it in items:
        text = " ".join(str(it.get(k) or "") for k in ("content", "filename", "doc_name", "kb_name")).lower()
        if doc_map:
            relevant = 1 if int(it.get("doc_id") or 0) in doc_map else 0
        else:
            relevant = 1 if any(k in text for k in kw_lower) else 0
        score = float(it.get("score") or 0)
        hits.append({
            "chunk_id": it.get("chunk_id"),
            "doc_id": it.get("doc_id"),
            "filename": it.get("filename") or "",
            "kb_name": it.get("kb_name") or "",
            "chunk_index": it.get("chunk_index"),
            "page": it.get("page") or 0,
            "heading_path": it.get("heading_path") or "",
            "score": it.get("score"),
            "recall_score": it.get("recall_score"),
            "rerank_score": it.get("rerank_score"),
            "recall_rank": it.get("recall_rank"),
            "rerank_rank": it.get("rerank_rank"),
            "relevant": relevant,
            "low": 1 if score < low_line else 0,
            "content": str(it.get("content") or "")[:400],
        })
        rel_flags.append(relevant)

    relevant_total = len(doc_map) if doc_map else len(kw_lower)
    if doc_map:
        covered = {int(it.get("doc_id") or 0) for it, r in zip(items, rel_flags) if r}
        covered_count = len(covered & set(doc_map))
    else:
        covered = set()
        for it in items:
            text = " ".join(str(it.get(k) or "") for k in ("content", "filename", "doc_name", "kb_name")).lower()
            for k in kw_lower:
                if k in text:
                    covered.add(k)
        covered_count = len(covered)

    recall_at_k = round(covered_count / relevant_total, 4) if relevant_total else 0.0
    first_rank = next((i + 1 for i, r in enumerate(rel_flags) if r), 0)
    mrr = round(1.0 / first_rank, 4) if first_rank else 0.0
    # 理想折损：标准情况取 min(相关总数, top_k)；关键词/多 chunk 命中可能让实际相关条目
    # 多于期望数量，此时按实际相关条目数作理想上界，保证 nDCG 始终 <= 1。
    ideal_count = min(max(relevant_total, sum(rel_flags)), top_k)
    ideal = _dcg([1.0] * ideal_count)
    ndcg = round(_dcg([float(r) for r in rel_flags]) / ideal, 4) if ideal > 0 else 0.0
    return {
        "hits": hits,
        "recall_at_k": recall_at_k,
        "mrr": mrr,
        "ndcg": ndcg,
        "hit_rate": 1 if any(rel_flags) else 0,
        "hit_count": sum(rel_flags),
        "relevant_total": relevant_total,
        "low_count": sum(1 for h in hits if h["low"]),
    }


def _run_track(user: dict, case: dict, track: str, opts: dict) -> dict:
    t0 = time.perf_counter()
    # 必须显式 False/True：None 表示「按用户设置自动」，会在已配置重排接口时偷偷重排
    rr = False if track == "recall" else True
    resp = services.retrieve(
        user["id"], opts["kb_id"], case["query"],
        top_k=opts["top_k"], threshold=opts["threshold"], hybrid=opts["hybrid"],
        save=False, channel="eval", doc_query="", kb_ids=opts["kb_ids"],
        embed_profile_id=opts["embed_profile_id"], rerank=rr,
        rerank_profile_id=opts["rerank_profile_id"], record=False,
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    rr_meta = resp.get("rerank") or {}
    applied = bool(rr_meta.get("applied")) if track == "rerank" else False
    low_line = float(getattr(settings, "rerank_low_score", 0.45) if applied
                     else getattr(settings, "recall_low_score", 0.45))
    m = _case_metrics(resp.get("items") or [], case["expected_docs"],
                      _split_keywords(case["expected_kw"]), opts["top_k"], low_line)
    m.update({
        "applied": 1 if applied else 0,
        "fallback_reason": str(rr_meta.get("fallback_reason") or ""),
        "elapsed_ms": elapsed_ms,
        "profile_id": int(rr_meta.get("profile_id") or 0),
        "profile_name": str(rr_meta.get("profile_name") or ""),
        "model": str(rr_meta.get("model") or ""),
    })
    return m


def _track_summary(rows: list[dict]) -> dict:
    n = len(rows) or 1
    avg = lambda key: round(sum(float(r[key]) for r in rows) / n, 4)
    return {
        "cases": len(rows),
        "recall_at_k": avg("recall_at_k"),
        "mrr": avg("mrr"),
        "ndcg": avg("ndcg"),
        "hit_rate": avg("hit_rate"),
        "avg_hits": round(sum(int(r["hit_count"]) for r in rows) / n, 2),
        "avg_low_count": round(sum(int(r["low_count"]) for r in rows) / n, 2),
        "avg_elapsed_ms": avg("elapsed_ms"),
        "applied_cases": sum(int(r["applied"]) for r in rows),
    }
