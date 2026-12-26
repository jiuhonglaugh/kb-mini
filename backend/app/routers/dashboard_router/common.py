"""Dashboard 路由公共辅助：时间/范围条件、文本裁剪与聚合上下文。"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

# 只统计"调用类"动作，反映内外部对知识库的实际使用量
CALL_ACTIONS = ("retrieve", "ask", "list_kb", "list_docs", "get_doc", "get_chunks")
# 审计日志关联知识库（用于按 kb 归属过滤），供渠道/外部趋势/召回分析复用
AUDIT_JOIN = " FROM audit_logs a LEFT JOIN knowledge_bases k ON k.id=a.kb_id"


def _last_days(n: int) -> list[str]:
    # 数据库时间统一 UTC，趋势日期键也用 UTC，与 monitoring._day_keys 保持一致
    today = datetime.now(timezone.utc).date()
    return [(today - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def _clip(text: str, n: int = 60) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[:n] + "…"


def _in_clause(column: str, ids: list[int]) -> tuple[str, list[int]]:
    """生成 IN (...) 片段；空集合返回恒假条件，避免漏过滤。"""
    if not ids:
        return "0", []
    marks = ",".join("?" for _ in ids)
    return f"{column} IN ({marks})", list(ids)


def _activity_where(alias: str, kb_ids: list[int], user_ids: list[int] | None) -> tuple[str, list[int]]:
    """问答/检索记录的范围：仅统计测试问答页（web 渠道）产生、且命中范围内知识库或由范围内用户发起的跨库查询。"""
    kb_cond, kb_args = _in_clause(f"{alias}.kb_id", kb_ids)
    if user_ids is None:
        return f"{alias}.channel='web'", []
    if not user_ids:
        return f"{kb_cond} AND {alias}.channel='web'", kb_args
    marks = ",".join("?" for _ in user_ids)
    return (
        f"({kb_cond} OR ({alias}.kb_id=0 AND {alias}.user_id IN ({marks}))) AND {alias}.channel='web'",
        [*kb_args, *user_ids],
    )


def _audit_where_factory(audit_cond: str, audit_args: list):
    """生成审计日志 WHERE 拼接函数（原 dashboard 内嵌闭包）。"""
    def audit_where(extra: str, extra_args: list) -> tuple[str, list]:
        parts = [extra] if extra else []
        if audit_cond:
            parts.append(audit_cond)
        return (" WHERE " + " AND ".join(parts) if parts else ""), [*extra_args, *audit_args]
    return audit_where


def _parse_iso(text: str):
    if not text:
        return None
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None


def _within(text: str, since: datetime) -> bool:
    dt = _parse_iso(text)
    if dt is None:
        return False
    if dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return dt >= since


def _ops_activity_clause(info: dict, kb_ids: list[int], user_ids: list[int] | None) -> tuple[str, list]:
    """监控指标里 ask / retrieve 记录的范围条件（作用于 audit_logs，不带表别名）。

    - 记录所属知识库须在当前空间 + 当前用户权限内；
    - 跨库调用（kb_id=0，如问答实验页勾选多个文档 / 跨库检索）：按审计里快照的
      team_id 归属判断——个人空间只算 team_id=0 的记录（纯个人库），团队空间只算
      team_id=该团队的记录，避免个人空间把团队知识库的调用算进去；
    - 「全部空间」不限 kb_id=0 的调用。
    """
    kb_cond, kb_args = _in_clause("kb_id", kb_ids)
    parts = [kb_cond]
    args: list = [*kb_args]
    mode = info["mode"]
    marks = ",".join("?" for _ in user_ids or [])
    if mode == "all":
        parts.append("kb_id=0")
    elif mode == "team":
        tid = int(info["team_id"])
        if user_ids:
            parts.append(f"(kb_id=0 AND team_id=? AND user_id IN ({marks}))")
            args.append(tid)
            args.extend(int(x) for x in user_ids)
        else:
            parts.append("(kb_id=0 AND team_id=?)")
            args.append(tid)
    elif user_ids:
        parts.append(f"(kb_id=0 AND team_id=0 AND user_id IN ({marks}))")
        args.extend(int(x) for x in user_ids)
    else:
        parts.append("0")
    return "(" + " OR ".join(parts) + ")", args


def _scope_label(info: dict) -> str:
    """当前空间标签：个人空间 / 全部空间 / 团队名。"""
    label = {"personal": "个人空间", "all": "全部空间"}.get(info["mode"], "团队空间")
    if info["mode"] == "team":
        from ... import permissions
        team = permissions.get_team(int(info["team_id"]))
        label = (team or {}).get("name") or label
    return label


@dataclass
class DashCtx:
    """一次 /dashboard 请求内共享的连接、范围条件与时间窗。"""
    conn: Any
    uid: int
    info: dict
    mode: str
    labels: list[str]
    since: str
    today_start: str
    kb_ids: list[int]
    activity_user_ids: list[int] | None
    kb_cond: str
    kb_args: list
    kb_plain_cond: str
    kb_plain_args: list
    qa_cond: str
    qa_args: list
    rt_cond: str
    rt_args: list
    audit_where: Callable
