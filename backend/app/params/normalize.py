"""检索参数归一化与知识库级重排覆盖提取。"""
from __future__ import annotations

from ..config import settings

TOP_K_MIN = 1
TOP_K_MAX = 50
THRESHOLD_MIN = -1.0
THRESHOLD_MAX = 1.0


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def normalize_top_k(v) -> int:
    try:
        n = int(v)
    except (TypeError, ValueError):
        n = int(getattr(settings, "default_top_k", 5) or 5)
    return _clamp(n, TOP_K_MIN, TOP_K_MAX)


def normalize_threshold(v) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        f = float(getattr(settings, "default_threshold", 0.0) or 0.0)
    if f != f:  # NaN
        f = 0.0
    return round(_clamp(f, THRESHOLD_MIN, THRESHOLD_MAX), 6)


def _src(raw: str | None) -> str:
    """来源标签归一：personal / sysconfig / system 三选一（settings_store.sources 已判定）。"""
    return raw if raw in ("personal", "sysconfig") else "system"


def kb_rerank_override(target_kbs: list[dict] | None) -> tuple[int | None, int | None, float | None]:
    """从目标知识库提取重排绑定与库级参数覆盖（接口 id / 候选倍率 / 精排过滤线）。

    单库直接采用；多库仅在全部目标库取值一致时采用，否则退回上一级默认，避免互相打架。
    """
    if not target_kbs:
        return None, None, None

    def _one(field: str):
        vals = {k.get(field) for k in target_kbs}
        return next(iter(vals)) if len(vals) == 1 and next(iter(vals)) is not None else None

    pid = _one("rerank_profile_id")
    mult = _one("rerank_candidate_multiplier")
    min_score = _one("rerank_min_score")
    return (
        int(pid) if pid is not None else None,
        max(1, int(mult)) if mult is not None else None,
        float(min_score) if min_score is not None else None,
    )
