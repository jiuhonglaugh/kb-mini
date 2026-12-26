"""LLM 调用公共部分：异常类型、重试常量、鉴权头与上游错误友好化。"""
from __future__ import annotations

import httpx

# 429 退避：最多重试次数与基础间隔（秒）
QA_MAX_RETRIES = 3
QA_BACKOFF_BASE = 1.0


class LLMError(Exception):
    """面向用户的 LLM 调用错误（已做友好化文案）。"""


def _headers(api_key: str, base_headers: dict | None = None) -> dict[str, str]:
    headers = dict(base_headers or {})
    if api_key and api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    return headers


def _extract_error(resp: httpx.Response) -> str:
    """尽量从上游响应体里取出可读的错误信息。"""
    try:
        data = resp.json()
        # OpenAI 风格：{"error": {"message": "..."}}
        err = data.get("error") if isinstance(data, dict) else None
        if isinstance(err, dict) and err.get("message"):
            return str(err["message"])[:300]
        if isinstance(err, str):
            return err[:300]
        if isinstance(data, dict) and data.get("message"):
            return str(data["message"])[:300]
    except Exception:  # noqa: BLE001
        pass
    return (resp.text or "").strip()[:300]


def _friendly(status: int, detail: str) -> str:
    mapping = {
        400: "请求格式有误或模型不支持该参数",
        401: "API Key 无效或已过期",
        403: "API Key 无访问权限或账户未开通",
        404: "接口地址或模型名称不正确（请确认地址指向 /v1 或 /paas/v4）",
        429: "请求过于频繁或账户额度/余额不足（限流）",
        500: "上游服务内部错误",
        502: "上游网关错误",
        503: "上游服务暂时不可用",
        504: "上游服务响应超时",
    }
    prefix = mapping.get(status, f"上游返回 HTTP {status}")
    return f"{prefix}{('：' + detail) if detail else ''}"
