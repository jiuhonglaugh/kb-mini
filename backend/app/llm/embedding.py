"""向量化接口连通性测试（兼容 OpenAI / texts 两种格式）。"""
from __future__ import annotations

import httpx

from .common import _extract_error, _friendly, _headers


def test_embedding(base_url: str, api_key: str, model: str = "", timeout: float = 20.0) -> tuple[bool, str]:
    """用一段短文本测试向量化接口是否可用。兼容 OpenAI / texts 两种格式。

    返回 (成功?, 提示信息)。api_key 为空表示无认证（不带 Authorization 头）。
    """
    url = f"{base_url.rstrip('/')}/embeddings"
    headers = _headers(api_key)
    text = "向量化连通性探测"
    payload_openai: dict = {"input": [text]}
    if model:
        payload_openai["model"] = model
    # 先试标准 OpenAI 格式，失败再试私有 texts 格式
    for payload in (payload_openai, {"texts": [text]}):
        try:
            resp = httpx.post(url, headers=headers, json=payload, timeout=timeout)
        except Exception as e:  # noqa: BLE001
            return False, f"网络请求失败：{str(e)[:150]}"
        if resp.status_code == 200:
            try:
                data = resp.json()
                vecs = data.get("data") if isinstance(data, dict) else None
                if not isinstance(vecs, list) or not vecs:
                    vecs = data.get("embeddings") if isinstance(data, dict) else None
                if isinstance(vecs, list) and vecs:
                    first = vecs[0]
                    vec = first.get("embedding") if isinstance(first, dict) else first
                    dim = len(vec) if isinstance(vec, list) else "?"
                    return True, f"连接成功，返回向量维度 {dim}（模型 {model or '默认'}）"
                return True, "连接成功（服务已响应，向量格式未识别）"
            except Exception:  # noqa: BLE001
                return True, "连接成功"
        # 422/400 可能是格式不对，继续尝试下一种；其余直接判定失败
        if resp.status_code not in (400, 422, 404):
            return False, _friendly(resp.status_code, _extract_error(resp))
    return False, "请求格式不被服务接受，请检查地址与模型名"
