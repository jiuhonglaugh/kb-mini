"""向量检索主流程：载入过滤后的切块向量、打分排序并组装结果。"""
from __future__ import annotations

import numpy as np

from ..config import settings
from ..database import get_db
from .common import load_kb_vectors
from .scoring import _keyword_scores, cosine_scores, hybrid_score


def search(
    user_id: int,
    kb_id: int | None,
    query_vec: np.ndarray,
    query_text: str,
    top_k: int | None = None,
    threshold: float | None = None,
    hybrid: bool | None = None,
    cfg: dict | None = None,
    doc_query: str = "",
    kb_ids: list[int] | None = None,
    doc_ids: list[int] | None = None,
) -> dict:
    """返回检索结果。所有数据都来自 user_id 过滤后的集合。cfg 为用户生效配置。

    kb_ids 指定知识库列表（空=全部），优先于 kb_id；doc_query 按文件名过滤；
    doc_ids 精确限定文档列表，优先于 kb_ids。
    """
    def g(key):
        return cfg[key] if (cfg is not None and key in cfg) else getattr(settings, key)

    top_k = top_k or g("default_top_k")
    threshold = g("default_threshold") if threshold is None else threshold
    use_hybrid = g("enable_hybrid") if hybrid is None else hybrid

    with get_db() as conn:
        data = load_kb_vectors(conn, user_id, kb_id, doc_query=doc_query, kb_ids=kb_ids, doc_ids=doc_ids)
    if data is None:
        return {"hit": False, "items": []}

    vec_scores = cosine_scores(query_vec, data["matrix"])
    if use_hybrid:
        kw = _keyword_scores(query_text, data["contents"])
        final = hybrid_score(vec_scores, kw, settings.hybrid_alpha)
    else:
        final = vec_scores

    order = np.argsort(-final)[:top_k]
    items = []
    for i in order:
        score = float(final[i])
        # 阈值语义：优先用归一化后的终分判定，兼容老阈值传参
        if score < threshold:
            continue
        items.append(
            {
                "chunk_id": data["ids"][i],
                "doc_id": data["doc_ids"][i],
                "filename": data["filenames"][i],
                "kb_name": data["kb_names"][i],
                "chunk_index": data["chunk_indexes"][i],
                "content": data["contents"][i],
                "score": round(score, 6),
                "char_start": data["char_starts"][i],
                "char_end": data["char_ends"][i],
                "page": data["pages"][i],
                "heading_path": data["heading_paths"][i],
                "img_key": data["img_keys"][i],
            }
        )
    return {"hit": bool(items), "items": items}
