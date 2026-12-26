"""统一切块入口：split / split_detailed（内置或规则插件）与 split_detailed_custom（用户代码）。"""
from __future__ import annotations

from .. import chunking
from .locate import _detailed_blocks, _locate_blocks, _remap_page_spans
from .registry import _resolve_chunker
from .sandbox import run_custom_split


def split(
    text: str,
    chunk_size: int,
    overlap: int,
    cfg: dict,
    chunker_id: str | None = None,
    filename: str = "",
) -> tuple[list[str], str]:
    """统一切块入口：返回 (blocks, 实际使用的切块器 id)。

    chunker_id 为空或 "auto" 时按文件名后缀自动选择。
    """
    cid, blocks = _resolve_chunker(text, chunk_size, overlap, cfg, chunker_id, filename)
    return blocks, cid


def split_detailed(
    text: str,
    chunk_size: int,
    overlap: int,
    cfg: dict,
    chunker_id: str | None = None,
    filename: str = "",
    page_spans: list[dict] | None = None,
    remove_blank_lines: bool = False,
) -> tuple[list[dict], str]:
    """切块并返回带位置元数据的块列表。

    每块：{content, char_start, char_end, page, heading_path}
    供入库存储与前端定位使用；老逻辑仍走 split()。
    remove_blank_lines=True 时先对全文净化空行再切块，使位置映射保持一致。
    """
    if remove_blank_lines:
        text, mapping = chunking.strip_blank_lines_with_map(text)
        if page_spans:
            page_spans = _remap_page_spans(page_spans, mapping, len(text))
    cid, blocks = _resolve_chunker(text, chunk_size, overlap, cfg, chunker_id, filename)
    locs = _locate_blocks(text, blocks, cid)
    out = _detailed_blocks(blocks, locs, page_spans)
    return out, cid


def split_detailed_custom(
    code: str, text: str, chunk_size: int, overlap: int,
    filename: str = "", page_spans: list[dict] | None = None,
    remove_blank_lines: bool = False,
) -> tuple[list[dict], str, str]:
    """用用户代码切块并返回带位置元数据的块。

    返回 (detailed, used_id, warning)。
    used_id 形如 'custom:<method_id>' 由调用方回填；这里返回 'custom'。
    若代码执行失败或无有效块，warning 非空，detailed 为空——由调用方回退默认切块器。
    """
    if remove_blank_lines:
        text, mapping = chunking.strip_blank_lines_with_map(text)
        if page_spans:
            page_spans = _remap_page_spans(page_spans, mapping, len(text))
    res = run_custom_split(code, text, chunk_size, overlap)
    blocks = [b.strip() for b in res["chunks"] if b and b.strip()]
    if res["error"]:
        return [], "custom", "自定义切块代码执行失败：" + res["error"].strip().splitlines()[-1]
    if not blocks:
        return [], "custom", "自定义切块未产生有效内容块"
    locs = _locate_blocks(text, blocks, "custom")
    out = _detailed_blocks(blocks, locs, page_spans)
    return out, "custom", ""
