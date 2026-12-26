"""模型列表探测。"""
from __future__ import annotations

import httpx

from .common import LLMError, _extract_error, _friendly, _headers


def list_models(base_url: str, api_key: str = "", timeout: float = 15.0) -> list[str]:
    """GET {base_url}/models，返回模型 id 列表。失败抛 LLMError。"""
    url = f"{base_url.rstrip('/')}/models"
    try:
        resp = httpx.get(url, headers=_headers(api_key), timeout=timeout)
    except Exception as e:  # noqa: BLE001
        raise LLMError(f"无法连接模型列表接口：{str(e)[:200]}") from e
    if resp.status_code != 200:
        raise LLMError(_friendly(resp.status_code, _extract_error(resp)))
    try:
        data = resp.json()
        items = data.get("data", []) if isinstance(data, dict) else []
        models = [str(it["id"]) for it in items if isinstance(it, dict) and it.get("id")]
    except Exception as e:  # noqa: BLE001
        raise LLMError(f"解析模型列表失败：{str(e)[:200]}") from e
    if not models:
        raise LLMError("接口返回了空的模型列表，请手动填写模型名")
    return models
