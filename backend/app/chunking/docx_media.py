"""docx 内嵌图片：按正文顺序取出，供原文预览展示与入库时识别图内文字。

python-docx 只读段落文本，图片会被丢掉。这里从段落里的绘图节点（``a:blip`` 为新版
DrawingML，``v:imagedata`` 为旧版 VML）找到关系 id，再解析到包内图片部件，读出原始字节。
图片按内容哈希命名，同一个文档里重复使用的同一张图共用一个名字，方便预览端做缓存。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

# 装饰性小图（项目符号、图标）的长宽都小于这个值、且整体不大时不当内容图处理
MIN_SIDE_PX = 24
MAX_ICON_LONG_SIDE_PX = 120

# 能直接交给浏览器 / OCR 的光栅图类型；emf / wmf 等矢量图只保留占位，不参与识别
RASTER_TYPES = {
    "image/png", "image/jpeg", "image/jpg", "image/bmp",
    "image/webp", "image/tiff", "image/gif",
}
_EXT_BY_TYPE = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "image/webp": ".webp",
    "image/tiff": ".tiff",
    "image/x-emf": ".emf",
    "image/x-wmf": ".wmf",
    "image/svg+xml": ".svg",
}

_A_BLIP = "{http://schemas.openxmlformats.org/drawingml/2006/main}blip"
_V_IMAGEDATA = "{urn:schemas-microsoft-com:vml}imagedata"
_R_EMBED = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
_R_ID = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _rids_in_paragraph(par) -> list[str]:
    """段落里内嵌图片的关系 id（按出现顺序，同段内去重）。"""
    rids: list[str] = []
    for el in par._p.iter():  # noqa: SLF001  python-docx 未公开段落元素，解析图片只能读底层 XML
        if el.tag == _A_BLIP:
            rid = el.get(_R_EMBED)
        elif el.tag == _V_IMAGEDATA:
            rid = el.get(_R_ID) or el.get(_R_EMBED)
        else:
            continue
        if rid and rid not in rids:
            rids.append(rid)
    return rids


def _image_entry(doc, rid: str) -> dict | None:
    """把关系 id 解析成图片条目；外部链接图、取不到字节、装饰性小图都返回 None。"""
    try:
        part = doc.part.related_parts[rid]
    except KeyError:
        return None
    blob = getattr(part, "blob", None)
    if not blob:
        return None
    ctype = str(getattr(part, "content_type", "") or "").lower()
    width = height = 0
    try:
        im = getattr(part, "image", None)
        if im is not None:
            width, height = int(im.px_width or 0), int(im.px_height or 0)
    except Exception:  # noqa: BLE001  解析图片头失败不影响展示
        pass
    if width and height:
        short_side, long_side = min(width, height), max(width, height)
        # 小图标：两条边都很小，且整体尺寸也不大（细长的公式 / 表格截图仍保留）
        if short_side < MIN_SIDE_PX and long_side < MAX_ICON_LONG_SIDE_PX:
            return None
    ext = Path(str(getattr(part, "partname", ""))).suffix.lower() or _EXT_BY_TYPE.get(ctype, ".png")
    digest = hashlib.sha1(blob).hexdigest()[:12]
    return {
        "name": f"img-{digest}{ext}",
        "blob": blob,
        "content_type": ctype or "application/octet-stream",
        "width": width,
        "height": height,
        "ocr": ctype in RASTER_TYPES,
    }


def paragraph_images(par, doc) -> list[dict]:
    """段落里的内容图（按出现顺序）。"""
    out: list[dict] = []
    for rid in _rids_in_paragraph(par):
        entry = _image_entry(doc, rid)
        if entry is not None:
            out.append(entry)
    return out


def list_images(path: str | Path) -> list[dict]:
    """docx 正文里的内容图（按出现顺序，同名去重）。"""
    from docx import Document

    doc = Document(str(path))
    seen: set[str] = set()
    out: list[dict] = []
    for par in doc.paragraphs:
        for entry in paragraph_images(par, doc):
            if entry["name"] in seen:
                continue
            seen.add(entry["name"])
            out.append(entry)
    return out


def images_map(path: str | Path) -> dict[str, dict]:
    """图片名 -> 图片条目。"""
    return {e["name"]: e for e in list_images(path)}


def find_image(path: str | Path, name: str) -> dict | None:
    """按图片名取图；名字不存在返回 None（同时天然挡住路径穿越）。"""
    return images_map(path).get(name)
