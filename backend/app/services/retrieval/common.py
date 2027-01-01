"""检索与召回：召回质量指标、审计快照与外部渠道交互留痕。"""
from __future__ import annotations

from ... import feedback_service
from ...config import settings
from ...database import get_db

_SNAPSHOT_FIELDS = (
    "chunk_id", "doc_id", "filename", "kb_name", "chunk_index", "page", "heading_path",
    "score", "recall_score", "rerank_score", "recall_rank", "rerank_rank", "matched_query",
    "img_key",  # 图片块归组键（审计/评测详情里据此显示原图）
)
_SNAPSHOT_MAX_ITEMS = 60
_SNAPSHOT_MAX_CONTENT = 4000


def recall_metrics(items: list[dict], kb_id: int | None, reranked: bool = False) -> dict:
    """从召回结果计算审计用的召回质量指标（含知识库名/文档名快照）。

    低分参考线按轨道取：未重排用 recall_low_score（融合分）；已重排用 rerank_low_score
    （归一化精排分）。reranked 必须与本次响应实际使用的分数标尺一致（降级时传 False）。
    """
    scores = [float(it.get("score", 0) or 0) for it in (items or [])]
    if reranked:
        low_line = float(getattr(settings, "rerank_low_score", 0.45))
    else:
        low_line = float(getattr(settings, "recall_low_score", 0.45))
    # 命中项名称快照：跨库检索时按召回顺序去重拼接，便于审计页展示与筛选
    kb_names: list[str] = []
    doc_names: list[str] = []
    for it in (items or []):
        name = str(it.get("kb_name") or "").strip()
        if name and name not in kb_names:
            kb_names.append(name)
        fname = str(it.get("filename") or "").strip()
        if fname and fname not in doc_names:
            doc_names.append(fname)
    return {
        "kb_id": int(kb_id or 0),
        "hit_count": len(scores),
        "top_score": max(scores) if scores else 0.0,
        "avg_score": (sum(scores) / len(scores)) if scores else 0.0,
        "low_count": sum(1 for s in scores if s < low_line),
        "kb_name": "、".join(kb_names),
        "doc_names": "、".join(doc_names),
        "rerank": 1 if reranked else 0,
    }


def _recall_snapshot(query: str, items: list[dict] | None, rerank_meta: dict | None,
                     rewrite_meta: dict | None = None) -> dict:
    """构造审计用的召回明细快照（压缩后写入 audit_logs.recall_snapshot）。

    控制体积：最多 60 条、片段正文每条约 4000 字；其余字段（双分数、名次、出处）原样保留。
    rewrite_meta：问题改写元信息（档位、来源、模型、耗时、改写查询与各自命中数）。
    """
    snap_items: list[dict] = []
    for it in (items or [])[:_SNAPSHOT_MAX_ITEMS]:
        row = {k: it.get(k) for k in _SNAPSHOT_FIELDS if k in it}
        content = str(it.get("content") or "")
        if len(content) > _SNAPSHOT_MAX_CONTENT:
            content = content[:_SNAPSHOT_MAX_CONTENT] + "…"
        row["content"] = content
        snap_items.append(row)
    meta = rerank_meta or {}
    rw = rewrite_meta or {}
    variants = []
    for v in (rw.get("variants") or [])[:8]:
        if isinstance(v, dict):
            variants.append({
                "query": str(v.get("query") or "")[:200],
                "hit_count": int(v.get("hit_count") or 0),
                "top_score": float(v.get("top_score") or 0),
            })
        elif isinstance(v, str):
            variants.append({"query": v[:200], "hit_count": 0, "top_score": 0.0})
    return {
        "query": str(query or "")[:500],
        "items": snap_items,
        "rerank": {
            "enabled": bool(meta.get("enabled")),
            "applied": bool(meta.get("applied")),
            "profile_name": str(meta.get("profile_name") or ""),
            "model": str(meta.get("model") or ""),
            "candidates": int(meta.get("candidates") or 0),
            "elapsed_ms": int(meta.get("elapsed_ms") or 0),
            "fallback_reason": str(meta.get("fallback_reason") or ""),
        },
        "rewrite": {
            "enabled": bool(rw.get("enabled")),
            "applied": bool(rw.get("applied")),
            "mode": str(rw.get("mode") or "off"),
            "source": str(rw.get("source") or ""),
            "token_name": str(rw.get("token_name") or ""),
            "model": str(rw.get("model") or ""),
            "elapsed_ms": int(rw.get("elapsed_ms") or 0),
            "fallback_reason": str(rw.get("fallback_reason") or ""),
            "variants": variants,
        },
    }


def _record_interaction(user_id: int, channel: str, kb_id: int, query: str,
                        items: list[dict], hit: bool, reranked: bool) -> int | None:
    """外部渠道检索交互留痕（agent_interactions）：供模型自动回传反馈时按 interaction_id 定位。"""
    cause, top, names = feedback_service.compute_cause(items, hit, reranked)
    try:
        with get_db() as conn:
            cur = conn.execute(
                """INSERT INTO agent_interactions
                   (user_id, channel, kb_id, query, hit, rerank, top_score, cause, doc_names)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (user_id, channel or "rest", kb_id or 0, query or "",
                 1 if hit else 0, 1 if reranked else 0, top, cause, names),
            )
            return int(cur.lastrowid)
    except Exception:  # noqa: BLE001 - 交互留痕失败不影响检索本身
        return None
