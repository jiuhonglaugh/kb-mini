"""运维监控 / 延迟：检索与问答耗时分布、慢请求与每日趋势。"""
from __future__ import annotations

from ..database import get_db
from .common import _cond_sql, _day_keys, _iso_utc, _stat


def latency_stats(days: int = 7, activity: tuple[str, list] | None = None) -> dict:
    """近 N 天检索与问答耗时分布（只统计有耗时数据的 retrieve / ask 记录）。

    activity：可选范围条件 (条件 SQL, 参数)，由调用方按当前空间 / 知识库权限生成，
    作用于 audit_logs 的 ask / retrieve 记录；None 表示不限范围。
    """
    cond_sql, cond_args = _cond_sql(activity)
    with get_db() as conn:
        rows = conn.execute(
            f"""SELECT created_at, action, channel, detail, kb_name, rerank,
                      elapsed_ms, retrieval_ms, embed_ms, rerank_ms, llm_ms
               FROM audit_logs
               WHERE created_at >= datetime('now', ?) AND action IN ('retrieve', 'ask')
                 AND status != 'denied'{cond_sql}
               ORDER BY id DESC LIMIT 20000""",
            [f"-{int(days)} days", *cond_args],
        ).fetchall()

    def vals(rs, col):
        return [int(r[col]) for r in rs if int(r[col] or 0) > 0]

    ret = [r for r in rows if r["action"] == "retrieve"]
    ret_plain = [r for r in ret if not int(r["rerank"] or 0)]
    ret_rerank = [r for r in ret if int(r["rerank"] or 0)]
    asks = [r for r in rows if r["action"] == "ask"]

    slow = sorted(rows, key=lambda r: -int(r["elapsed_ms"] or 0))[:8]
    slow_out = [{
        "created_at": _iso_utc(r["created_at"]),
        "action": r["action"],
        "channel": r["channel"],
        "elapsed_ms": int(r["elapsed_ms"] or 0),
        "rerank": bool(int(r["rerank"] or 0)),
        "kb_name": r["kb_name"] or "",
        "detail": (r["detail"] or "")[:90],
    } for r in slow if int(r["elapsed_ms"] or 0) > 0]

    # 每日耗时趋势（供折线图：检索 / 问答的平均与 P95）
    day_map: dict[str, dict] = {
        d: {"day": d, "retrieve_avg": 0, "retrieve_p95": 0, "ask_avg": 0, "ask_p95": 0, "count": 0}
        for d in _day_keys(days)
    }
    buckets: dict[str, dict[str, list[int]]] = {}
    for r in rows:
        d = str(r["created_at"] or "")[:10]
        if d not in day_map:
            continue
        e = int(r["elapsed_ms"] or 0)
        if e <= 0:
            continue
        slot = buckets.setdefault(d, {"retrieve": [], "ask": []})
        slot["retrieve" if r["action"] == "retrieve" else "ask"].append(e)
    for d, b in buckets.items():
        slot = day_map[d]
        slot["count"] = len(b["retrieve"]) + len(b["ask"])
        if b["retrieve"]:
            slot["retrieve_avg"] = int(round(sum(b["retrieve"]) / len(b["retrieve"])))
            slot["retrieve_p95"] = _stat(b["retrieve"])["p95_ms"]
        if b["ask"]:
            slot["ask_avg"] = int(round(sum(b["ask"]) / len(b["ask"])))
            slot["ask_p95"] = _stat(b["ask"])["p95_ms"]

    return {
        "days": int(days),
        "sample": len(rows),
        "retrieve": _stat(vals(ret, "elapsed_ms")),
        "retrieve_plain": _stat(vals(ret_plain, "elapsed_ms")),
        "retrieve_rerank": _stat(vals(ret_rerank, "elapsed_ms")),
        "embed": _stat(vals(ret, "embed_ms")),
        "rerank": _stat(vals(ret, "rerank_ms")),
        "ask": _stat(vals(asks, "elapsed_ms")),
        "ask_retrieval": _stat(vals(asks, "retrieval_ms")),
        "ask_llm": _stat(vals(asks, "llm_ms")),
        "slow": slow_out,
        "by_day": [day_map[d] for d in sorted(day_map)],
    }
