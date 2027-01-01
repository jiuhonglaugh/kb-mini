"""入库 OCR：扫描页判定 → 页面渲染 → 识别（本地引擎 / 远程视觉）→ 回填页文本。

设计要点：
- 只有「已配置并启用 OCR 接口」的库才会触发（团队库优先团队默认 OCR 接口，其次个人默认）；
  没有配置时保持原有行为：不消耗 CPU、不调用外部接口。
- 只识别「文本层为空 / 过短」的 PDF 页，有文本层的页原样保留，页码定位沿用既有 page_spans 机制；
  「封面是文字、正文是扫描」这类混合 PDF 只会对扫描页做 OCR。
- 单文档 OCR 页数有上限（MAX_OCR_PAGES），超出部分跳过并在提示里说明，避免误传几百页扫描书
  触发长时间批量识别（每页在 N100 上约 1~4 秒）。
- 图片文件（png / jpg / jpeg / webp / bmp / tif / tiff）整图识别，作为 1 页文档入库。
- 任何失败都不终止入库：识别失败的页保留原文（通常为空），并在提示里给出原因。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..database import get_db
from .. import profiles
from . import infer, render
from .catalog import get_model

# 图片后缀（与 app.services.common._SUFFIX_TYPE 的 image 类型一致）
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}

# 单篇文档最多 OCR 的页数；超出部分跳过
MAX_OCR_PAGES = 50
# 一页去掉空白后少于这么多字符，就认为它没有可用的文本层（视为扫描页 / 图片页）
MIN_TEXT_CHARS = 12

_WS_RE = re.compile(r"\s+")


def _clean_len(s: str) -> int:
    return len(_WS_RE.sub("", s or ""))


def resolve_profile(user_id: int, kb: dict):
    """解析该知识库入库时该用的 OCR 接口：团队库优先团队默认，其次个人默认/任意启用项。

    返回 sqlite3.Row（含真实密钥）或 None（未配置 / 停用）。
    """
    row = None
    tid = int(kb.get("team_id") or 0)
    if tid:
        row = profiles.resolve_team_profile(tid, profiles.KIND_OCR)
    if row is None:
        row = profiles.default_profile(user_id, profiles.KIND_OCR)
    if row is None:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM ocr_profiles WHERE scope='user' AND user_id=? AND enabled=1 "
                "ORDER BY is_default DESC, id LIMIT 1",
                (user_id,),
            ).fetchone()
    if row is None or not row["enabled"]:
        return None
    return row


def _engine_label(row) -> str:
    if (row["engine"] or "local") == "vision":
        return "远程视觉"
    m = get_model(row["model_id"] or "")
    return m["name"] if m else (row["model_id"] or "本地引擎")


def _engine_ready(row) -> tuple[bool, str]:
    """引擎是否可用，返回 (ok, 不可用原因)。"""
    engine = str(row["engine"] or "local").strip().lower()
    if engine == "vision":
        if not str(row["base_url"] or "").strip() or not str(row["model"] or "").strip():
            return False, "远程视觉接口未填写接口地址或模型名称"
        return True, ""
    ok, msg = infer.check_local_model(str(row["model_id"] or ""))
    return ok, msg


def _parse_options(row) -> dict:
    raw = row["options"] if "options" in row.keys() else "{}"
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except Exception:  # noqa: BLE001
            raw = {}
    return raw if isinstance(raw, dict) else {}


def _recognize(img, row) -> tuple[str, str]:
    """识别单张图（PIL.Image），返回 (文本, note)。失败抛异常。"""
    engine = str(row["engine"] or "local").strip().lower()
    if engine == "vision":
        from .. import llm

        data = render.to_jpeg_bytes(img)
        txt = llm.ocr_image_vision(
            row["base_url"], row["api_key"], row["model"], data,
            timeout=float(row["timeout"] or 90.0),
        )
        return (txt or "").strip(), ""
    txt, note = infer.recognize(img, str(row["model_id"] or ""), _parse_options(row))
    return (txt or "").strip(), note


def _short_err(e: Exception) -> str:
    lines = [ln.strip() for ln in str(e).splitlines() if ln.strip()]
    return (lines[-1] if lines else type(e).__name__)[:160]


def _apply_image(file_path: str, row) -> tuple[str, list[dict], str]:
    """整图 OCR：返回 (文本, page_spans, note)。"""
    ok, err = _engine_ready(row)
    if not ok:
        raise ValueError(f"图片文档需要 OCR：{err}")
    try:
        img = render.open_image(file_path)
    except render.OcrUnavailable as e:
        raise ValueError(str(e)) from e
    try:
        txt, note = _recognize(img, row)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"OCR 识别失败：{_short_err(e)}") from e
    if not txt:
        raise ValueError("图片中未识别到文字")
    spans = [{"page": 1, "start": 0, "end": len(txt)}]
    parts = [f"OCR 识别图片（{_engine_label(row)}）"]
    if note:
        parts.append(note)
    return txt, spans, "；".join(parts)


def _apply_pdf(file_path: str, text: str, page_spans: list[dict], row) -> tuple[str, list[dict], str]:
    """PDF：只对无文本层的页做 OCR，其余页保持原文本层。"""
    pages = [sp for sp in (page_spans or []) if isinstance(sp, dict)]
    if not pages:
        return text, page_spans, ""
    targets: list[int] = []
    for sp in pages:
        seg = text[int(sp.get("start") or 0):int(sp.get("end") or 0)]
        if _clean_len(seg) < MIN_TEXT_CHARS:
            targets.append(int(sp.get("page") or 0))
    if not targets:
        return text, page_spans, ""
    ok, err = _engine_ready(row)
    if not ok:
        return text, page_spans, f"检测到 {len(targets)} 页无文本层，OCR 未执行：{err}"

    skipped = 0
    if len(targets) > MAX_OCR_PAGES:
        skipped = len(targets) - MAX_OCR_PAGES
        targets = targets[:MAX_OCR_PAGES]

    opts = _parse_options(row)
    try:
        dpi = int(opts.get("dpi") or render.DEFAULT_PAGE_DPI)
    except (TypeError, ValueError):
        dpi = render.DEFAULT_PAGE_DPI
    results: dict[int, str] = {}
    failed = 0
    first_err = ""
    notes: list[str] = []
    for pno in targets:
        try:
            img = render.render_pdf_page(file_path, pno, dpi=dpi)
        except Exception as e:  # noqa: BLE001
            failed += 1
            first_err = first_err or _short_err(e)
            continue
        try:
            txt, note = _recognize(img, row)
        except Exception as e:  # noqa: BLE001
            failed += 1
            first_err = first_err or _short_err(e)
            continue
        finally:
            try:
                img.close()
            except Exception:  # noqa: BLE001
                pass
        if note and note not in notes:
            notes.append(note)
        if txt:
            results[pno] = txt

    if not results:
        if failed:
            return text, page_spans, f"OCR 识别失败（{failed} 页）：{first_err}"
        # 全是没有内容的空白页：不算错误，也不改文本
        return text, page_spans, ""

    # 回填：命中的页换成 OCR 文本，其余页保留原文本层，重算字符区间
    parts: list[str] = []
    spans: list[dict] = []
    pos = 0
    for sp in pages:
        pno = int(sp.get("page") or 0)
        seg = results.get(pno, text[int(sp.get("start") or 0):int(sp.get("end") or 0)])
        spans.append({"page": pno, "start": pos, "end": pos + len(seg)})
        parts.append(seg)
        pos += len(seg) + 1

    msg = [f"OCR 识别 {len(results)} 页（{_engine_label(row)}）"]
    if skipped:
        msg.append(f"超出单文档 OCR 上限 {MAX_OCR_PAGES} 页，其余 {skipped} 页已跳过")
    if failed:
        msg.append(f"{failed} 页识别失败")
    msg.extend(notes)
    return "\n".join(parts), spans, "；".join(msg)


# docx 解析出的内嵌图片 Markdown（见 app.chunking.parse._parse_docx）；group1=图号标签（图N），group2=资源名
_DOCX_IMG_RE = re.compile(r"!\[([^\]]*)\]\(/api/documents/\d+/assets/([^)/]+)\)")
# 单文档最多识别的内嵌图片数，超出只留占位
MAX_OCR_IMAGES = 30
# 图片文字独立成块：单块上限（长图按行边界拆块）与下限（短图整张一块不拆）
IMG_CHUNK_MAX = 800
IMG_CHUNK_MIN = 200


def _image_chunk_limit(chunk_size) -> int:
    """图片文字单块上限：跟随知识库 chunk_size，夹在 [IMG_CHUNK_MIN, IMG_CHUNK_MAX]。"""
    try:
        cs = int(chunk_size or 500)
    except (TypeError, ValueError):
        cs = 500
    return max(IMG_CHUNK_MIN, min(cs, IMG_CHUNK_MAX))


def _split_image_text(text: str, limit: int) -> list[str]:
    """把一张图的识别文字切成每段不超过 limit 字的若干段：优先按行边界，超长单行才硬切。"""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    parts: list[str] = []
    buf: list[str] = []
    size = 0

    def _flush() -> None:
        nonlocal buf, size
        if buf:
            parts.append("\n".join(buf))
            buf, size = [], 0

    for raw in text.split("\n"):
        line = raw.rstrip()
        if not line:
            if buf:
                buf.append("")
                size += 1
            continue
        if len(line) > limit:  # 单行就超限：先收尾已有缓冲，再把这行按长度硬切
            _flush()
            parts.extend(line[i:i + limit] for i in range(0, len(line), limit))
            continue
        add = len(line) + (1 if buf else 0)
        if buf and size + add > limit:
            _flush()
            add = len(line)
        buf.append(line)
        size += add
    _flush()
    return [p for p in parts if p.strip()]


def apply_docx_images(user_id: int, kb: dict, file_path: str,
                      detailed: list[dict], chunk_size: int = 500) -> tuple[list[dict], str]:
    """docx 内嵌图片 → 独立的「图片块」，返回 (新的切块列表, 提示)。

    图片不再和正文混在同一块里：
    - 正文块里的 Markdown 图片占位换成 ``[图N]``（只留位置标记，图内文字不写进正文块）；
    - 每张图识别出的文字按行边界切成每段不超过 chunk_size（夹在 200~800 字）的若干块，
      排在占位所在正文块之后，块首带 ``[图N 图片文字]`` / ``[图N 图片文字 i/m]`` 前缀；
    - 图片块带 ``img_key``（图片资源名），同一张图的多段共用，供召回时还原整图文字
      （见 app.services.retrieval.images.expand_image_items）；
    - 未配置 OCR 接口、引擎不可用、识别失败或超上限：占位只留 ``[图N]``，不产出图片块。
    """
    names: list[str] = []
    alts: dict[str, str] = {}
    for d in detailed:
        for m in _DOCX_IMG_RE.finditer(d.get("content") or ""):
            name = m.group(2)
            if name not in names:
                names.append(name)
                alts[name] = (m.group(1) or "").strip() or f"图{len(names)}"
    if not names:
        return detailed, ""

    def _label(m) -> str:
        return "[" + ((m.group(1) or "").strip() or "图") + "]"

    def _mark_only(msg: str) -> tuple[list[dict], str]:
        """未识别：占位换成 [图N]，不产出图片块。"""
        out = []
        for d in detailed:
            nd = dict(d)
            nd["content"] = _DOCX_IMG_RE.sub(_label, d.get("content") or "")
            out.append(nd)
        return out, msg

    row = resolve_profile(user_id, kb)
    if row is None:
        return _mark_only(f"含 {len(names)} 张内嵌图片，未配置 OCR 接口，图内文字未识别")
    ready, err = _engine_ready(row)
    if not ready:
        return _mark_only(f"含 {len(names)} 张内嵌图片，OCR 未执行：{err}")

    from ..chunking.docx_media import images_map

    try:
        imgs = images_map(file_path)
    except Exception:  # noqa: BLE001
        imgs = {}
    texts: dict[str, str] = {}
    failed = 0
    first_err = ""
    skipped = 0
    notes: list[str] = []
    for idx, name in enumerate(names):
        if idx >= MAX_OCR_IMAGES:
            skipped += 1
            continue
        entry = imgs.get(name)
        if not entry or not entry.get("ocr"):
            continue
        try:
            img = render.open_image_bytes(entry["blob"])
        except Exception as e:  # noqa: BLE001
            failed += 1
            first_err = first_err or _short_err(e)
            continue
        try:
            txt, note = _recognize(img, row)
        except Exception as e:  # noqa: BLE001
            failed += 1
            first_err = first_err or _short_err(e)
            continue
        finally:
            try:
                img.close()
            except Exception:  # noqa: BLE001
                pass
        if note and note not in notes:
            notes.append(note)
        if txt:
            texts[name] = txt

    got = len(texts)
    if not got and not failed and not skipped:
        return _mark_only("")

    limit = _image_chunk_limit(chunk_size)
    # 每张图（按资源名）切成若干图片块，块首带图号前缀
    blocks: dict[str, list[str]] = {}
    for name, txt in texts.items():
        alt = alts.get(name) or "图"
        parts = _split_image_text(txt, limit)
        total = len(parts)
        blocks[name] = [
            f"[{alt} 图片文字] {p}" if total == 1 else f"[{alt} 图片文字 {i + 1}/{total}] {p}"
            for i, p in enumerate(parts)
        ]

    out: list[dict] = []
    emitted: set[str] = set()
    for d in detailed:
        content = d.get("content") or ""
        found: list[str] = []
        for m in _DOCX_IMG_RE.finditer(content):
            if m.group(2) not in found:
                found.append(m.group(2))
        nd = dict(d)
        nd.pop("img_key", None)
        nd["content"] = _DOCX_IMG_RE.sub(_label, content)
        out.append(nd)
        # 图片块紧随占位所在正文块之后（同块多图按出现顺序）；定位信息沿用该正文块
        for name in found:
            if name in emitted or name not in blocks:
                continue
            emitted.add(name)
            for piece in blocks[name]:
                out.append({
                    "content": piece,
                    "char_start": d.get("char_start", -1),
                    "char_end": d.get("char_end", -1),
                    "page": d.get("page", 0),
                    "heading_path": d.get("heading_path", "") or "",
                    "img_key": name,
                })

    img_blocks = sum(len(v) for v in blocks.values())
    msg = [f"内嵌图片识别 {got} 张（{_engine_label(row)}），图内文字独立成块 {img_blocks} 块"]
    if skipped:
        msg.append(f"超出单文档上限 {MAX_OCR_IMAGES} 张，其余 {skipped} 张已跳过")
    if failed:
        msg.append(f"{failed} 张识别失败" + (f"：{first_err}" if first_err else ""))
    msg.extend(notes)
    return out, "；".join(msg)


def apply_ocr(user_id: int, kb: dict, file_path: str, ftype: str,
              text: str, page_spans: list[dict]) -> tuple[str, list[dict], str]:
    """对扫描页 / 图片执行 OCR。

    返回 (新全文, 新页范围, 提示文案)。未配置 OCR 接口、非 PDF / 图片、页面都有文本层时
    原样返回（提示为空串）。提示文案由调用方写入文档的警告信息。
    """
    suffix = Path(file_path).suffix.lower()
    is_image = (ftype or "") == "image" or suffix in IMAGE_SUFFIXES
    is_pdf = (ftype or "") == "pdf" or suffix == ".pdf"
    if not is_image and not is_pdf:
        return text, page_spans, ""

    row = resolve_profile(user_id, kb)
    if row is None:
        if is_image:
            raise ValueError("图片文档需要 OCR：请先在「模型接口 → OCR 识别」配置并启用接口")
        return text, page_spans, ""

    if is_image:
        return _apply_image(file_path, row)
    return _apply_pdf(file_path, text or "", page_spans, row)
