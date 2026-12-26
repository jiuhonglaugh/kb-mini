"""首页健康状态：展示该用户自己设置的默认接口（只读缓存探测信息，不触发网络探测）。"""
from __future__ import annotations

from ... import embedding, profiles


def build_health(uid: int, needs_reindex_count: int) -> dict:
    # 向量化：取该用户默认 embedding 接口，用其配置读已缓存的探测信息（不触发网络探测）
    ep = profiles.default_profile(uid, profiles.KIND_EMBEDDING) or \
        profiles.ensure_seed_profile(uid, profiles.KIND_EMBEDDING)
    ep_ok, ep_model, ep_dim = False, "", 0
    if ep is not None:
        epi = embedding.current_info(profiles.to_embedding_cfg(ep))
        # 自动探测模式（接口未登记 model）且该用户 cfg 尚无缓存时，用全局探测结果兜底：
        # 默认接口本就是从 env 种子拷贝而来，此时它与全局配置等价。
        if epi is None and not (ep["model"] or ""):
            epi = embedding.current_info()
        ep_ok = bool(epi)
        # 优先用探测到的真实型号/维度；未探测则展示接口里登记的值（可能为空=自动探测）
        ep_model = (epi.model if epi else "") or (ep["model"] or "")
        ep_dim = (epi.dim if epi else 0) or (ep["dimensions"] or 0)
    # 问答：取该用户默认 qa 接口
    qp = profiles.default_profile(uid, profiles.KIND_QA) or \
        profiles.ensure_seed_profile(uid, profiles.KIND_QA)
    return {
        "embedding_ok": ep_ok,
        "embedding_name": ep["name"] if ep else "",
        "embedding_model": ep_model,
        "embedding_dim": ep_dim,
        "qa_enabled": bool(qp["enabled"]) if qp else False,
        "qa_name": qp["name"] if qp else "",
        "qa_model": (qp["model"] or "") if qp else "",
        "needs_reindex_count": needs_reindex_count,
    }
