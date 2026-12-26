"""召回质量分析（近 N 天，按知识库 + 重排/未重排双轨）。"""
from __future__ import annotations

from ...config import settings
from .common import AUDIT_JOIN, DashCtx


def build_recall(ctx: DashCtx) -> tuple[list[dict], dict, list[dict]]:
    """返回 (recall_quality, recall_summary, recall_trend)。

    只取带召回指标的 retrieve 记录（hit_count>0 表示确实执行过检索）。
    双轨：rerank=0 未重排轨（融合分，参考线 recall_low_score）；
          rerank=1 已重排轨（归一化精排分，参考线 rerank_low_score）。
    """
    conn = ctx.conn
    recall_low_line = float(getattr(settings, "recall_low_score", 0.45))
    rerank_low_line = float(getattr(settings, "rerank_low_score", 0.45))
    low_line_of = {0: recall_low_line, 1: rerank_low_line}

    aw, aa = ctx.audit_where("a.created_at>=?", [ctx.since])
    recall_rows = conn.execute(
        f"""SELECT a.kb_id,
                  COALESCE(a.rerank, 0) AS rerank,
                  COUNT(*) calls,
                  SUM(a.hit_count) hits,
                  AVG(a.top_score) avg_top,
                  AVG(a.avg_score) avg_score,
                  SUM(a.low_count) low_hits
           {AUDIT_JOIN}{aw}
             AND a.action='retrieve' AND a.hit_count>0
           GROUP BY a.kb_id, COALESCE(a.rerank, 0)""",
        aa,
    ).fetchall()
    # kb 名称/归属映射：召回审计可能包含其他用户的知识库（管理员可见），
    # 这里不按 user_id 过滤，才能把 "知识库#74" 还原成真实名字。
    kb_info = {
        int(r["id"]): {"name": r["name"], "owner": int(r["user_id"])}
        for r in conn.execute("SELECT id, name, user_id FROM knowledge_bases").fetchall()
    }
    recall_quality = []
    for r in recall_rows:
        kb = int(r["kb_id"])
        track = 1 if int(r["rerank"] or 0) else 0
        line = low_line_of[track]
        calls = int(r["calls"])
        hits = int(r["hits"] or 0)
        low_hits = int(r["low_hits"] or 0)
        avg_top = float(r["avg_top"] or 0)
        low_ratio = (low_hits / hits) if hits else 0.0
        # 需要优化的判断：按本轨参考线——平均 top1 分偏低，或低分召回占比过高（至少 3 次检索才有意义）
        suggest = calls >= 3 and (avg_top < line or low_ratio >= 0.5)

        info_kb = kb_info.get(kb)
        if info_kb:
            kb_name = info_kb["name"]
            can_open = kb in ctx.kb_ids
            hint = "" if can_open else "该知识库不在当前空间或无访问权限"
        elif kb == 0:
            kb_name, can_open, hint = "全部/跨库", False, "跨库检索，无对应单个知识库"
        else:
            kb_name, can_open, hint = f"知识库#{kb}", False, "知识库已删除或不存在"

        recall_quality.append({
            "kb_id": kb,
            "kb_name": kb_name,
            "can_open": can_open,
            "hint": hint,
            "reranked": track == 1,
            "low_line": line,
            "calls": calls,
            "hits": hits,
            "avg_top": round(avg_top, 3),
            "low_ratio": round(low_ratio, 3),
            "suggest": bool(suggest),
        })
    recall_quality.sort(key=lambda x: (not x["suggest"], x["kb_id"], x["reranked"], x["avg_top"]))

    # 汇总：按重排/未重排两轨分别聚合 + top1 分按天双序列趋势
    aw, aa = ctx.audit_where("a.created_at>=?", [ctx.since])
    track_rows = conn.execute(
        f"""SELECT COALESCE(a.rerank, 0) AS rerank,
                  AVG(a.top_score) avg_top, AVG(a.avg_score) avg_score,
                  SUM(a.low_count) low_hits, SUM(a.hit_count) hits, COUNT(*) calls
           {AUDIT_JOIN}{aw} AND a.action='retrieve' AND a.hit_count>0
           GROUP BY COALESCE(a.rerank, 0)""",
        aa,
    ).fetchall()
    track_map = {int(r["rerank"] or 0): r for r in track_rows}

    def _track_summary(track: int) -> dict:
        row = track_map.get(track)
        hits = int(row["hits"] or 0) if row else 0
        low_hits = int(row["low_hits"] or 0) if row else 0
        return {
            "calls": int(row["calls"] or 0) if row else 0,
            "hits": hits,
            "avg_top": round(float(row["avg_top"] or 0), 3) if row and row["avg_top"] is not None else 0.0,
            "low_ratio": round(low_hits / hits, 3) if hits else 0.0,
            "low_line": low_line_of[track],
            "suggest_count": sum(
                1 for x in recall_quality if x["suggest"] and x["reranked"] == (track == 1)
            ),
        }

    plain_summary = _track_summary(0)
    rerank_summary = _track_summary(1)
    recall_summary = {
        # 兼容旧前端：顶层字段 = 未重排轨口径
        "low_line": recall_low_line,
        "calls": plain_summary["calls"],
        "hits": plain_summary["hits"],
        "avg_top": plain_summary["avg_top"],
        "low_ratio": plain_summary["low_ratio"],
        "suggest_count": plain_summary["suggest_count"],
        "rerank_low_line": rerank_low_line,
        "plain": plain_summary,
        "rerank": rerank_summary,
    }

    aw, aa = ctx.audit_where("a.created_at>=?", [ctx.since])
    top_trend_rows = conn.execute(
        f"""SELECT date(a.created_at) d, COALESCE(a.rerank, 0) AS rerank, AVG(a.top_score) v
           {AUDIT_JOIN}{aw} AND a.action='retrieve' AND a.hit_count>0
           GROUP BY d, COALESCE(a.rerank, 0)""",
        aa,
    ).fetchall()
    top_map: dict[str, float] = {}
    rerank_top_map: dict[str, float] = {}
    for r in top_trend_rows:
        target = rerank_top_map if int(r["rerank"] or 0) else top_map
        target[r["d"]] = round(float(r["v"] or 0), 3)
    recall_trend = [
        {"date": d, "top_score": top_map.get(d), "rerank_top_score": rerank_top_map.get(d)}
        for d in ctx.labels
    ]
    return recall_quality, recall_summary, recall_trend
