"""对话补全与连通性测试（429/5xx 退避重试）。"""
from __future__ import annotations

import time

import httpx

from .common import (
    QA_BACKOFF_BASE,
    QA_MAX_RETRIES,
    LLMError,
    _extract_error,
    _friendly,
    _headers,
)


def chat_complete(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict],
    timeout: float = 60.0,
    temperature: float = 0.2,
    max_retries: int = QA_MAX_RETRIES,
    backoff_base: float = QA_BACKOFF_BASE,
    usage_out: dict | None = None,
) -> str:
    """调用 {base_url}/chat/completions，429/5xx 自动退避重试，返回回复文本。

    失败抛 LLMError（文案已友好化）。用于问答与设置页测试。
    usage_out：可选字典，传入时回填上游返回的 usage（prompt_tokens / completion_tokens / total_tokens），
    未返回 usage 时不写入（供概览「成本与用量」统计）。
    """
    url = f"{base_url.rstrip('/')}/chat/completions"
    last_err = ""
    for attempt in range(max_retries + 1):
        try:
            resp = httpx.post(
                url,
                headers=_headers(api_key, {"Content-Type": "application/json"}),
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": temperature,
                },
                timeout=timeout,
            )
        except Exception as e:  # noqa: BLE001
            last_err = f"网络请求失败：{str(e)[:200]}"
            if attempt < max_retries:
                time.sleep(backoff_base * (2 ** attempt))
                continue
            raise LLMError(last_err) from e

        if resp.status_code == 200:
            try:
                body = resp.json()
                content = str(body["choices"][0]["message"]["content"])
            except Exception as e:  # noqa: BLE001
                raise LLMError(f"解析模型回复失败：{str(e)[:200]}") from e
            if usage_out is not None:
                u = body.get("usage") if isinstance(body, dict) else None
                if isinstance(u, dict):
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                        try:
                            usage_out[key] = int(u.get(key) or 0)
                        except (TypeError, ValueError):
                            pass
            return content

        detail = _extract_error(resp)
        last_err = _friendly(resp.status_code, detail)
        retryable = resp.status_code == 429 or resp.status_code >= 500
        if retryable and attempt < max_retries:
            # 尊重 Retry-After（秒），否则指数退避
            delay = backoff_base * (2 ** attempt)
            ra = resp.headers.get("Retry-After")
            if ra:
                try:
                    delay = max(delay, min(float(ra), 10.0))
                except ValueError:
                    pass
            time.sleep(delay)
            continue
        # 4xx（非 429）不重试，直接失败
        break
    raise LLMError(last_err)


def test_connection(base_url: str, api_key: str, model: str, timeout: float = 20.0) -> tuple[bool, str]:
    """用一句极短对话测试配置是否可用。返回 (成功?, 提示信息)。"""
    from .. import llm as _pkg  # 通过包对象动态调用，兼容测试 patch.object(llm, "chat_complete", ...)

    try:
        reply = _pkg.chat_complete(
            base_url,
            api_key,
            model,
            [{"role": "user", "content": "请只回复两个字：正常"}],
            timeout=timeout,
            temperature=0.0,
            max_retries=1,  # 测试场景快速失败即可
            backoff_base=0.5,
        )
        return True, f"连接成功，模型回复：{reply[:80]}"
    except LLMError as e:
        return False, str(e)
