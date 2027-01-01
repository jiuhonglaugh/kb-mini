"""Markdown 行内元素渲染（输入必须是已转义文本）。"""
from __future__ import annotations

import html
import re


def _inline(s: str) -> str:
    """行内元素：输入必须是已转义文本。"""
    # 行内代码（先占位，避免内部符号被后续规则处理）
    codes: list[str] = []

    def _code(m):
        codes.append(f"<code>{m.group(1)}</code>")
        return f"\x00CODE{len(codes)-1}\x00"

    s = re.sub(r"`([^`]+)`", _code, s)
    # 图片 ![alt](url) —— 必须排在链接之前，否则 "![](...)" 里的 "[...](...)" 会被当成链接。
    # url 只允许 http/https/站内路径，防 javascript: / data: 之类的注入。
    def _image(m):
        alt, url = m.group(1), m.group(2).strip()
        if not re.match(r"^(https?://|/|\./|\.\./)", url):
            return alt
        safe_url = html.escape(url, quote=True)
        safe_alt = html.escape(alt, quote=True)
        return f'<img class="md-img" src="{safe_url}" alt="{safe_alt}" loading="lazy">'

    s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", _image, s)
    # 链接 [text](url) —— url 只允许 http/https/相对路径，防 javascript:
    def _link(m):
        text, url = m.group(1), m.group(2).strip()
        if not re.match(r"^(https?://|/|#|\./|\.\./)", url):
            url = "#"
        return f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener">{text}</a>'

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link, s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"~~([^~]+)~~", r"<del>\1</del>", s)
    for i, c in enumerate(codes):
        s = s.replace(f"\x00CODE{i}\x00", c)
    return s
