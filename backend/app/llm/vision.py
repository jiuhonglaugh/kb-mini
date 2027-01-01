"""视觉（多模态）接口连通性测试：验证模型是否接受图片输入。"""
from __future__ import annotations

import base64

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


_OCR_PROMPT = (
    "请逐字识别并输出这张图片里的全部文字，保持原有的阅读顺序与自然换行；"
    "如果是代码、配置（YAML/JSON 等）、命令或终端输出，请原样输出并保留原有的缩进、空格与符号，"
    "不要把空格合并或改写格式；表格用 Markdown 表格还原，公式用普通文本近似。"
    "只输出识别到的正文，不要添加任何解释、前缀或总结，不要猜测图片里没有的内容。"
)


def ocr_image_vision(base_url: str, api_key: str, model: str, image_bytes: bytes,
                     timeout: float = 90.0) -> str:
    """远程视觉模型识图：把图片（JPEG/PNG 字节）交给多模态模型，返回识别出的文字。

    失败抛 LLMError（文案已友好化）。用于「OCR 接口 → 远程视觉接口」引擎。
    """
    b64 = base64.b64encode(image_bytes).decode("ascii")
    mime = "image/png" if image_bytes[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
    messages = [{
        "role": "user",
        "content": [
            {"type": "text", "text": _OCR_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
        ],
    }]
    reply = chat_complete(
        base_url, api_key, model, messages,
        timeout=min(max(float(timeout or 90.0), 10.0), 300.0),
        temperature=0.0, max_retries=1,
    )
    return (reply or "").strip()
