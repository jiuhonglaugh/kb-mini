"""余弦相似度、轻量 BM25 近似与混合分数归一化融合。"""
from __future__ import annotations

import numpy as np


def cosine_scores(query_vec: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    q = np.asarray(query_vec, dtype=np.float32)
    q_norm = np.linalg.norm(q)
    m_norm = np.linalg.norm(matrix, axis=1)
    denom = m_norm * q_norm
    denom[denom == 0] = 1e-12
    return (matrix @ q) / denom


def _keyword_scores(query: str, contents: list[str]) -> np.ndarray:
    """轻量 BM25 近似：中文按 2-gram + 单字，英文按词，做 IDF 加权的词频匹配。"""
    import re

    def tokenize(text: str) -> list[str]:
        text = text.lower()
        tokens: list[str] = []
        for seg in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9]+", text):
            if "\u4e00" <= seg[0] <= "\u9fff":
                tokens.extend(seg[i : i + 2] for i in range(len(seg) - 1))
                tokens.extend(seg)  # 单字兜底
            else:
                tokens.append(seg)
        return tokens

    q_tokens = tokenize(query)
    if not q_tokens:
        return np.zeros(len(contents), dtype=np.float32)
    doc_tokens = [tokenize(c) for c in contents]
    n = len(doc_tokens)
    df: dict[str, int] = {}
    for toks in doc_tokens:
        for t in set(toks):
            df[t] = df.get(t, 0) + 1
    import math

    scores = np.zeros(n, dtype=np.float32)
    for i, toks in enumerate(doc_tokens):
        tf: dict[str, int] = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        for t in q_tokens:
            if t not in tf:
                continue
            idf = math.log(1 + (n - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
            scores[i] += idf * (tf[t] / (tf[t] + 0.5))
    return scores


def hybrid_score(
    vec_scores: np.ndarray, kw_scores: np.ndarray, alpha: float
) -> np.ndarray:
    """先各自归一化，再加权融合。alpha=1 纯向量，0 纯关键词。"""
    def norm(x: np.ndarray) -> np.ndarray:
        lo, hi = float(x.min()), float(x.max())
        if hi - lo < 1e-12:
            # 只有一个候选或分数全相同时：有正值给 1.0，否则给 0
            return np.ones_like(x) if hi > 0 else np.zeros_like(x)
        return (x - lo) / (hi - lo)

    return alpha * norm(vec_scores) + (1 - alpha) * norm(kw_scores)
