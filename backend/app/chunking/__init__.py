"""文档解析与切块：纯 CPU 轻量库，支持 PDF / DOCX / Markdown / TXT。"""
from __future__ import annotations

from pathlib import Path

from .clean import strip_blank_lines, strip_blank_lines_with_map
from .parse import (
    _parse_docx,
    _parse_pdf,
    _parse_pdf_with_pages,
    parse_document,
    parse_document_with_pages,
    read_text_smart,
)
from .split import split_text

__all__ = [
    "_parse_docx",
    "_parse_pdf",
    "_parse_pdf_with_pages",
    "parse_document",
    "parse_document_with_pages",
    "read_text_smart",
    "split_text",
    "strip_blank_lines",
    "strip_blank_lines_with_map",
    "Path",
]
