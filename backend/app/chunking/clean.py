"""文本去空行与位置映射（用于同步修正 PDF page_spans）。"""
from __future__ import annotations


def strip_blank_lines(text: str) -> str:
    """去除文本中的空行：去掉纯空白行，压缩连续空行为单个换行。

    保留非空行的原有内容与顺序，仅清理行首行尾空白行和多余空行，
    用于切块/重建时按需净化块内容，避免块里充斥空行影响检索与展示。
    """
    return strip_blank_lines_with_map(text)[0]


def strip_blank_lines_with_map(text: str) -> tuple[str, list[int]]:
    """去空行并返回新文本，以及"新文本每个字符 -> 原文本下标"的位置映射。

    映射用于同步修正 PDF 的 page_spans，避免净化后页码定位错位。
    """
    if not text:
        return text, []
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    src_lines = text.split("\n")
    # 记录每个源字符的起始下标（split 会去掉 \n，需累加还原）
    line_starts: list[int] = []
    pos = 0
    for line in src_lines:
        line_starts.append(pos)
        pos += len(line) + 1  # +1 为被 split 掉的 \n

    out_chars: list[str] = []
    out_map: list[int] = []  # 新文本下标 i -> 原文本下标 out_map[i]
    blank_run = 0
    for idx, line in enumerate(src_lines):
        if line.strip():
            if out_chars and blank_run:
                # 段落间保留一个空行，映射到上一非空行末
                out_chars.append("\n")
                out_map.append(line_starts[idx] - 1 if line_starts[idx] > 0 else 0)
            start = line_starts[idx]
            stripped = line.strip()
            # strip 会切掉行首空白，映射需按裁剪量偏移
            lead = len(line) - len(line.lstrip())
            for j, ch in enumerate(stripped):
                out_chars.append(ch)
                out_map.append(start + lead + j)
            blank_run = 0
        else:
            blank_run += 1
    # 去掉首尾多余空行
    while out_map and out_chars and out_chars[0] == "\n":
        out_chars.pop(0); out_map.pop(0)
    while out_map and out_chars and out_chars[-1] == "\n":
        out_chars.pop(); out_map.pop()
    return "".join(out_chars), out_map
