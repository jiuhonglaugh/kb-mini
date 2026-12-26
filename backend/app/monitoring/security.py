"""运维监控 / 安全与访问：被拒绝访问统计、按动作/用户/IP、最近事件与每日趋势。"""
from __future__ import annotations

from .. import audit_actions
from ..database import get_db
from .common import _day_keys, _iso_utc


def security_stats(days: int = 7, audit_scope: tuple[str, list] | None = None) -> dict:
    """近 N 天被拒绝的访问：总量、按动作、按用户、按来源 IP、最近事件、每日趋势。

    audit_scope：可选范围条件 (条件 SQL, 参数)，由 permissions.audit_scope_clause 生成，
    作用于 audit_logs 别名 a（查询已 LEFT JOIN knowledge_bases k）；None 表示不限范围。
    """
    span = f"-{int(days)} days"
    scope_sql, scope_args = "", []
    if audit_scope and audit_scope[0]:
        scope_sql, scope_args = f" AND ({audit_scope[0]})", list(audit_scope[1] or [])
    base_from = "FROM audit_logs a LEFT JOIN knowledge_bases k ON k.id = a.kb_id"
    with get_db() as conn:
        def cnt(extra: str, args: tuple = ()) -> int:
            sql = f"SELECT COUNT(*) {base_from} WHERE a.status='denied' AND {extra}{scope_sql}"
            return int(conn.execute(sql, (*args, *scope_args)).fetchone()[0] or 0)

        denied_24h = cnt("a.created_at >= datetime('now','-1 day')")
        denied_7d = cnt("a.created_at >= datetime('now','-7 days')")
        denied_span = cnt("a.created_at >= datetime('now', ?)", (span,))
        login_failed_24h = cnt("a.action='login' AND a.created_at >= datetime('now','-1 day')")
        login_failed_span = cnt("a.action='login' AND a.created_at >= datetime('now', ?)", (span,))
        by_action = conn.execute(
            f"""SELECT a.action AS action, COUNT(*) AS n {base_from}
               WHERE a.status='denied' AND a.created_at >= datetime('now', ?){scope_sql}
               GROUP BY a.action ORDER BY n DESC LIMIT 8""",
            (span, *scope_args),
        ).fetchall()
        by_user = conn.execute(
            f"""SELECT a.user_id AS user_id, COALESCE(u.username, '') AS username, COUNT(*) AS n
               {base_from} LEFT JOIN users u ON u.id = a.user_id
               WHERE a.status='denied' AND a.created_at >= datetime('now', ?){scope_sql}
               GROUP BY a.user_id ORDER BY n DESC LIMIT 6""",
            (span, *scope_args),
        ).fetchall()
        top_ips = conn.execute(
            f"""SELECT a.ip AS ip, COUNT(*) AS n, MAX(a.created_at) AS last_at {base_from}
               WHERE a.status='denied' AND a.created_at >= datetime('now', ?) AND a.ip != ''{scope_sql}
               GROUP BY a.ip ORDER BY n DESC LIMIT 6""",
            (span, *scope_args),
        ).fetchall()
        recent = conn.execute(
            f"""SELECT a.created_at, a.user_id, COALESCE(u.username, '') AS username, a.channel,
                      a.action, a.ip, a.detail
               {base_from} LEFT JOIN users u ON u.id = a.user_id
               WHERE a.status='denied'{scope_sql} ORDER BY a.id DESC LIMIT 12""",
            tuple(scope_args),
        ).fetchall()
        day_rows = conn.execute(
            f"""SELECT substr(a.created_at, 1, 10) AS d, COUNT(*) AS n,
                      SUM(CASE WHEN a.action='login' THEN 1 ELSE 0 END) AS lf
               {base_from}
               WHERE a.status='denied' AND a.created_at >= datetime('now', ?){scope_sql}
               GROUP BY d""",
            (span, *scope_args),
        ).fetchall()

    day_map = {d: {"day": d, "denied": 0, "login_failed": 0} for d in _day_keys(days)}
    for r in day_rows:
        slot = day_map.get(str(r["d"] or ""))
        if slot:
            slot["denied"] = int(r["n"] or 0)
            slot["login_failed"] = int(r["lf"] or 0)

    return {
        "days": int(days),
        "denied_24h": denied_24h,
        "denied_7d": denied_7d,
        "denied_span": denied_span,
        "login_failed_24h": login_failed_24h,
        "login_failed_span": login_failed_span,
        "by_action": [{
            "action": r["action"],
            "label": audit_actions.label(r["action"]) or r["action"],
            "count": int(r["n"] or 0),
        } for r in by_action],
        "by_user": [{
            "user_id": int(r["user_id"] or 0),
            "username": r["username"] or ("（未登录/未知）" if not r["user_id"] else f"用户#{r['user_id']}"),
            "count": int(r["n"] or 0),
        } for r in by_user],
        "top_ips": [{
            "ip": r["ip"] or "",
            "count": int(r["n"] or 0),
            "last_at": _iso_utc(r["last_at"]),
        } for r in top_ips],
        "recent": [{
            "created_at": _iso_utc(r["created_at"]),
            "user_id": int(r["user_id"] or 0),
            "username": r["username"] or ("（未登录/未知）" if not r["user_id"] else f"用户#{r['user_id']}"),
            "channel": r["channel"] or "",
            "action": r["action"],
            "action_label": audit_actions.label(r["action"]) or r["action"],
            "ip": r["ip"] or "",
            "detail": (r["detail"] or "")[:120],
        } for r in recent],
        "by_day": [day_map[d] for d in sorted(day_map)],
    }
