"""内置切块算法与内置注册表（通用字符 / 段落 / Markdown 章节）。"""
from __future__ import annotations

import re

from .. import chunking

_HEAD_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """通用字符切块：按字符窗口，优先在换行/句号处断开。"""
    return chunking.split_text(text, chunk_size, overlap)


def split_paragraph(text: str, chunk_size: int, overlap: int) -> list[str]:
    """段落切块：按空行聚合段落；超长段落再退回字符切块。

    适合 PDF / DOCX 解析后带段结构的文本，尽量不切断一个完整段落。
    """
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []
    cs = max(50, chunk_size)
    ov = max(0, min(overlap, cs // 2))
    paras = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    if not paras:
        return chunking.split_text(text, cs, ov)

    chunks: list[str] = []
    buf = ""
    for p in paras:
        if len(p) > cs:
            if buf:
                chunks.append(buf)
                buf = ""
            chunks.extend(chunking.split_text(p, cs, ov))
            continue
        cand = p if not buf else buf + "\n\n" + p
        if len(cand) <= cs:
            buf = cand
        else:
            chunks.append(buf)
            buf = (buf[-ov:].lstrip() + "\n\n" + p) if ov else p
    if buf:
        chunks.append(buf)
    return chunks


def _md_sections(text: str) -> list[dict]:
    """把 Markdown 解析成若干章节：每节带标题路径（面包屑）与正文行。"""
    lines = text.replace("\r\n", "\n").split("\n")
    sections: list[dict] = []
    titles: list[tuple[int, str]] = []
    cur: dict = {"titles": [], "lines": []}
    fence = None
    for line in lines:
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            mark = s[:3]
            fence = None if fence == mark else mark
            cur["lines"].append(line)
            continue
        if not fence:
            m = _HEAD_RE.match(line)
            if m:
                if cur["lines"] or cur["titles"]:
                    sections.append(cur)
                level = len(m.group(1))
                title = m.group(2).strip()
                while titles and titles[-1][0] >= level:
                    titles.pop()
                titles.append((level, title))
                cur = {"titles": [t for _, t in titles], "lines": []}
                continue
        cur["lines"].append(line)
    if cur["lines"] or cur["titles"]:
        sections.append(cur)
    return sections


def split_markdown(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Markdown 章节切块：以标题层级为边界，块首带面包屑保留上下文。

    章节过长时，对正文再做字符切块，并给每个子块加上同一面包屑。
    """
    text = text.replace("\r\n", "\n").strip()
    if not text:
        return []
    cs = max(50, chunk_size)
    ov = max(0, min(overlap, cs // 2))
    sections = _md_sections(text)
    if not sections:
        return chunking.split_text(text, cs, ov)

    out: list[str] = []
    for sec in sections:
        body = "\n".join(sec["lines"]).strip()
        crumb = " > ".join(sec["titles"])
        prefix = ("# " + crumb + "\n\n") if crumb else ""
        if not body:
            if crumb:
                out.append("# " + crumb)
            continue
        if len(prefix) + len(body) <= cs:
            out.append(prefix + body)
        else:
            budget = max(40, cs - len(prefix))
            for part in chunking.split_text(body, budget, min(ov, budget // 2)):
                out.append(prefix + part)
    return out


# ---------------- 内置注册表 ----------------
BUILTINS: dict[str, dict] = {
    "text": {
        "id": "text",
        "name": "通用文本切块",
        "description": "按字符窗口切分，优先在换行/句号处断开。适合纯文本、日志、CSV、JSON。",
        "formats": [".txt", ".log", ".csv", ".json", ".jsonl", ".text"],
        "split": split_text,
    },
    "paragraph": {
        "id": "paragraph",
        "name": "段落切块",
        "description": "按空行聚合完整段落，超长段落再细切。适合 PDF / Word 解析文本。",
        "formats": [".pdf", ".docx", ".doc"],
        "split": split_paragraph,
    },
    "markdown": {
        "id": "markdown",
        "name": "标题章节切块",
        "description": "按标题层级切分，每块带标题路径（面包屑）保留上下文。适合 Markdown 与带标题样式的 Word 文档。",
        "formats": [".md", ".markdown", ".mdx", ".docx", ".doc"],
        "split": split_markdown,
    },
}

# 后缀 -> 默认切块器（auto 模式使用）
# docx 解析后带 # 标题标记，与 md 一样走章节切块，保留标题层级与面包屑。
FORMAT_DEFAULT: dict[str, str] = {
    ".md": "markdown", ".markdown": "markdown", ".mdx": "markdown",
    ".pdf": "paragraph", ".docx": "markdown", ".doc": "markdown",
    ".txt": "text", ".log": "text", ".csv": "text", ".json": "text",
    ".jsonl": "text", ".text": "text",
}
