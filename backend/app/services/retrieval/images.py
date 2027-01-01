"""图片块召回还原（small-to-big）：检索命中的是图内文字子块，返回时尽量还原整张图的文字。

图片块在入库时按行切成每段不超过 chunk_size 的小块、共用 ``img_key``（见 app.ocr.ingest.apply_docx_images）。
检索与重排都在小块上打分（粒度细、向量不被整图稀释），最终返回给模型前再由这里按 (doc_id, img_key)
取回同一张图的全部段，拼成整图文字：
- 整图文字（含 ``[图N 图片文字]`` 前缀）不超过 ``settings.img_return_max_chars`` → 整段返回，图保持完整；
- 超过预算 → 保留命中那一小块原文，并追加说明（图号、总段数、总字数、怎么取全图）；
- 同一张图命中多段时只保留排名最靠前的一条，其余去重（避免一张大图占满 top_k）。
"""
from __future__ import annotations

import re

from ...config import settings
from ...database import get_db

# 图片块块首前缀：[图1 图片文字] / [图1 图片文字 2/3]
_PARTS_RE = re.compile(r"^\[(图\d+) 图片文字(?: (\d+)/(\d+))?\]\s*")


def _strip_prefix(content: str) -> tuple[str, str, int, int]:
    """拆图片块前缀，返回 (图号, 正文, 第几段, 总段数)；非图片块前缀返回 ("", 原文, 0, 0)。"""
    m = _PARTS_RE.match(content or "")
    if not m:
        return "", content or "", 0, 0
    return m.group(1), (content or "")[m.end():], int(m.group(2) or 1), int(m.group(3) or 1)


def expand_image_items(user_id: int, items: list[dict]) -> list[dict]:
    """把命中的图片子块还原成整图文字并按图去重；非图片块原样返回。"""
    if not items:
        return items
    try:
        budget = int(getattr(settings, "img_return_max_chars", 2000) or 2000)
    except (TypeError, ValueError):
        budget = 2000
    budget = max(200, budget)

    out: list[dict] = []
    seen: set[tuple[int, str]] = set()
    cache: dict[tuple[int, str], tuple[str, str, int]] = {}  # (doc_id, img_key) -> (图号, 整图正文, 段数)
    for it in items:
        key = str(it.get("img_key") or "")
        if not key:
            out.append(it)
            continue
        doc_id = int(it.get("doc_id") or 0)
        k = (doc_id, key)
        if k in seen:  # 同一张图的其它段已由排名靠前的那条代表
            continue
        seen.add(k)
        if k not in cache:
            with get_db() as conn:
                rows = conn.execute(
                    "SELECT content FROM chunks WHERE doc_id=? AND user_id=? AND img_key=? "
                    "ORDER BY chunk_index",
                    (doc_id, user_id, key),
                ).fetchall()
            alt = ""
            bodies: list[str] = []
            for r in rows:
                a, body, _i, _n = _strip_prefix(str(r["content"] or ""))
                if a and not alt:
                    alt = a
                bodies.append(body)
            cache[k] = (alt or "图", "\n".join(bodies).strip(), len(rows))
        alt, body, parts = cache[k]
        header = f"[{alt} 图片文字] "
        cur = str(it.get("content") or "")
        item = dict(it)
        if body and len(header) + len(body) <= budget:
            # 整图文字放得下：整段返回，保持图片完整
            item["content"] = header + body
        elif not body:
            item["content"] = cur  # 取不到同组切块（异常兜底）：保持命中片段原样
        else:
            # 超预算：返回命中的那一段 + 说明（告诉调用方这张图还有多少内容、怎么拿全）
            _a, _b, idx, total = _strip_prefix(cur)
            which = f"第 {idx}/{total or parts} 段" if idx else f"共 {parts} 段"
            item["content"] = (
                f"{cur}\n…（{alt} 图片文字 {which}、整图约 {len(body)} 字，超出单次返回上限 {budget} 字，"
                "未整图展开；可换更具体的检索词或用 get_chunks 查看完整内容）"
            )
        out.append(item)
    return out
