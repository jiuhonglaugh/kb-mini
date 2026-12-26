"""轻量 Markdown -> HTML 渲染（零依赖、先转义防 XSS）。

只覆盖常见语法：标题、粗体/斜体、行内代码、代码块、无序/有序列表、
引用、表格、水平线、链接。目标是把 md 文档渲染得"看着方便"，不是完整 CommonMark。
"""
from __future__ import annotations

import html
import re

from .inline import _inline
from .render import render_markdown

__all__ = ["_inline", "render_markdown", "html", "re"]
