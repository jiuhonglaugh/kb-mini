"""切块位置映射：块 → 源文本字符区间与页码，以及详细块结构组装。"""
from __future__ import annotations

import bisect


def _locate_blocks(text: str, blocks: list[str], cid: str) -> list[dict]:
    """把每块映射回源文本的字符区间。

    策略：顺序游标 + 向前子串匹配。切块器可能会对正文加前缀（如 markdown 的
    "# 面包屑")，所以除了整块匹配，还尝试去掉前缀后匹配，逐步放宽到块内的
    前若干字符。找不到时给出 -1（前端据此提示无法定位）。
    """
    locs: list[dict] = []
    cursor = 0
    n = len(text)
    for b in blocks:
        b = b.strip()
        start, end = -1, -1
        if b:
            # 候选：整块 -> 去首行前缀 -> 前 60 字符 -> 首个非空行
            cands = [b]
            if "\n" in b:
                tail = b.split("\n", 1)[1].strip()
                if tail:
                    cands.append(tail)
            cands.append(b[:60])
            first_line = next((ln.strip() for ln in b.split("\n") if ln.strip()), "")
            if first_line:
                cands.append(first_line)
            # markdown/docx 空章节块：内容只有 "# a > b > c" 面包屑，没有正文，
            # 上面候选都匹配不到；追加面包屑最深的标题段(c)去命中原文的 "# ... c" 标题行。
            if cid == "markdown" and "\n" not in b and b.startswith("# "):
                crumb = b[2:].strip()
                deepest = crumb.split(">")[-1].strip()
                if deepest:
                    cands.append(deepest)
            for cand in cands:
                if not cand:
                    continue
                # 在当前游标附近找；找不到再从头找（容忍重叠/乱序插件）
                pos = text.find(cand, cursor)
                if pos < 0:
                    pos = text.find(cand)
                if pos >= 0:
                    start = pos
                    end = min(pos + len(cand), n)
                    break
        locs.append({"char_start": start, "char_end": end, "heading_path": ""})
        if end > 0:
            cursor = max(cursor, end)
    # markdown 补标题路径（块首行 "# a > b"）
    if cid == "markdown":
        for b, loc in zip(blocks, locs):
            head = b.strip().split("\n", 1)[0].strip()
            if head.startswith("# "):
                loc["heading_path"] = head[2:].strip()
    return locs


def _page_of(start: int, char_end: int, page_spans: list[dict]) -> int:
    """按字符区间命中哪一页；落在页边界取起始所在页。"""
    if start < 0 or not page_spans:
        return 0
    for sp in page_spans:
        if sp["start"] <= start < sp["end"]:
            return sp["page"]
    # 落在本页之前（如分页符），归到最近一页
    for sp in page_spans:
        if start < sp["start"]:
            return sp["page"]
    return page_spans[-1]["page"] if page_spans else 0


def _remap_page_spans(page_spans: list[dict], mapping: list[int], new_len: int) -> list[dict]:
    """把原始字符区间映射到净化空行后的区间，保持 PDF 页码定位准确。"""
    def remap(old_pos: int) -> int:
        # mapping 单调递增，二分找第一个 >= old_pos 的新文本位置
        idx = bisect.bisect_left(mapping, old_pos)
        return idx if idx < new_len else new_len
    return [
        {**sp, "start": remap(sp["start"]), "end": remap(sp["end"])}
        for sp in page_spans
    ]


def _detailed_blocks(blocks: list[str], locs: list[dict], page_spans: list[dict] | None) -> list[dict]:
    """把块与位置映射组装为带位置元数据的块列表。"""
    out: list[dict] = []
    for b, loc in zip(blocks, locs):
        out.append({
            "content": b,
            "char_start": loc["char_start"],
            "char_end": loc["char_end"],
            "page": _page_of(loc["char_start"], loc["char_end"], page_spans or []),
            "heading_path": loc.get("heading_path", ""),
        })
    return out
