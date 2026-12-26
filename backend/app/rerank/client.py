"""重排序调用与连通性测试。"""
from __future__ import annotations

import time

import httpx

from ..config import settings
from .breaker import RerankError
from .parsing import _endpoint, _extract_error, _extract_scores, _friendly_status, _headers


def rerank_documents(
    cfg: dict,
    query: str,
    documents: list[str],
    top_n: int | None = None,
) -> list[tuple[int, float]]:
    """对候选片段精排打分，返回 [(候选下标, 原始分)] 按分数降序。

    失败抛 RerankError。重试仅针对 429 / 5xx / 网络错误，总尝试次数 = 1 + rerank_max_retries。
    """
    docs = [str(d or "") for d in (documents or [])]
    if not docs:
        return []
    url = _endpoint(cfg.get("rerank_base_url", ""))
    model = str(cfg.get("rerank_model") or "").strip()
    timeout = float(cfg.get("rerank_timeout") or settings.rerank_timeout or 15.0)
    extra = cfg.get("rerank_max_retries")
    if extra is None:
        extra = settings.rerank_max_retries
    attempts = 1 + max(0, int(extra or 0))
    payload: dict = {
        "query": str(query or ""),
        "documents": docs,
        "top_n": int(top_n or len(docs)),
    }
    if model:
        payload["model"] = model
    headers = _headers(cfg.get("rerank_api_key", ""))

    last_err = "重排序服务调用失败"
    for attempt in range(attempts):
        try:
            resp = httpx.post(url, json=payload, headers=headers, timeout=timeout)
        except Exception as e:  # noqa: BLE001 - 网络/超时统一重试
            last_err = f"重排序服务调用失败：{str(e)[:160]}"
            if attempt < attempts - 1:
                time.sleep(0.3 * (attempt + 1))
                continue
            raise RerankError(last_err) from e

        if resp.status_code == 200:
            try:
                body = resp.json()
            except Exception as e:  # noqa: BLE001
                raise RerankError("重排序响应不是合法 JSON") from e
            scores = _extract_scores(body, len(docs))
            return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))

        detail = _extract_error(resp)
        last_err = _friendly_status(resp.status_code, detail)
        if (resp.status_code == 429 or resp.status_code >= 500) and attempt < attempts - 1:
            time.sleep(0.3 * (attempt + 1))
            continue
        break
    raise RerankError(last_err)


def test_rerank(base_url: str, api_key: str, model: str = "", timeout: float = 15.0) -> tuple[bool, str]:
    """连通性测试：用 2 条样例文档验证接口可用，且能把明显相关的文档排第一。"""
    if not str(base_url or "").strip():
        return False, "请先填写接口地址"
    cfg = {
        "rerank_base_url": base_url,
        "rerank_api_key": api_key,
        "rerank_model": model,
        "rerank_timeout": timeout,
        "rerank_max_retries": 0,
    }
    docs = [
        "本周食堂菜单：周一米饭，周二面条。",
        "重置登录密码：进入系统设置 → 安全中心，点击修改密码并按提示完成验证。",
    ]
    try:
        ranked = rerank_documents(cfg, "怎么重置登录密码？", docs)
    except RerankError as e:
        return False, str(e)
    if not ranked:
        return False, "重排序接口返回了空结果"
    top = ranked[0][0]
    if top == 1:
        return True, f"连接成功，样例排序符合预期（Top1 分数 {ranked[0][1]:.4g}）"
    return True, "连接成功，但样例排序与预期不一致，请确认该模型是否为重排序模型"
