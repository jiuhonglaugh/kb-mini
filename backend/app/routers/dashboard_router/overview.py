"""首页概览类数据块：概览卡片、趋势、知识库分布、需重建索引、最近问答/审计与渠道分布。"""
from __future__ import annotations

from .common import AUDIT_JOIN, CALL_ACTIONS, DashCtx, _clip, _in_clause


def _one(conn, sql: str, args=()) -> int:
    row = conn.execute(sql, args).fetchone()
    return int(row[0]) if row and row[0] is not None else 0


def build_overview(ctx: DashCtx) -> dict:
    """概览卡片：知识库 / 文档 / 切块 / 问答 / 检索 / Token / 今日数 / 接口数。"""
    conn = ctx.conn
    uid = ctx.uid
    if ctx.mode == "personal":
        token_cond, token_args = "user_id=? AND revoked=0", [uid]
    elif ctx.mode == "team":
        tc, ta = _in_clause("scope_kb_id", ctx.kb_ids)
        token_cond = f"revoked=0 AND (team_id=? OR {tc})"
        token_args = [int(ctx.info["team_id"]), *ta]
    else:
        token_cond, token_args = "revoked=0", []

    if ctx.activity_user_ids is None:
        prof_cond, prof_args = "scope='user'", []
    elif ctx.activity_user_ids:
        pm = ",".join("?" for _ in ctx.activity_user_ids)
        prof_cond, prof_args = f"scope='user' AND user_id IN ({pm})", list(ctx.activity_user_ids)
    else:
        prof_cond, prof_args = "0", []

    doc_cond, doc_args = _in_clause("kb_id", ctx.kb_ids)
    overview = {
        "kb_count": len(ctx.kb_ids),
        "doc_count": _one(conn, f"SELECT COUNT(*) FROM documents WHERE {doc_cond}", doc_args),
        "chunk_count": _one(conn, f"SELECT COUNT(*) FROM chunks WHERE {doc_cond}", doc_args),
        "qa_count": _one(conn, f"SELECT COUNT(*) FROM qa_history qa WHERE {ctx.qa_cond}", ctx.qa_args),
        "test_count": _one(conn, f"SELECT COUNT(*) FROM retrieval_tests rt WHERE {ctx.rt_cond}", ctx.rt_args),
        "token_count": _one(conn, f"SELECT COUNT(*) FROM api_tokens WHERE {token_cond}", token_args),
        "qa_today": _one(
            conn,
            f"SELECT COUNT(*) FROM qa_history qa WHERE {ctx.qa_cond} AND qa.created_at>=?",
            [*ctx.qa_args, ctx.today_start],
        ),
        "retrieve_today": _one(
            conn,
            f"SELECT COUNT(*) FROM retrieval_tests rt WHERE {ctx.rt_cond} AND rt.created_at>=?",
            [*ctx.rt_args, ctx.today_start],
        ),
        "embed_profile_count": _one(
            conn, f"SELECT COUNT(*) FROM embedding_profiles WHERE {prof_cond}", prof_args
        ),
        "qa_profile_count": _one(
            conn, f"SELECT COUNT(*) FROM qa_profiles WHERE {prof_cond}", prof_args
        ),
    }
    overview["profile_count"] = overview["embed_profile_count"] + overview["qa_profile_count"]
    return overview


def build_trend(ctx: DashCtx) -> list[dict]:
    """趋势：近 N 天问答 / 检索。"""
    conn = ctx.conn
    qa_rows = conn.execute(
        f"SELECT date(qa.created_at) d, COUNT(*) c FROM qa_history qa "
        f"WHERE {ctx.qa_cond} AND qa.created_at>=? GROUP BY d",
        [*ctx.qa_args, ctx.since],
    ).fetchall()
    rt_rows = conn.execute(
        f"SELECT date(rt.created_at) d, COUNT(*) c FROM retrieval_tests rt "
        f"WHERE {ctx.rt_cond} AND rt.created_at>=? GROUP BY d",
        [*ctx.rt_args, ctx.since],
    ).fetchall()
    qa_map = {r["d"]: int(r["c"]) for r in qa_rows}
    rt_map = {r["d"]: int(r["c"]) for r in rt_rows}
    return [
        {"date": d, "qa": qa_map.get(d, 0), "retrieve": rt_map.get(d, 0)}
        for d in ctx.labels
    ]


def build_kb_distribution(ctx: DashCtx) -> list[dict]:
    """各知识库切块分布。用相关子查询分别统计 chunks / docs，避免两表 JOIN 产生多对多笛卡尔积放大计数。"""
    dist_rows = ctx.conn.execute(
        f"""SELECT kb.name AS name,
                  (SELECT COUNT(*) FROM chunks c WHERE c.kb_id=kb.id) AS chunks,
                  (SELECT COUNT(*) FROM documents d WHERE d.kb_id=kb.id) AS docs
           FROM knowledge_bases kb
           WHERE {ctx.kb_cond}
           ORDER BY chunks DESC, kb.id ASC""",
        ctx.kb_args,
    ).fetchall()
    return [
        {"name": r["name"], "chunks": int(r["chunks"]), "docs": int(r["docs"])}
        for r in dist_rows
    ]


def build_needs_reindex(ctx: DashCtx) -> list[str]:
    """需重建索引的知识库名称列表。"""
    rows = ctx.conn.execute(
        f"SELECT name FROM knowledge_bases WHERE {ctx.kb_plain_cond} AND index_status='reindex_required'",
        ctx.kb_plain_args,
    ).fetchall()
    return [r["name"] for r in rows]


def build_recent_qa(ctx: DashCtx) -> list[dict]:
    """最近 6 条问答（问题/回答截断预览）。"""
    qa_recent = ctx.conn.execute(
        f"""SELECT qa.id, qa.query, qa.answer, qa.created_at,
                  COALESCE(kb.name, '全部知识库') AS kb_name
           FROM qa_history qa
           LEFT JOIN knowledge_bases kb ON kb.id=qa.kb_id
           WHERE {ctx.qa_cond} ORDER BY qa.id DESC LIMIT 6""",
        ctx.qa_args,
    ).fetchall()
    return [
        {
            "id": r["id"],
            "query": _clip(r["query"], 50),
            "answer": _clip(r["answer"], 80),
            "kb_name": r["kb_name"],
            "created_at": r["created_at"],
        }
        for r in qa_recent
    ]


def build_recent_audit(ctx: DashCtx) -> list[dict]:
    """最近 8 条审计动态。"""
    aw, aa = ctx.audit_where("", [])
    audit_rows = ctx.conn.execute(
        f"""SELECT a.id, a.action, a.channel, a.status, a.detail, a.created_at,
                  u.username, t.name AS team_name
            FROM audit_logs a
            LEFT JOIN users u ON u.id=a.user_id
            LEFT JOIN knowledge_bases k ON k.id=a.kb_id
            LEFT JOIN teams t ON t.id=COALESCE(NULLIF(a.team_id,0), k.team_id, 0)
            {aw}
            ORDER BY a.id DESC LIMIT 8""",
        aa,
    ).fetchall()
    return [
        {
            "id": r["id"],
            "action": r["action"],
            "channel": r["channel"],
            "status": r["status"],
            "detail": _clip(r["detail"], 60),
            "username": r["username"],
            "team_name": r["team_name"] or "",
            "created_at": r["created_at"],
        }
        for r in audit_rows
    ]


def build_channel_stats(ctx: DashCtx) -> tuple[dict, list[dict]]:
    """渠道分布（web / mcp / rest，external = mcp + rest）与近 N 天外部调用趋势。"""
    conn = ctx.conn
    marks = ",".join("?" for _ in CALL_ACTIONS)

    aw, aa = ctx.audit_where("a.created_at>=?", [ctx.since])
    channel_rows = conn.execute(
        f"SELECT a.channel, COUNT(*) c{AUDIT_JOIN}{aw} AND a.action IN ({marks}) GROUP BY a.channel",
        [*aa, *CALL_ACTIONS],
    ).fetchall()
    channel_dist = {r["channel"]: int(r["c"]) for r in channel_rows}
    # 补齐三个渠道，前端展示稳定；external = mcp + rest
    for ch in ("web", "mcp", "rest"):
        channel_dist.setdefault(ch, 0)
    channel_dist["external"] = channel_dist["mcp"] + channel_dist["rest"]

    aw, aa = ctx.audit_where("a.created_at>=?", [ctx.since])
    ext_rows = conn.execute(
        f"""SELECT date(a.created_at) d, a.channel, COUNT(*) c{AUDIT_JOIN}{aw}
              AND a.action IN ({marks}) AND a.channel IN ('mcp','rest')
            GROUP BY d, a.channel""",
        [*aa, *CALL_ACTIONS],
    ).fetchall()
    ext_map: dict[str, dict[str, int]] = {}
    for r in ext_rows:
        ext_map.setdefault(r["d"], {})[r["channel"]] = int(r["c"])
    external_trend = [
        {"date": d, "mcp": ext_map.get(d, {}).get("mcp", 0), "rest": ext_map.get(d, {}).get("rest", 0)}
        for d in ctx.labels
    ]
    return channel_dist, external_trend
