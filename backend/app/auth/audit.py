"""审计日志写入：自动带请求级 IP / 渠道覆盖与召回快照压缩。"""
from __future__ import annotations

import json
import zlib

from ..database import get_db, resolve_audit_context
from .common import _audit_channel, get_audit_ip


def audit(
    user_id: int | None,
    channel: str,
    action: str,
    detail: str = "",
    ip: str = "",
    status: str = "success",
    kb_id: int = 0,
    hit_count: int = 0,
    top_score: float = 0.0,
    avg_score: float = 0.0,
    low_count: int = 0,
    kb_name: str = "",
    doc_names: str = "",
    team_id: int = 0,
    rerank: int = 0,
    rewrite: int = 0,
    snapshot: dict | None = None,
    resource_type: str = "",
    resource_id: int = 0,
    capability: str = "",
    elapsed_ms: int = 0,
    retrieval_ms: int = 0,
    embed_ms: int = 0,
    rerank_ms: int = 0,
    llm_ms: int = 0,
    tokens_in: int = 0,
    tokens_out: int = 0,
) -> None:
    """写审计日志。

    status: success（默认）/ denied。越权尝试一律记 denied，
    便于在审计页按结果筛选"被拒绝的访问"。

    召回指标（kb_id/hit_count/top_score/avg_score/low_count/kb_name/doc_names）
    仅 retrieve / ask 写入，供 Dashboard 分析召回质量、为切块优化提供依据。
    kb_name / doc_names 是命中项的名称快照（跨库多个以「、」分隔），
    避免库/文档被改名或删除后审计记录无法溯源。
    snapshot：召回明细快照（查询、片段、双分数、重排元信息），zlib 压缩后存 BLOB，
    供审计页按需查看；列表查询不读取该列。
    """
    if not ip:
        ip = get_audit_ip()
    # channel 为 "web" 时允许被请求级标记覆盖（REST + API Token => rest）。
    # 这样不必改动所有 REST 路由里硬编码的 "web"，也能正确区分内外部调用。
    ch = _audit_channel.get() or channel
    blob = None
    if snapshot:
        try:
            blob = zlib.compress(
                json.dumps(snapshot, ensure_ascii=False, default=str).encode("utf-8"), 6
            )
        except Exception:  # noqa: BLE001 - 快照序列化失败不影响审计写入
            blob = None
    with get_db() as conn:
        kb_id, team_id = resolve_audit_context(conn, detail, kb_id, team_id)
        conn.execute(
            """INSERT INTO audit_logs
               (user_id, channel, action, detail, ip, status, kb_id, hit_count, top_score, avg_score, low_count, kb_name, doc_names,
                team_id, resource_type, resource_id, capability, rerank, rewrite, recall_snapshot,
                elapsed_ms, retrieval_ms, embed_ms, rerank_ms, llm_ms, tokens_in, tokens_out)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                user_id, ch, action, detail, ip, status,
                int(kb_id), int(hit_count), float(top_score), float(avg_score), int(low_count),
                kb_name or "", doc_names or "",
                int(team_id), resource_type or "", int(resource_id), capability or "",
                int(rerank or 0), int(rewrite or 0), blob,
                max(0, int(elapsed_ms or 0)), max(0, int(retrieval_ms or 0)),
                max(0, int(embed_ms or 0)), max(0, int(rerank_ms or 0)), max(0, int(llm_ms or 0)),
                max(0, int(tokens_in or 0)), max(0, int(tokens_out or 0)),
            ),
        )
