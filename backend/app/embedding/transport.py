"""Embedding HTTP 调用、双格式解析与模型名探测。"""
from __future__ import annotations

import httpx

from .common import EmbeddingInfo, _g, _headers


def _post(payload: dict, cfg: dict | None = None) -> dict:
    """无状态 POST 调用；认证头按（用户）配置决定。"""
    url = f"{str(_g(cfg, 'embedding_base_url')).rstrip('/')}/embeddings"
    timeout = float(_g(cfg, "embedding_timeout"))
    retries = max(1, int(_g(cfg, "embedding_max_retries")))
    last_err: Exception | None = None
    for _ in range(retries):
        try:
            resp = httpx.post(url, json=payload, headers=_headers(cfg), timeout=timeout)
            if resp.status_code == 422:
                return {"_status": 422, "_body": resp.text}
            resp.raise_for_status()
            return resp.json()
        except Exception as e:  # noqa: BLE001 - 网络错误统一重试
            last_err = e
    raise RuntimeError(f"Embedding 服务调用失败: {last_err}")


def _parse_openai(body: dict, expect: int) -> list[list[float]] | None:
    data = body.get("data")
    if not isinstance(data, list):
        return None
    items = sorted(data, key=lambda x: x.get("index", 0))
    vecs = [x.get("embedding") for x in items]
    if any(v is None for v in vecs):
        return None
    if expect and len(vecs) != expect:
        return None
    return vecs


def _parse_texts(body: dict, expect: int) -> list[list[float]] | None:
    vecs = body.get("embeddings")
    if not isinstance(vecs, list):
        return None
    if expect and len(vecs) != expect:
        return None
    return vecs


def _embed_once(texts: list[str], info: EmbeddingInfo | None, cfg: dict | None) -> list[list[float]]:
    style = info.style if info else "openai"
    model = _g(cfg, "embedding_model")
    if style == "openai":
        payload: dict = {"input": texts}
        if model:
            payload["model"] = model
        body = _post(payload, cfg)
        if body.get("_status") == 422:
            body = _post({"texts": texts}, cfg)
            parsed = _parse_texts(body, len(texts))
            if parsed is not None:
                if info:
                    object.__setattr__(info, "style", "texts")
                return parsed
        parsed = _parse_openai(body, len(texts))
        if parsed is None:
            raise RuntimeError(f"无法解析 embedding 响应: {str(body)[:200]}")
        return parsed
    else:
        body = _post({"texts": texts}, cfg)
        parsed = _parse_texts(body, len(texts))
        if parsed is None:
            payload = {"input": texts}
            if model:
                payload["model"] = model
            body = _post(payload, cfg)
            parsed = _parse_openai(body, len(texts))
            if parsed is not None and info:
                object.__setattr__(info, "style", "openai")
        if parsed is None:
            raise RuntimeError(f"无法解析 embedding 响应: {str(body)[:200]}")
        return parsed


def _detect_model_name(cfg: dict | None) -> str | None:
    if _g(cfg, "embedding_model"):
        return str(_g(cfg, "embedding_model"))
    try:
        resp = httpx.get(
            f"{str(_g(cfg, 'embedding_base_url')).rstrip('/')}/models",
            headers=_headers(cfg),
            timeout=float(_g(cfg, "embedding_timeout")),
        )
        if resp.status_code == 200:
            data = resp.json().get("data", [])
            if data and isinstance(data, list):
                return data[0].get("id")
    except Exception:  # noqa: BLE001 - 没有 /models 不影响使用
        return None
    return None
