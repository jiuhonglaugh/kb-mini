"""批量向量化入口（支持进度回调与中止检查）。"""
from __future__ import annotations

import numpy as np

from .. import embedding as _pkg
from .common import _g
from .transport import _embed_once


class EmbeddingCancelled(Exception):
    """向量化被用户中止（stop_check 返回 True 时抛出）。"""


def embed(
    texts: list[str],
    cfg: dict | None = None,
    progress_callback=None,
    stop_check=None,
) -> np.ndarray:
    """把文本列表转成 (n, dim) 的 float32 矩阵，顺序与输入一致。

    stop_check: 可选无参回调，返回 True 时立即中断向量化（每个 batch 前检查）。
    """
    if not texts:
        info = _pkg.current_info(cfg)
        return np.empty((0, info.dim if info else 0), dtype=np.float32)
    info = _pkg.ensure_info(cfg)
    out: list[list[float]] = []
    bs = max(1, int(_g(cfg, "embedding_batch_size")))
    total = len(texts)
    for i in range(0, total, bs):
        if stop_check and stop_check():
            raise EmbeddingCancelled()
        batch = texts[i : i + bs]
        out.extend(_embed_once(batch, info, cfg))
        if progress_callback:
            try:
                progress_callback(min(i + len(batch), total), total)
            except Exception:  # noqa: BLE001 - 回调失败不影响主流程
                pass
    if len(out) != total:
        raise RuntimeError("embedding 返回数量与输入不一致")
    return np.asarray(out, dtype=np.float32)


def embed_one(text: str, cfg: dict | None = None) -> np.ndarray:
    return _pkg.embed([text], cfg)[0]
