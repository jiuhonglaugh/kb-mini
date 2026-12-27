"""反馈统计与工作台：空间口径过滤、概览汇总、工作台列表与最近差评。"""
from __future__ import annotations

from typing import Any

from .. import permissions
from ..database import get_db
from .common import (
    REASONS,
    _clamp_days,
    _feedback_out,
    _in_clause,
    _last_days,
    _low_line,
    is_out_of_scope,
    is_suspected_misjudge,
    reason_codes,
    reason_labels,
)


# ---------------------------------------------------------------- 读路径：统计与工作台
def _scope_cond(alias: str, kb_ids: list[int], user_ids: list[int] | None) -> tuple[str, list]:
    """与 Dashboard `_activity_where` 同口径（personal=本人；team=范围内库或范围内用户跨库；all=不限用户）。"""
    if user_ids is None:
        return "", []
    kb_cond, kb_args = _in_clause(f"{alias}.kb_id", kb_ids)
    if not user_ids:
        return kb_cond, kb_args
    marks = ",".join("?" for _ in user_ids)
    return (
        f"({kb_cond} OR ({alias}.kb_id=0 AND {alias}.user_id IN ({marks})))",
        [*kb_args, *user_ids],
    )


def _scope_label(user: dict, info: dict) -> str:
    mode = info["mode"]
    label = {"personal": "个人空间", "all": "全部空间"}.get(mode, "团队空间")
    if mode == "team":
        team = permissions.get_team(int(info["team_id"]))
        label = (team or {}).get("name") or label
    return label


def _scoped_rows(user: dict, scope: str | None, days: Any, kb_id: int | None = None,
                 default_days: int = 14) -> tuple[dict, int, list[str], list[dict], list[int]]:
    info = permissions.resolve_scope(user, scope or "personal")
    days = _clamp_days(days, default_days)
    labels = _last_days(days)
    since = labels[0] + " 00:00:00"
    kb_ids = permissions.scope_kb_ids(user, info)
    user_ids = permissions.scope_activity_user_ids(user, info)
    cond, cargs = _scope_cond("f", kb_ids, user_ids)
    conds = ["f.created_at>=?"]
    args: list[Any] = [since]
    if cond == "0":
        conds.append("0")
    elif cond:
        conds.append(f"({cond})")
        args.extend(cargs)
    if kb_id is not None:
        conds.append("f.kb_id=?")
        args.append(int(kb_id))
    where = " AND ".join(conds)
    with get_db() as conn:
        rows = [dict(r) for r in conn.execute(
            f"SELECT f.* FROM feedback f WHERE {where} ORDER BY f.id DESC", args
        ).fetchall()]
    return info, days, labels, rows, kb_ids


def summary(user: dict, scope: str | None = "personal", days: Any = 14, kb_id: int | None = None) -> dict:
    info, days, labels, all_rows, kb_ids = _scoped_rows(user, scope, days, kb_id, default_days=14)
    # 库外问题（out_of_scope）只作为观测记录，不计入差评率 / 待处理 / 调参口径
    rows = [r for r in all_rows if not is_out_of_scope(r)]
    oos_rows = [r for r in all_rows if is_out_of_scope(r)]
    out_of_scope = len(oos_rows)
    # 其中「判为库外但本次检索其实有命中」的，疑似把库内问题误判成库外，需要人工复核
    out_of_scope_suspect = sum(1 for r in oos_rows if is_suspected_misjudge(r))
    with get_db() as conn:
        kb_names = {int(r["id"]): r["name"] for r in conn.execute("SELECT id, name FROM knowledge_bases").fetchall()}
    total = len(rows)
    up = sum(1 for r in rows if int(r["rating"]) == 1)
    down = total - up
    helpful_rate = round(up / total, 3) if total else None
    down_unhandled = sum(1 for r in rows if int(r["rating"]) == -1 and not int(r["handled"] or 0))
    breakdown = {"no_hit": 0, "low_score": 0, "normal": 0}
    reason_counts: dict[str, int] = {}
    by_track = {"plain": {"up": 0, "down": 0}, "rerank": {"up": 0, "down": 0}}
    trend_map: dict[str, dict[str, int]] = {d: {"up": 0, "down": 0} for d in labels}
    kb_map: dict[int, dict] = {}

    for r in rows:
        rating = int(r["rating"])
        key = "up" if rating == 1 else "down"
        track = "rerank" if int(r.get("rerank") or 0) else "plain"
        by_track[track][key] += 1
        d = str(r.get("created_at") or "")[:10]
        if d in trend_map:
            trend_map[d][key] += 1
        if rating == -1:
            for c in reason_codes(r.get("reason")):
                reason_counts[c] = reason_counts.get(c, 0) + 1
            cause = r.get("cause") or "normal"
            if cause not in breakdown:
                cause = "normal"
            breakdown[cause] += 1
        kid = int(r["kb_id"] or 0)
        entry = kb_map.setdefault(kid, {"kb_id": kid, "total": 0, "up": 0, "down": 0, "reasons": {}})
        entry["total"] += 1
        entry[key] += 1
        if rating == -1:
            for c in reason_codes(r.get("reason")):
                entry["reasons"][c] = entry["reasons"].get(c, 0) + 1

    by_reason = [
        {"code": c, "label": REASONS.get(c, c), "count": n,
         "ratio": round(n / down, 3) if down else 0.0}
        for c, n in sorted(reason_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    by_kb = []
    for kid, e in kb_map.items():
        if kid == 0:
            name, can_open, hint = "全部/跨库", False, "跨库提问，无对应单个知识库"
        elif kid in kb_names:
            name = kb_names[kid]
            can_open = kid in kb_ids
            hint = "" if can_open else "该知识库不在当前空间或无访问权限"
        else:
            name, can_open, hint = f"知识库#{kid}", False, "知识库已删除或不存在"
        top_reason = None
        if e["reasons"]:
            tc, tn = sorted(e["reasons"].items(), key=lambda kv: (-kv[1], kv[0]))[0]
            top_reason = {"code": tc, "label": REASONS.get(tc, tc), "count": tn}
        by_kb.append({
            "kb_id": kid, "kb_name": name, "can_open": can_open, "hint": hint,
            "total": e["total"], "up": e["up"], "down": e["down"],
            "helpful_rate": round(e["up"] / e["total"], 3) if e["total"] else None,
            "top_reason": top_reason,
        })
    by_kb.sort(key=lambda x: (-x["total"], x["kb_id"]))

    def _track_out(t: dict) -> dict:
        n = t["up"] + t["down"]
        return {"up": t["up"], "down": t["down"], "helpful_rate": round(t["up"] / n, 3) if n else None}

    return {
        "days": days, "scope": info["scope"], "scope_label": _scope_label(user, info),
        "total": total, "up": up, "down": down, "helpful_rate": helpful_rate,
        "down_unhandled": down_unhandled, "out_of_scope": out_of_scope,
        "out_of_scope_suspect": out_of_scope_suspect,
        "down_breakdown": breakdown,
        "by_reason": by_reason,
        "by_track": {"plain": _track_out(by_track["plain"]), "rerank": _track_out(by_track["rerank"])},
        "by_kb": by_kb,
        "trend": [{"date": d, "up": trend_map[d]["up"], "down": trend_map[d]["down"]} for d in labels],
    }


def _kb_label(kb_id: int, kb_names: dict[int, str], kb_ids: list[int]) -> tuple[str, bool, str]:
    if kb_id == 0:
        return "全部/跨库", False, "跨库提问，无对应单个知识库"
    if kb_id in kb_names:
        return kb_names[kb_id], kb_id in kb_ids, ("" if kb_id in kb_ids else "该知识库不在当前空间或无访问权限")
    return f"知识库#{kb_id}", False, "知识库已删除或不存在"


def _decorate(rows: list[dict], kb_names: dict[int, str], kb_ids: list[int],
              usernames: dict[int, str]) -> list[dict]:
    out = []
    for r in rows:
        item = _feedback_out(r)
        name, can_open, hint = _kb_label(item["kb_id"], kb_names, kb_ids)
        item.update({
            "kb_name": name, "kb_can_open": can_open, "kb_hint": hint,
            "username": usernames.get(item["user_id"], ""),
            "low_line": _low_line(bool(item["rerank"])),
        })
        out.append(item)
    return out


def list_feedback(user: dict, scope: str | None = "personal", rating: Any = "all",
                  handled: Any = "all", cause: Any = "all", kb_id: Any = None,
                  reason: str | None = None, keyword: str | None = None,
                  suspected: Any = None,
                  days: Any = 30, page: int = 1, page_size: int = 20) -> dict:
    _, days, _, rows, kb_ids = _scoped_rows(user, scope, days, None, default_days=30)
    kb_names = {}
    usernames = {}
    with get_db() as conn:
        kb_names = {int(r["id"]): r["name"] for r in conn.execute("SELECT id, name FROM knowledge_bases").fetchall()}
        usernames = {int(r["id"]): r["username"] for r in conn.execute("SELECT id, username FROM users").fetchall()}

    def _opt_int(v: Any) -> int | None:
        if v is None or str(v).strip() in ("", "all", "None"):
            return None
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    r_filter = _opt_int(rating)
    h_filter = _opt_int(handled)
    kid_filter = _opt_int(kb_id)
    cause_f = str(cause or "all").strip()
    reason_f = str(reason or "").strip()
    kw = str(keyword or "").strip().lower()

    only_suspected = str(suspected or "").strip().lower() in ("1", "true", "yes", "on")
    show_out_of_scope = ("out_of_scope" in reason_f) or only_suspected
    picked = []
    for r in rows:
        if is_out_of_scope(r) and not show_out_of_scope:
            continue
        if only_suspected and not is_suspected_misjudge(r):
            continue
        rt = int(r["rating"])
        if r_filter is not None and rt != r_filter:
            continue
        if h_filter is not None and int(r.get("handled") or 0) != h_filter:
            continue
        if kid_filter is not None and int(r["kb_id"] or 0) != kid_filter:
            continue
        if cause_f not in ("", "all") and (r.get("cause") or "normal") != cause_f:
            continue
        if reason_f and reason_f not in reason_codes(r.get("reason")):
            continue
        if kw:
            hay = " ".join(str(r.get(k) or "") for k in ("query", "comment", "answer")).lower()
            if kw not in hay:
                continue
        picked.append(r)

    in_review = only_suspected or "out_of_scope" in reason_f
    if in_review:
        # 库外复核视图：疑似误判（有命中却判库外）排最前，同组内待处理优先
        picked.sort(key=lambda r: (
            0 if is_suspected_misjudge(r) else 1, int(r.get("handled") or 0), -int(r["id"]),
        ))
    else:
        picked.sort(key=lambda r: (int(r.get("handled") or 0), -int(r["id"])))
    total = len(picked)
    try:
        page = max(1, int(page or 1))
        page_size = max(1, min(int(page_size or 20), 100))
    except (TypeError, ValueError):
        page, page_size = 1, 20
    start = (page - 1) * page_size
    part = picked[start:start + page_size]
    return {
        "items": _decorate(part, kb_names, kb_ids, usernames),
        "total": total, "page": page, "page_size": page_size,
    }


def recent_negative(user: dict, scope: str | None, days: Any, limit: int = 5) -> list[dict]:
    _, _, _, rows, kb_ids = _scoped_rows(user, scope, days, None, default_days=14)
    kb_names = {}
    with get_db() as conn:
        kb_names = {int(r["id"]): r["name"] for r in conn.execute("SELECT id, name FROM knowledge_bases").fetchall()}
    neg = [r for r in rows if int(r["rating"]) == -1 and not is_out_of_scope(r)][: max(1, int(limit or 5))]
    out = []
    for r in neg:
        kb_name, _, _ = _kb_label(int(r["kb_id"] or 0), kb_names, kb_ids)
        out.append({
            "id": int(r["id"]), "qa_id": int(r["qa_id"] or 0),
            "interaction_id": int(r.get("interaction_id") or 0),
            "channel": r.get("channel") or "web", "source": r.get("source") or "user",
            "query": str(r.get("query") or "")[:50],
            "kb_name": kb_name,
            "reasons": reason_labels(reason_codes(r.get("reason"))),
            "comment": str(r.get("comment") or "")[:60],
            "created_at": r.get("created_at") or "",
        })
    return out
