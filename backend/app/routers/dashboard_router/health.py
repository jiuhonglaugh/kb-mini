"""首页健康状态：展示该用户自己设置的默认接口（读探测缓存，未命中时做一次短超时探测并缓存）。"""
from __future__ import annotations

import threading
import time

from ... import embedding, profiles

# 首页探测用短超时（不跟随接口配置里给入库/检索留的长超时），且只试 1 次
_PROBE_TIMEOUT = 5.0
# 探测失败的负缓存时长：向量化服务不可用时，避免每次刷首页都卡在探测上
_FAIL_TTL = 60.0
_failed_until: dict[str, float] = {}
_fail_lock = threading.Lock()


def _lazy_info(cfg: dict | None):
    """读探测缓存；未命中时探测一次（短超时、不重试）并写入缓存。

    失败不抛错，只按配置指纹记 60s 负缓存，期间直接返回 None（页面显示「未探测」）。
    """
    info = embedding.current_info(cfg)
    if info is not None:
        return info
    key = embedding._cfg_key(cfg)
    now = time.monotonic()
    with _fail_lock:
        if _failed_until.get(key, 0.0) > now:
            return None
    probe_cfg = {} if cfg is None else dict(cfg)
    # 超时/重试不参与缓存指纹，只影响这一次探测本身
    probe_cfg["embedding_timeout"] = min(float(embedding._g(cfg, "embedding_timeout") or _PROBE_TIMEOUT),
                                         _PROBE_TIMEOUT)
    probe_cfg["embedding_max_retries"] = 1
    try:
        info = embedding.ensure_info(probe_cfg)
        with _fail_lock:
            _failed_until.pop(key, None)
        return info
    except Exception:  # noqa: BLE001 - 探测失败只影响展示，不阻断概览接口
        with _fail_lock:
            _failed_until[key] = time.monotonic() + _FAIL_TTL
        return None


def build_health(uid: int, needs_reindex_count: int) -> dict:
    # 向量化：取该用户默认 embedding 接口，读缓存；没探测过就探一次（会自动探测模式也能显示真实型号/维度）
    ep = profiles.default_profile(uid, profiles.KIND_EMBEDDING) or \
        profiles.ensure_seed_profile(uid, profiles.KIND_EMBEDDING)
    ep_ok, ep_model, ep_dim = False, "", 0
    if ep is not None:
        epi = _lazy_info(profiles.to_embedding_cfg(ep))
        # 自动探测模式（接口未登记 model）且该用户 cfg 尚无缓存时，用全局探测结果兜底：
        # 默认接口本就是从 env 种子拷贝而来，此时它与全局配置等价。
        if epi is None and not (ep["model"] or ""):
            epi = _lazy_info(None)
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
