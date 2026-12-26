"""运维监控 / 成本与用量：调用量、模型 token 与知识库/渠道维度聚合。"""
from __future__ import annotations

from ..database import get_db
from .common import _cond_sql, _day_keys


def cost_stats(days: int = 7, activity: tuple[str, list] | None = None, kb_ids: list[int] | None = None) -> dict:
    """近 N 天检索 / 问答 / 重排调用量、模型 token 用量与知识库维度占用。

    - activity：ask / retrieve 记录的可见范围条件（按当前空间与知识库权限生成）；None 表示不限；
    - kb_ids：参与统计的知识库（用于把结果收敛到权限内）；None 表示不限。
    说明：token 取自模型接口返回的 usage（提问侧 tokens_in、回复侧 tokens_out），
    接口未返回 usage 时计 0，只统计到「已上报 usage」的问答次数；金额需按模型单价自行换算。
    """
    days = max(1, int(days))
    cond_sql, cond_args = _cond_sql(activity)
    kb_allowed = None if kb_ids is None else {int(x) for x in kb_ids}
    with get_db() as conn:
        rows = conn.execute(
            f"""SELECT action, channel, rerank, rerank_ms, tokens_in, tokens_out, kb_id, kb_name, created_at
               FROM audit_logs
               WHERE created_at >= datetime('now', ?) AND status != 'denied'
                 AND action IN ('retrieve', 'ask'){cond_sql}""",
            [f"-{days} days", *cond_args],
        ).fetchall()

    day_keys = _day_keys(days)
    by_day: dict[str, dict] = {
        d: {"day": d, "retrieve": 0, "ask": 0, "rerank": 0, "tokens_in": 0, "tokens_out": 0}
        for d in day_keys
    }
    by_channel: dict[str, dict] = {}
    kb_acc: dict[int, dict] = {}
    totals = {"retrieve": 0, "ask": 0, "rerank": 0, "tokens_in": 0, "tokens_out": 0, "asks_with_usage": 0}
    for r in rows:
        kid = int(r["kb_id"] or 0)
        # 防御性收敛：非跨库记录必须在允许的知识库范围内（kb_id=0 表示跨库 / 全部知识库）
        if kb_allowed is not None and kid != 0 and kid not in kb_allowed:
            continue
        act = r["action"]
        ch = r["channel"] or "web"
        ti, to = int(r["tokens_in"] or 0), int(r["tokens_out"] or 0)
        is_rerank = act == "retrieve" and int(r["rerank"] or 0) and int(r["rerank_ms"] or 0) > 0
        dkey = str(r["created_at"] or "")[:10]
        slot = by_day.get(dkey)
        chs = by_channel.setdefault(ch, {"channel": ch, "retrieve": 0, "ask": 0, "rerank": 0, "tokens_in": 0, "tokens_out": 0})
        kbs = kb_acc.setdefault(kid, {
            "kb_id": kid, "kb_name": r["kb_name"] or "",
            "retrieve": 0, "ask": 0, "rerank": 0, "tokens_in": 0, "tokens_out": 0,
        })
        if act == "ask":
            totals["ask"] += 1
            chs["ask"] += 1
            kbs["ask"] += 1
            totals["tokens_in"] += ti
            totals["tokens_out"] += to
            chs["tokens_in"] += ti
            chs["tokens_out"] += to
            kbs["tokens_in"] += ti
            kbs["tokens_out"] += to
            if ti + to > 0:
                totals["asks_with_usage"] += 1
            if slot:
                slot["ask"] += 1
                slot["tokens_in"] += ti
                slot["tokens_out"] += to
        elif act == "retrieve":
            totals["retrieve"] += 1
            chs["retrieve"] += 1
            kbs["retrieve"] += 1
            if slot:
                slot["retrieve"] += 1
        if is_rerank:
            totals["rerank"] += 1
            chs["rerank"] += 1
            kbs["rerank"] += 1
            if slot:
                slot["rerank"] += 1

    # 知识库维度：补齐实时库名、团队归属（个人库 / 团队知识库），用于饼图与明细
    kb_meta: dict[int, dict] = {}
    team_names: dict[int, str] = {}
    kids = [k for k in kb_acc if k > 0]
    if kids:
        with get_db() as conn:
            marks = ",".join("?" for _ in kids)
            for r in conn.execute(
                f"SELECT id, name, team_id FROM knowledge_bases WHERE id IN ({marks})", kids
            ).fetchall():
                kb_meta[int(r["id"])] = {"name": r["name"], "team_id": int(r["team_id"] or 0)}
            for r in conn.execute("SELECT id, name FROM teams").fetchall():
                team_names[int(r["id"])] = r["name"]
    by_kb: list[dict] = []
    for kid, d in kb_acc.items():
        meta = kb_meta.get(kid)
        if kid == 0:
            d["kb_name"] = "跨库 / 全部知识库"
            d["kb_type"] = "cross"
            d["team_id"], d["team_name"] = 0, ""
        else:
            tid = int((meta or {}).get("team_id") or 0)
            d["kb_name"] = (meta or {}).get("name") or d["kb_name"] or f"知识库#{kid}"
            d["kb_type"] = "team" if tid else "personal"
            d["team_id"] = tid
            d["team_name"] = team_names.get(tid, "") if tid else ""
        d["calls"] = int(d["retrieve"]) + int(d["ask"])
        by_kb.append(d)
    by_kb.sort(key=lambda x: (-x["calls"], -(x["tokens_in"] + x["tokens_out"]), x["kb_id"]))

    asks_usage = totals["asks_with_usage"]
    token_total = totals["tokens_in"] + totals["tokens_out"]
    return {
        "days": days,
        "retrieve_calls": totals["retrieve"],
        "ask_calls": totals["ask"],
        "rerank_calls": totals["rerank"],
        "tokens_in": totals["tokens_in"],
        "tokens_out": totals["tokens_out"],
        "asks_with_usage": asks_usage,
        "avg_tokens": int(round(token_total / asks_usage)) if asks_usage else 0,
        "calls_total": totals["retrieve"] + totals["ask"],
        "by_day": [by_day[d] for d in day_keys],
        "by_channel": sorted(by_channel.values(), key=lambda x: -(x["ask"] + x["retrieve"])),
        "by_kb": by_kb,
    }
