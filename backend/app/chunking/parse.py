"""文档解析：智能编码文本读取、PDF 页码范围与 DOCX 标题层级保留。"""
from __future__ import annotations

from pathlib import Path


def read_text_smart(path: Path) -> str:
    """智能读取文本，按优先级尝试多种编码，避免中文 txt 乱码。

    中文网络文本常见 GBK/GB18030，直接按 UTF-8 + ignore 读会得到乱码。
    策略：BOM 优先识别，再按 utf-8-sig -> gb18030 -> big5 严格解码，
    取第一个能完整解码的；都不行才用 GB18030 替换模式兜底（覆盖面最广）。
    """
    raw = path.read_bytes()
    if not raw:
        return ""

    # BOM 识别
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")

    for enc in ("utf-8-sig", "gb18030", "big5"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("gb18030", errors="replace")


def parse_document(path: str, doc_id: int | None = None) -> str:
    text, _ = parse_document_with_pages(path, doc_id)
    return text


def parse_document_with_pages(path: str, doc_id: int | None = None) -> tuple[str, list[dict]]:
    """解析文档，返回 (全文, 每页字符范围)。

    每页范围形如 {"page": 1, "start": 0, "end": 123}（end 不含）。
    非 PDF 只有一个虚拟页 page=0，表示无分页概念。
    doc_id：仅 docx 用，给了就把内嵌图片写成指向该文档图片接口的 Markdown 图片
    （预览端据此显示原图）；不给则退化成 [图片N] 文字占位。
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".pdf":
        return _parse_pdf_with_pages(p)
    if suffix == ".docx":
        return _parse_docx(p, doc_id), []
    if suffix == ".doc":
        # 只有实际是 docx 包（PK 头，常见于另存/改名）才按 docx 解析；
        # 旧版二进制 .doc 没有可用解析器，给明确报错而不是当文本读出一堆乱码。
        with open(p, "rb") as fh:
            is_docx_pkg = fh.read(4) == b"PK\x03\x04"
        if not is_docx_pkg:
            raise ValueError("不支持旧版 Word（.doc）格式，请用 Word / WPS 另存为 .docx 后再上传")
        return _parse_docx(p, doc_id), []
    if suffix in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"):
        # 图片没有文本层：返回空文本，由入库 OCR（app.ocr.ingest）识别
        return "", []
    # 文本类（含 md/txt/csv/json/log）统一走智能编码探测
    return read_text_smart(p), []


def _parse_pdf_with_pages(p: Path) -> tuple[str, list[dict]]:
    from pypdf import PdfReader

    reader = PdfReader(str(p))
    parts: list[str] = []
    pages: list[dict] = []
    pos = 0
    for idx, page in enumerate(reader.pages):
        try:
            t = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            t = ""
        pages.append({"page": idx + 1, "start": pos, "end": pos + len(t)})
        parts.append(t)
        pos += len(t) + 1  # +1 对应 join 的 "\n"
    return "\n".join(parts), pages


def _parse_pdf(p: Path) -> str:
    return _parse_pdf_with_pages(p)[0]


def _parse_docx(p: Path, doc_id: int | None = None) -> str:
    """解析 Word 文档，保留标题层级，内嵌图片按原位置标成 Markdown 图片。

    把 Word 的标题样式（Heading 1-9 / 标题 1-9 / Title）转成 Markdown 风格的
    ``#`` 标题行，正文段落原样保留。这样后续可直接复用 markdown 章节切块器，
    实现按标题层级切块、生成 heading_path 面包屑，并让检索/定位带上章节上下文。
    中英文样式名（如 "Heading 2" / "标题 2"）都能识别。

    段落里的内嵌图片（截图、示意图）会输出成 ``![图N](/api/documents/{doc_id}/assets/xxx.png)``，
    原文预览按此显示原图；入库切块时再由 app.ocr.ingest 把图片换成图内文字。
    装饰性小图（图标等）在 docx_media 里被过滤掉。
    """
    import re
    from docx import Document

    from .docx_media import paragraph_images

    doc = Document(str(p))
    asset_base = f"/api/documents/{doc_id}/assets/" if doc_id else ""
    lines: list[str] = []
    in_fence = False
    img_no = 0

    def _emit_images(entries: list[dict]) -> None:
        nonlocal in_fence, img_no
        for entry in entries:
            img_no += 1
            if in_fence:
                lines.append("```")
                in_fence = False
            if asset_base:
                lines.append(f"![图{img_no}]({asset_base}{entry['name']})")
            else:
                lines.append(f"[图片{img_no}]")

    for par in doc.paragraphs:
        text = par.text.strip()
        images = paragraph_images(par, doc)
        if text:
            name = ((par.style.name if par.style else "") or "").strip()
            name_l = name.lower()
            # 代码样式段落用围栏包裹：避免代码里的 "# 注释" 被误判成标题，
            # 同时让前端 markdown 渲染显示为代码块。
            is_code = ("code" in name_l or "preformat" in name_l or "代码" in name or "源码" in name)
            m = re.match(r"(?i)^heading\s*([1-9])$", name) or re.match(r"^标题\s*([1-9])$", name)
            if m:
                if in_fence:
                    lines.append("```"); in_fence = False
                level = int(m.group(1))
                lines.append("#" * level + " " + text)
            elif name_l in ("title", "标题"):
                if in_fence:
                    lines.append("```"); in_fence = False
                lines.append("# " + text)
            elif is_code:
                if not in_fence:
                    lines.append("```")
                    in_fence = True
                lines.append(text)
            else:
                if in_fence:
                    lines.append("```"); in_fence = False
                lines.append(text)  # 正文原样保留（已 strip 首尾空白）
        _emit_images(images)
    if in_fence:
        lines.append("```")
    return "\n".join(lines)
