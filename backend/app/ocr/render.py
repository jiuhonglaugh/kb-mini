"""OCR 前的图片准备：PDF 页面渲染成位图、图片字节规范化。

pypdfium2 负责 PDF 页面渲染（体积小、BSD 许可，纯 wheel 无系统依赖），
Pillow 负责图片解码 / 压缩。两者都延迟导入：缺依赖时抛出 OcrUnavailable，
由调用方转成可读提示，不影响纯文本类文档入库。
"""
from __future__ import annotations

import io
from pathlib import Path

# 渲染 DPI：200 对扫描件足够（PP-OCR 训练分辨率约 48px 字高），再高只会白耗 CPU 与内存
DEFAULT_PAGE_DPI = 200
# 渲染长边上限：A3 / 大幅面图纸也压到这个尺寸以内，避免单页几十 MB 位图
MAX_RENDER_SIDE = 2600
# 远程视觉接口的图片压缩：长边不超过该值，JPEG 质量 85，控制请求体积
VISION_MAX_SIDE = 1800
VISION_JPEG_QUALITY = 85


class OcrUnavailable(RuntimeError):
    """缺少渲染 / 图片处理依赖。"""


def _import_pil():
    try:
        from PIL import Image, ImageOps
    except Exception as e:  # noqa: BLE001
        raise OcrUnavailable("缺少图片处理组件 Pillow，无法渲染扫描件") from e
    return Image, ImageOps


def render_pdf_page(path: str | Path, page_no: int, dpi: int = DEFAULT_PAGE_DPI):
    """把 PDF 的第 page_no 页（1 起始）渲染成 PIL.Image（RGB）。dpi 由 OCR 接口参数给出，越界夹回 72~400。"""
    try:
        import pypdfium2 as pdfium
    except Exception as e:  # noqa: BLE001
        raise OcrUnavailable("缺少 PDF 渲染组件 pypdfium2，无法识别扫描件") from e
    Image, _ = _import_pil()
    try:
        dpi = int(dpi)
    except (TypeError, ValueError):
        dpi = DEFAULT_PAGE_DPI
    dpi = max(72, min(dpi, 400))
    pdf = pdfium.PdfDocument(str(path))
    try:
        n = len(pdf)
        if page_no < 1 or page_no > n:
            raise OcrUnavailable(f"PDF 页码越界：第 {page_no} 页（共 {n} 页）")
        page = pdf[page_no - 1]
        try:
            scale = float(dpi) / 72.0
            try:
                w, h = page.get_size()
                long_side = max(w, h) * scale
                if long_side > MAX_RENDER_SIDE:
                    scale *= MAX_RENDER_SIDE / long_side
            except Exception:  # noqa: BLE001
                pass
            bitmap = page.render(scale=scale)
            try:
                img = bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
            return img
        finally:
            page.close()
    finally:
        pdf.close()


def open_image(path: str | Path):
    """打开图片文件并转为 RGB（去掉透明通道，按 EXIF 纠正方向）。"""
    Image, ImageOps = _import_pil()
    try:
        img = Image.open(str(path))
        img.load()
    except Exception as e:  # noqa: BLE001
        raise OcrUnavailable(f"无法读取图片文件：{str(e)[:120]}") from e
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:  # noqa: BLE001
        pass
    return img.convert("RGB")


def open_image_bytes(data: bytes):
    """从内存字节打开图片并转为 RGB（docx 内嵌图片等拿不到独立文件的场景）。"""
    Image, ImageOps = _import_pil()
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as e:  # noqa: BLE001
        raise OcrUnavailable(f"无法读取图片数据：{str(e)[:120]}") from e
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:  # noqa: BLE001
        pass
    return img.convert("RGB")


def to_jpeg_bytes(img, max_side: int = VISION_MAX_SIDE, quality: int = VISION_JPEG_QUALITY) -> bytes:
    """把 PIL.Image 压成 JPEG 字节（限制长边），供远程视觉接口上传。"""
    Image, _ = _import_pil()
    im = img if isinstance(img, Image.Image) else Image.open(img)
    im = im.convert("RGB")
    w, h = im.size
    long_side = max(w, h)
    if long_side > max_side:
        ratio = max_side / float(long_side)
        im = im.resize((max(1, int(w * ratio)), max(1, int(h * ratio))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()
