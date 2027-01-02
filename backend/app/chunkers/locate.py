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


# ==================== 定位原文时的正文兜底检索 ====================
# 入库时 _locate_blocks 会给每块记下字符区间；但老数据（加列前的迁移行）、
# 文档内容更新过的旧区间、自定义切块拼出来的块，都可能拿不到可用区间。
# 预览「定位原文」时若只有切块正文没有可用区间，就按正文在全文里重新找一遍。

def _squeeze(text: str) -> tuple[str, list[int]]:
    """去掉全部空白后的文本 + 每个保留字符在原文中的下标（比对时忽略换行/空行/空格差异）。"""
    chars: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text or ""):
        if ch.isspace():
            continue
        chars.append(ch)
        index.append(i)
    return "".join(chars), index


def _content_candidates(content: str) -> list[str]:
    """切块正文的候选匹配串：整块 → 去掉生成的首行（面包屑/图片块前缀）→ 首个非空行。

    与 _locate_blocks 的候选思路一致：块首常带切块器生成的面包屑（"# a > b > c"）或
    图片块前缀（"[图N 图片文字 ...]"），不是原文内容，拿整块去原文里找必然失败。
    """
    c = (content or "").strip()
    if not c:
        return []
    out = [c]
    tail = c.split("\n", 1)[1].strip() if "\n" in c else ""
    if tail:
        out.append(tail)
    # 空章节块：内容只有一行面包屑 "# a > b > c"，用最深一段标题去命中原文的标题行（与 _locate_blocks 一致）
    if "\n" not in c and c.startswith("# ") and ">" in c:
        deepest = c[2:].split(">")[-1].strip()
        if deepest:
            out.append(deepest)
    # 首个非空行兜底（可能只有一行的情况）
    first = next((ln.strip() for ln in c.split("\n") if ln.strip()), "")
    if first and len(first) >= 8 and first not in out:
        out.append(first)
    return out


def find_text_span(text: str, content: str, near: int = -1) -> tuple[int, int]:
    """在原文中按切块正文找出它所在的字符区间（全文坐标）；找不到返回 (-1, -1)。

    比对忽略空白差异，因此段落切块拼接重叠时插入的空行、PDF 抽取的换行都不影响命中。
    同一段正文在原文出现多次时，优先取离 near（原字符起点）最近的那一次。
    """
    if not text or not (content or "").strip():
        return -1, -1
    squeezed_text, index = _squeeze(text)
    if not squeezed_text:
        return -1, -1
    for cand in _content_candidates(content):
        want, _ = _squeeze(cand)
        if not want or want not in squeezed_text:
            continue
        positions: list[int] = []
        start = 0
        while True:
            pos = squeezed_text.find(want, start)
            if pos < 0:
                break
            positions.append(pos)
            start = pos + 1
        best = positions[0]
        if near >= 0 and len(positions) > 1:
            best = min(positions, key=lambda p: abs(index[p] - near))
        s = index[best]
        e = index[best + len(want) - 1] + 1
        return s, e
    return -1, -1


def span_matches_content(text: str, start: int, end: int, content: str) -> bool:
    """入库时记录的字符区间是否还和切块正文对得上（文档更新后区间可能整体偏掉）。"""
    if start < 0 or end <= start or end > len(text or ""):
        return False
    if not (content or "").strip():
        return True
    got, _ = _squeeze(text[start:end])
    if not got:
        return False
    for cand in _content_candidates(content):
        want, _ = _squeeze(cand)
        if not want:
            continue
        if got.startswith(want) or want in got:
            return True
        # 区间可能只覆盖候选的一部分（例如正文末尾被分页截断），长片段包含关系也算命中
        if len(got) >= 12 and got in want:
            return True
    return False


def resolve_locate_span(text: str, char_start: int, char_end: int, content: str = "") -> tuple[int, int]:
    """定位原文的最终字符区间（全文坐标）。

    - 入库区间在全文范围内且与切块正文对得上 → 直接用；
    - 缺区间 / 区间越界 / 与正文对不上（老数据、文档已更新）→ 按正文在全文里重新检索；
    - 正文找不到（例如图片块的 OCR 文字原文里没有）→ 图片块沿用入库区间，其余返回 -1（不高亮错位置）。
    """
    text = text or ""
    content = (content or "").strip()
    start, end = -1, -1
    if 0 <= char_start < len(text):
        start = char_start
        end = char_end if start < char_end <= len(text) else len(text)
    if not content or content.startswith("[图"):
        # 图片块的「正文」是 OCR 识别结果，原文里本来就没有，只能用入库区间（指向它所在的正文块）
        return start, end
    if span_matches_content(text, start, end, content):
        return start, end
    found = find_text_span(text, content, near=char_start)
    if found[0] >= 0:
        return found
    return -1, -1
