"""重排序地址、响应解析、分数归一化与错误文案。"""
from __future__ import annotations

import math

import httpx

from .breaker import RerankError


def _endpoint(base_url: str) -> str:
    b = str(base_url or "").strip().rstrip("/")
    if not b:
        raise RerankError("重排序接口地址为空")
    if b.endswith("/rerank"):
        return b
    return b + "/rerank"


def _headers(api_key: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    key = str(api_key or "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _parse_entries(body) -> list:
    """从各厂商响应中取出结果数组；解析不出返回 None。"""
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for k in ("results", "data"):
            v = body.get(k)
            if isinstance(v, list):
                return v
        out = body.get("output")
        if isinstance(out, dict):
            for k in ("results", "data"):
                v = out.get(k)
                if isinstance(v, list):
                    return v
    return None


def _extract_scores(body, count: int) -> dict[int, float]:
    """解析响应为 {候选下标: 原始分}。允许只返回部分下标；无任何合法项则报错。"""
    entries = _parse_entries(body)
    if entries is None:
        raise RerankError("无法解析重排序响应（缺少 results 字段）")
    scores: dict[int, float] = {}
    for it in entries:
        if not isinstance(it, dict):
            continue
        idx = it.get("index", it.get("document_index"))
        sc = it.get("relevance_score", it.get("score", it.get("relevanceScore")))
        if idx is None or sc is None:
            continue
        try:
            i = int(idx)
            s = float(sc)
        except (TypeError, ValueError):
            continue
        if 0 <= i < count and math.isfinite(s):
            scores[i] = s
    if not scores:
        raise RerankError("重排序响应中没有有效的打分结果")
    return scores


def normalize_scores(raw: dict[int, float]) -> dict[int, float]:
    """归一到 [0,1]：全部落在 [0,1] 原样；出现越界值（logits 型）逐条 sigmoid。"""
    if not raw:
        return {}
    vals = list(raw.values())
    if all(0.0 <= v <= 1.0 for v in vals):
        return {k: float(v) for k, v in raw.items()}

    def _sig(x: float) -> float:
        if x >= 0:
            z = math.exp(-x)
            return 1.0 / (1.0 + z)
        z = math.exp(x)
        return z / (1.0 + z)

    return {k: float(_sig(v)) for k, v in raw.items()}


def _friendly_status(status: int, detail: str) -> str:
    tail = f"：{detail[:160]}" if detail else ""
    if status in (401, 403):
        return f"重排序接口鉴权失败（{status}），请检查 API Key{tail}"
    if status == 404:
        return f"重排序接口地址不存在（404），请确认地址指向 /rerank{tail}"
    if status == 429:
        return f"重排序接口限流（429），请稍后重试{tail}"
    if status >= 500:
        return f"重排序服务暂时不可用（{status}）{tail}"
    return f"重排序接口返回错误（{status}）{tail}"


def _extract_error(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict):
                return str(err.get("message") or err)[:200]
            if err:
                return str(err)[:200]
            if body.get("message"):
                return str(body["message"])[:200]
    except Exception:  # noqa: BLE001
        pass
    return str(getattr(resp, "text", "") or "")[:200]
