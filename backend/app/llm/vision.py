"""视觉（多模态）接口连通性测试：验证模型是否接受图片输入。"""
from __future__ import annotations

from .chat import chat_complete
from .common import LLMError

# 一张 64x64 的 PNG（白底 + 黑色方框），用于探测模型是否支持 image_url 输入
_TEST_IMAGE_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAW0lEQVR42u3Y0QkAIAxDwey/tM6gIDRyb4DC"
    "/YVmlRcAAAAAAICPARkQAAAAAAAAwM3pgzkAAAAAAAAAAAAAAAAAAAAAAFAF8JkDAAAAAAB4C5gfAAAAAABAdRvW"
    "J/HCMmWTAAAAAABJRU5ErkJggg=="
)


def test_vision(base_url: str, api_key: str, model: str, timeout: float = 30.0) -> tuple[bool, str]:
    """用 OpenAI 兼容的 chat/completions 发一张图，确认模型能接收图片输入。

    成功返回 (True, 含模型回复的提示)，失败返回 (False, 友好原因)。
    """
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": "请只回复两个字：收到"},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_TEST_IMAGE_B64}"}},
        ],
    }]
    try:
        reply = chat_complete(
            base_url, api_key, model, messages,
            timeout=min(max(float(timeout or 30.0), 5.0), 60.0),
            temperature=0.0, max_retries=1,
        )
    except LLMError as e:
        return False, str(e)
    text = (reply or "").strip().replace("\n", " ")
    if not text:
        return False, "接口返回为空，模型可能未正常响应图片输入"
    return True, f"模型可接收图片输入（测试回复：{text[:40]}）"
