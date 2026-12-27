"""审计日志查询接口：分页列表与单条召回明细。"""
from __future__ import annotations

import json
import zlib

from fastapi import Depends, HTTPException

from ... import permissions
from ...config import settings
from ...database import get_db
from .common import _normalize_date, _require_audit_access, router


@router.get("/logs")
def list_audit_logs(
    page: int = 1,
    page_size: int = 15,
    user_id: int | None = None,
    channel: str | None = None,
    action: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    kb_name: str | None = None,
    doc_name: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    scope: str | None = None,
    rerank: int | None = None,
    rewrite: int | None = None,
    user=Depends(_require_audit_access),
):
    """分页查询审计日志。

    - scope：personal（个人空间）/ team:<id>（指定团队）/ all（全系统，仅管理员）；
      不传时：管理员看全部，普通用户看自己各空间的记录。
    - 非管理员（已授予 audit.view）：默认只能看自己的记录；指定 user_id 时必须在「本人 + 子用户树」范围内，否则 403。
    - 管理员：可指定 user_id，不指定则看范围内全部。
    - 空间维度（personal / team:<id>）仅用于收敛范围；团队 owner/admin 也不因角色越权查看同团队他人记录。
      记录归属由 audit_logs.team_id 或关联知识库的 team_id 判定。
    - rerank：0=未重排 / 1=已重排，按召回评分所属轨道筛选。
    - rewrite：0=未改写 / 1=低分兜底改写生效 / 2=总是改写生效。
    - action / kb_name / doc_name 支持模糊匹配；
      keyword 匹配动作/详情/IP/用户名/知识库名/文档名。
    """
    is_admin = bool(user.get("is_admin"))
    uid = int(user["id"])
    sc = (scope or "").strip()
    info = permissions.resolve_scope(user, sc) if sc else None

    where: list[str] = []
    args: list[object] = []

    if is_admin:
        if user_id is not None:
            where.append("a.user_id=?")
            args.append(int(user_id))
        if info is not None:
            cond, sargs = permissions.audit_scope_clause(info, uid)
            if cond:
                where.append(cond)
                args.extend(sargs)
    else:
        # 非管理员：默认仅自己；指定 user_id 时只允许本人或自己创建的子用户树
        allowed = permissions.audit_visible_user_ids(user)
        target = uid
        if user_id is not None:
            if int(user_id) not in allowed:
                raise HTTPException(status_code=403, detail="只能查看自己及子用户的审计记录")
            target = int(user_id)
        where.append("a.user_id=?")
        args.append(target)
        if info is not None and info["mode"] == "personal":
            where.append("COALESCE(NULLIF(a.team_id,0), k.team_id, 0)=0")
        elif info is not None and info["mode"] == "team":
            cond, sargs = permissions.audit_scope_clause({**info, "can_view_all": True}, uid)
            if cond:
                where.append(cond)
                args.extend(sargs)

    if channel and channel.strip():
        where.append("a.channel=?")
        args.append(channel.strip())
    if action and action.strip():
        where.append("a.action LIKE ?")
        args.append(f"%{action.strip()}%")
    if status and status.strip():
        where.append("a.status=?")
        args.append(status.strip())
    if rerank is not None:
        where.append("a.rerank=?")
        args.append(1 if int(rerank) else 0)
    if rewrite is not None:
        where.append("a.rewrite=?")
        args.append(max(0, int(rewrite)))
    if kb_name and kb_name.strip():
        where.append("a.kb_name LIKE ?")
        args.append(f"%{kb_name.strip()}%")
    if doc_name and doc_name.strip():
        where.append("a.doc_names LIKE ?")
        args.append(f"%{doc_name.strip()}%")
    if keyword and keyword.strip():
        kw = f"%{keyword.strip()}%"
        where.append(
            "(a.action LIKE ? OR a.detail LIKE ? OR a.ip LIKE ? OR u.username LIKE ?"
            " OR a.kb_name LIKE ? OR a.doc_names LIKE ? OR t.name LIKE ?)"
        )
        args.extend([kw, kw, kw, kw, kw, kw, kw])
    if date_from and date_from.strip():
        where.append("a.created_at>=?")
        args.append(_normalize_date(date_from))
    if date_to and date_to.strip():
        where.append("a.created_at<=?")
        args.append(_normalize_date(date_to, end=True))

    clause = " WHERE " + " AND ".join(where) if where else ""
    page = max(1, int(page))
    page_size = min(max(1, int(page_size)), 200)
    offset = (page - 1) * page_size

    joins = (
        " FROM audit_logs a"
        " LEFT JOIN users u ON u.id=a.user_id"
        " LEFT JOIN knowledge_bases k ON k.id=a.kb_id"
        " LEFT JOIN teams t ON t.id=COALESCE(NULLIF(a.team_id,0), k.team_id, 0)"
    )
    with get_db() as conn:
        total = conn.execute(
            f"SELECT COUNT(*){joins}{clause}", args
        ).fetchone()[0]
        rows = conn.execute(
            f"""SELECT a.id, a.user_id, u.username, a.channel, a.action,
                       a.detail, a.ip, a.status, a.created_at,
                       a.kb_id, a.hit_count, a.top_score, a.avg_score, a.low_count,
                       a.kb_name, a.doc_names, a.rerank, a.rewrite,
                       CASE WHEN a.recall_snapshot IS NULL THEN 0 ELSE 1 END AS has_snapshot,
                       COALESCE(NULLIF(a.team_id,0), k.team_id, 0) AS team_id,
                       t.name AS team_name,
                       a.resource_type, a.resource_id, a.capability
                {joins}{clause}
                ORDER BY a.id DESC LIMIT ? OFFSET ?""",
            [*args, page_size, offset],
        ).fetchall()

    return {
        "items": [dict(r) for r in rows],
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "scope": info["scope"] if info else "",
    }


def _row_visible(conn, user: dict, row) -> bool:
    """当前用户是否可查看某条审计记录（与列表可见范围保持一致）。"""
    if permissions.is_admin(user):
        return True
    uid = int(user["id"])
    owner = int(row["user_id"] or 0)
    if owner == uid:
        return True
    return owner in permissions.audit_visible_user_ids(user)


@router.get("/logs/{log_id}/detail")
def get_audit_log_detail(log_id: int, user=Depends(_require_audit_access)):
    """单条审计记录的召回明细（片段、双分数、名次、重排元信息）。

    旧记录未保存快照时 snapshot 为 null，仅返回汇总字段与 low_line。
    """
    with get_db() as conn:
        row = conn.execute(
            """SELECT a.id, a.user_id, u.username, a.channel, a.action, a.detail, a.ip,
                      a.status, a.created_at, a.kb_id, a.hit_count, a.top_score,
                      a.avg_score, a.low_count, a.kb_name, a.doc_names, a.rerank, a.rewrite,
                      a.recall_snapshot,
                      COALESCE(NULLIF(a.team_id,0), k.team_id, 0) AS team_id,
                      t.name AS team_name, k.name AS kb_display_name
               FROM audit_logs a
               LEFT JOIN users u ON u.id=a.user_id
               LEFT JOIN knowledge_bases k ON k.id=a.kb_id
               LEFT JOIN teams t ON t.id=COALESCE(NULLIF(a.team_id,0), k.team_id, 0)
               WHERE a.id=?""",
            (int(log_id),),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="审计记录不存在")
        if not _row_visible(conn, user, row):
            raise HTTPException(status_code=403, detail="无权查看该审计记录")

    snap = None
    blob = row["recall_snapshot"]
    if blob:
        try:
            snap = json.loads(zlib.decompress(bytes(blob)).decode("utf-8"))
        except Exception:  # noqa: BLE001 - 快照损坏时降级为仅汇总信息
            snap = None
    log = {k: row[k] for k in row.keys() if k != "recall_snapshot"}
    log["has_snapshot"] = 1 if snap is not None else 0
    log["kb_display_name"] = log.get("kb_display_name") or log.get("kb_name") or ""
    reranked = int(log.get("rerank") or 0) == 1
    low_line = float(
        getattr(settings, "rerank_low_score" if reranked else "recall_low_score", 0.45)
    )
    return {"log": log, "snapshot": snap, "low_line": low_line}
