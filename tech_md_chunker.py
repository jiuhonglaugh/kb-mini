# -*- coding: utf-8 -*-
"""技术文档 Markdown 切块器（可直接粘贴到「切块开发页」代码区运行）。

针对部署/使用手册这类标题层级多、代码块与表格密集的 Markdown 优化：
- 按标题层级切章节，每块开头带面包屑（# 一级 > 二级 > 三级）保留上下文；
- 代码块（``` / ~~~）与表格作为「不可分割单元」，尽量不切断；
- 章节过长时，按段落/单元聚合切分，超长单元再按字符窗口滑动（带 overlap）；
- 只依赖 re 与基础内置函数，兼容切块开发页的受限沙箱。

用法：整段复制到切块开发页代码区，或导出 CHUNKER 字典亦可。
"""
import re

_HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


def _window(text, size, overlap):
    """字符窗口切块，优先在换行/句号处断开，块间保留 overlap。"""
    size = max(20, int(size))
    overlap = max(0, min(int(overlap), size // 2))
    out, start, n = [], 0, len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            cut = text.rfind("\n", start + size // 2, end)
            if cut < 0:
                cut = text.rfind("。", start + size // 2, end)
            if cut < 0:
                cut = text.rfind(". ", start + size // 2, end)
            if cut >= 0:
                end = cut + 1
        seg = text[start:end]
        if seg.strip():
            out.append(seg)
        if end >= n:
            break
        start = max(start + 1, end - overlap)
    return out


def _sections(text):
    """解析为章节列表：每节 = {titles:[面包屑], lines:[正文行]}。"""
    sections, stack, cur_titles, cur_lines, fence = [], [], [], [], None

    def flush():
        if cur_lines:
            sections.append({"titles": list(cur_titles), "lines": list(cur_lines)})

    for line in text.split("\n"):
        fm = _FENCE.match(line)
        if fm:
            mark = fm.group(1)[:3]
            fence = None if fence == mark else mark
            cur_lines.append(line)
            continue
        if fence is None:
            hm = _HEAD.match(line)
            if hm:
                flush()
                lvl = len(hm.group(1))
                title = hm.group(2).strip().rstrip("#").strip()
                while stack and stack[-1][0] >= lvl:
                    stack.pop()
                stack.append((lvl, title))
                cur_titles = [t for _, t in stack]
                cur_lines = []
                continue
        cur_lines.append(line)
    flush()
    return sections


def _units(lines):
    """把正文行聚合成不可分割单元：代码块 / 表格 / 段落。"""
    units, i, n = [], 0, len(lines)
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        fm = _FENCE.match(line)
        if fm:
            mark = fm.group(1)[:3]
            block = [line]
            i += 1
            while i < n:
                block.append(lines[i])
                closed = lines[i].strip().startswith(mark)
                i += 1
                if closed:
                    break
            units.append("\n".join(block))
            continue
        if line.strip().startswith("|"):
            block = []
            while i < n and lines[i].strip().startswith("|"):
                block.append(lines[i])
                i += 1
            units.append("\n".join(block))
            continue
        block = []
        while (i < n and lines[i].strip()
               and not _FENCE.match(lines[i])
               and not lines[i].strip().startswith("|")):
            block.append(lines[i])
            i += 1
        if block:
            units.append("\n".join(block))
    return units


def _pack(units, prefix, budget, overlap):
    """把单元装进带面包屑前缀的块，超长单元再退回字符窗口。"""
    out, buf = [], ""
    for u in units:
        cand = u if not buf else buf + "\n\n" + u
        if len(prefix) + len(cand) <= budget:
            buf = cand
            continue
        if buf:
            out.append(prefix + buf)
            buf = ""
        if len(prefix) + len(u) <= budget:
            buf = u
        else:
            for part in _window(u, max(20, budget - len(prefix)), overlap):
                out.append(prefix + part)
    if buf:
        out.append(prefix + buf)
    return out


def split(text, chunk_size, overlap):
    text = (text or "").replace("\r\n", "\n").strip()
    if not text:
        return []
    cs = max(100, int(chunk_size or 1000))
    ov = max(0, min(int(overlap or 0), cs // 4))

    sections = _sections(text)
    if not sections:
        return _window(text, cs, ov)

    out = []
    for sec in sections:
        crumb = " > ".join(sec["titles"])
        prefix = ("# " + crumb + "\n\n") if crumb else ""
        body = "\n".join(sec["lines"]).strip()
        if not body:
            if crumb:
                out.append("# " + crumb)
            continue
        if len(prefix) + len(body) <= cs:
            out.append(prefix + body)
            continue
        out.extend(_pack(_units(sec["lines"]), prefix, cs, ov))
    return out


CHUNKER = {
    "id": "tech_md",
    "name": "技术文档 Markdown 切块",
    "description": "按标题章节切分，代码块/表格不切断，块首带面包屑。适合部署手册、使用文档。",
    "formats": [".md", ".markdown", ".mdx"],
    "split": split,
}
