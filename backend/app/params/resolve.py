"""检索参数解析主入口：按 request > kb > personal > sysconfig > system 收口。"""
from __future__ import annotations

from .. import settings_store
from .normalize import _src, kb_rerank_override, normalize_threshold, normalize_top_k


def resolve(
    user_id: int,
    *,
    top_k=None,
    threshold=None,
    hybrid=None,
    rerank: bool | None = None,
    cfg: dict | None = None,
    kb_rows: list[dict] | None = None,
) -> dict:
    """解析「本次检索」的生效参数与来源。调用方不再自己读 settings / cfg 取默认值。

    - top_k / threshold / hybrid：请求传了就以请求为准（sources=request），否则回落个人设置/系统参数/默认；
    - rerank=None 表示「按设置自动」；True / False 为本次显式开关，仍受 rerank_enabled 总开关约束
      （与改造前 `rerank is not False and rerank_enabled` 的语义保持一致）；
    - 传入 kb_rows 时附带库级覆盖（重排接口 / 候选倍率 / 精排过滤线）。
    """
    cfg = cfg if cfg is not None else settings_store.effective(user_id)
    src = settings_store.sources(user_id)

    sources: dict[str, str] = {}
    if top_k is None:
        tk = normalize_top_k(cfg.get("default_top_k"))
        sources["top_k"] = _src(src.get("default_top_k"))
    else:
        tk = normalize_top_k(top_k)
        sources["top_k"] = "request"

    if threshold is None:
        th = normalize_threshold(cfg.get("default_threshold"))
        sources["threshold"] = _src(src.get("default_threshold"))
    else:
        th = normalize_threshold(threshold)
        sources["threshold"] = "request"

    if hybrid is None:
        hy = bool(cfg.get("enable_hybrid", True))
        sources["hybrid"] = _src(src.get("enable_hybrid"))
    else:
        hy = bool(hybrid)
        sources["hybrid"] = "request"

    toggle = bool(cfg.get("rerank_enabled", True))
    if rerank is None:
        enabled = toggle
        sources["rerank"] = _src(src.get("rerank_enabled"))
    else:
        enabled = toggle and bool(rerank)
        sources["rerank"] = "request"

    kb_pid, kb_mult, kb_min_score = kb_rerank_override(kb_rows)
    return {
        "top_k": tk,
        "threshold": th,
        "hybrid": hy,
        "rerank": rerank,
        "rerank_enabled": enabled,
        "kb_rerank_profile_id": kb_pid,
        "kb_rerank_multiplier": kb_mult,
        "kb_rerank_min_score": kb_min_score,
        "sources": sources,
    }
