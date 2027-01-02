"""单个文档的详情 / 下载 / 原文预览 / 切块 / 重建索引 / 覆盖更新 / 删除。"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from ... import auth, chunking, ocr, permissions, services
from ...database import get_db
from ...schemas import ChunkEditIn, OkOut, ReindexIn
from .common import _content_type, _resolve_doc_file

router = APIRouter()


def _ocr_preview(user_id: int, doc: dict, fp, text: str, page_spans: list[dict]):
    """原文预览 / 纯文本接口：扫描件按默认 OCR 接口补齐文本（识别失败时静默回退文本层）。"""
    try:
        with get_db() as conn:
            kbr = conn.execute(
                "SELECT * FROM knowledge_bases WHERE id=?", (int(doc.get("kb_id") or 0),)
            ).fetchone()
        if kbr is None:
            return text, page_spans
        ftype = services.file_type_of(doc.get("filename") or "")
        text, page_spans, _ = ocr.apply_ocr(user_id, dict(kbr), str(fp), ftype, text, page_spans)
    except Exception:  # noqa: BLE001
        pass
    return text, page_spans


@router.get("/documents/{doc_id}")
def get_document(doc_id: int, user=Depends(auth.current_user)):
    permissions.require_doc_access(user["id"], doc_id, "read")
    doc = services.get_document(user["id"], doc_id)
    auth.audit(user["id"], "web", "get_doc", f"doc={doc_id}")
    return doc


@router.get("/documents/{doc_id}/download")
def download_document(doc_id: int, user=Depends(auth.current_user)):
    """下载源文档原文件（受 download 权限控制）。"""
    permissions.require_doc_access(user["id"], doc_id, "download")
    doc = services.get_document(user["id"], doc_id)
    fp = _resolve_doc_file(doc, user["id"])
    name = doc["filename"]
    auth.audit(user["id"], "web", "download_doc", f"doc={doc_id}", kb_id=doc["kb_id"])
    return FileResponse(
        fp, media_type=_content_type(name),
        filename=name,  # Starlette 会生成 ASCII fallback + filename*=UTF-8
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/documents/{doc_id}/source")
def document_source(
    doc_id: int,
    page: int = 1,
    page_size: int = 0,
    locate_char: int = -1,
    locate_end: int = -1,
    locate_text: str = "",
    user=Depends(auth.current_user),
):
    """预览用：源文档渲染类型、按行分页的文本/HTML、定位元信息。

    - kind: pdf | docx | markdown | text
    - page_size<=0 时不分页（返回全文，兼容旧调用）；>0 按行分页
    - locate_char>=0 时自动翻到包含该字符偏移的页（供切块定位）
    - locate_text：切块正文。入库区间缺失（老切块 char_start=-1）或与正文对不上（文档更新过）时，
      按正文在全文里重新检索定位；都找不到才返回 locate.start=-1
    - 返回的 locate={start,end} 是本次实际高亮区间（全文坐标），前端据此换算到当前页
    - markdown 额外返回渲染后的 html（已做 XSS 转义）
    """
    from ... import mdrender
    from ...chunkers import resolve_locate_span

    permissions.require_doc_access(user["id"], doc_id, "read")
    doc = services.get_document(user["id"], doc_id)
    fp = _resolve_doc_file(doc, user["id"])
    name = doc["filename"]
    auth.audit(user["id"], "web", "source_doc", f"doc={doc_id}")
    suffix = fp.suffix.lower()
    if suffix == ".pdf":
        kind = "pdf"
    elif suffix in (".docx", ".doc"):
        # docx 解析已转成带 # 标题、``` 代码块的 markdown 风格文本，按 markdown 渲染
        kind = "markdown"
    elif suffix in (".md", ".markdown", ".mdx"):
        kind = "markdown"
    else:
        kind = "text"
    text, page_spans = chunking.parse_document_with_pages(str(fp), doc_id)
    text, page_spans = _ocr_preview(user["id"], doc, fp, text, page_spans)

    # 定位区间：入库记录可用就直接用，否则按切块正文在全文里重新检索（全文坐标）
    loc_start, loc_end = -1, -1
    if locate_char >= 0 or locate_text:
        loc_start, loc_end = resolve_locate_span(text, locate_char, locate_end, locate_text[:1000])
    anchor = loc_start if loc_start >= 0 else locate_char

    # 按行切分并记录每行的起始字符偏移
    lines = text.split("\n")
    line_offsets: list[int] = []
    pos = 0
    for ln in lines:
        line_offsets.append(pos)
        pos += len(ln) + 1  # +1 对应 \n

    total_lines = len(lines)
    if page_size and page_size > 0:
        ps = min(max(1, page_size), 1000)
        total_pages = max(1, (total_lines + ps - 1) // ps)
        pg = max(1, min(page, total_pages))
        # 定位：把目标字符所在行换算为页码（优先用实际定位到的区间起点）
        if anchor >= 0:
            for idx, off in enumerate(line_offsets):
                if off <= anchor < off + len(lines[idx]) + 1:
                    pg = idx // ps + 1
                    break
        lo = (pg - 1) * ps
        hi = min(lo + ps, total_lines)
        page_lines = lines[lo:hi]
        page_text = "\n".join(page_lines)
        char_start = line_offsets[lo] if lo < len(line_offsets) else len(text)
    else:
        pg, total_pages = 1, 1
        page_text = text
        char_start = 0

    result = {
        "filename": name,
        "kind": kind,
        "file_url": f"/api/documents/{doc_id}/file",
        "text": page_text,
        "pages": page_spans,
        "char_count": len(text),
        "chunker": doc.get("chunker", ""),
        "page": pg,
        "total_pages": total_pages,
        "page_size": page_size,
        "char_start": char_start,  # 本页首字符在全文的偏移
        "total_lines": total_lines,
        "locate": {"start": loc_start, "end": loc_end},  # 本次实际定位到的区间（全文坐标，-1=没定位到）
    }
    if kind == "markdown":
        result["html"] = mdrender.render_markdown(page_text)
    return result


@router.get("/documents/{doc_id}/file")
def document_file(doc_id: int, user=Depends(auth.current_user)):
    """内联返回源文档原始字节（供 iframe / pdf.js 预览；等同下载原文件，受 download 权限控制）。"""
    permissions.require_doc_access(user["id"], doc_id, "download")
    doc = services.get_document(user["id"], doc_id)
    fp = _resolve_doc_file(doc, user["id"])
    auth.audit(user["id"], "web", "file_doc", f"doc={doc_id}")
    return FileResponse(
        fp, media_type=_content_type(doc["filename"]),
        headers={"Content-Disposition": "inline", "Cache-Control": "private, no-store"},
    )


@router.get("/documents/{doc_id}/assets/{name}")
def document_asset(doc_id: int, name: str, user=Depends(auth.current_user)):
    """docx 内嵌图片原始字节（原文预览里 Markdown 图片指向这里）。

    图片按内容哈希命名，请求时直接从源文档的图片部件里取，不落临时文件；
    不在该文档图片清单里的名字一律 404。
    """
    from ...chunking.docx_media import find_image

    permissions.require_doc_access(user["id"], doc_id, "read")
    doc = services.get_document(user["id"], doc_id)
    fp = _resolve_doc_file(doc, user["id"])
    if fp.suffix.lower() not in (".docx", ".doc"):
        raise HTTPException(status_code=404, detail="图片不存在")
    img = find_image(fp, name)
    if img is None:
        raise HTTPException(status_code=404, detail="图片不存在")
    return Response(
        content=img["blob"], media_type=img["content_type"],
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/documents/{doc_id}/chunks")
def get_chunks(
    doc_id: int, page: int = 0, page_size: int = 0, user=Depends(auth.current_user)
):
    permissions.require_doc_access(user["id"], doc_id, "read")
    auth.audit(user["id"], "web", "list_chunks", f"doc={doc_id}")
    if page > 0 or page_size > 0:
        return services.get_chunks_paged(user["id"], doc_id, page or 1, page_size or 20)
    return services.get_chunks(user["id"], doc_id)


@router.put("/chunks/{chunk_id}", response_model=OkOut)
def edit_chunk(chunk_id: int, payload: ChunkEditIn, user=Depends(auth.current_user)):
    services.edit_chunk(user["id"], chunk_id, payload.content)
    auth.audit(user["id"], "web", "edit_chunk", str(chunk_id))
    return OkOut(message="已更新并重新向量化")


@router.post("/documents/{doc_id}/reindex", response_model=OkOut)
def reindex_document(doc_id: int, payload: ReindexIn | None = None, user=Depends(auth.current_user)):
    remove_blank = payload.remove_blank_lines if payload else False
    method_id = getattr(payload, "chunk_method_id", None) if payload else None
    method_map = getattr(payload, "chunk_method_map", None) if payload else None
    parse_map = getattr(payload, "parse_method_map", None) if payload else None
    services.reindex_document(user["id"], doc_id, remove_blank_lines=remove_blank,
                              method_id_override=method_id, method_map_override=method_map,
                              parse_map_override=parse_map)
    return OkOut(message="已重建索引")


@router.post("/documents/{doc_id}/reindex-async")
def reindex_document_async(doc_id: int, payload: ReindexIn | None = None, user=Depends(auth.current_user)):
    """异步重建索引，返回 task_id 供前端轮询进度条。"""
    remove_blank = payload.remove_blank_lines if payload else False
    method_id = getattr(payload, "chunk_method_id", None) if payload else None
    method_map = getattr(payload, "chunk_method_map", None) if payload else None
    parse_map = getattr(payload, "parse_method_map", None) if payload else None
    task = services.reindex_document_async(user["id"], doc_id, remove_blank_lines=remove_blank,
                                           method_id_override=method_id, method_map_override=method_map,
                                           parse_map_override=parse_map)
    auth.audit(user["id"], "web", "reindex", str(doc_id))
    return {"task_id": task.id}


@router.put("/documents/{doc_id}/content")
def update_document_content(
    doc_id: int, file: UploadFile = File(...),
    remove_blank_lines: bool = Form(False),
    user=Depends(auth.current_user),
):
    """覆盖更新文档内容（保留 doc_id）：替换源文件并重建切块与向量。

    历史问答来源定位、评测用例期望文档与反馈 / 审计快照继续有效；失败时保留原内容与旧索引。
    """
    data = file.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="空文件")
    return services.replace_document_content(
        user["id"], doc_id, file.filename or "", data, remove_blank_lines=remove_blank_lines,
    )


@router.delete("/documents/{doc_id}", response_model=OkOut)
def delete_document(doc_id: int, force: bool = False, user=Depends(auth.current_user)):
    services.delete_document(user["id"], doc_id, force=force)
    auth.audit(user["id"], "web", "delete_doc", str(doc_id))
    return OkOut(message="已删除")


@router.get("/documents/{doc_id}/text")
def document_text(doc_id: int, user=Depends(auth.current_user)):
    """读取文档解析后的纯文本（供切块预览加载，限制长度避免过大）。"""
    permissions.require_doc_access(user["id"], doc_id, "read")
    doc = services.get_document(user["id"], doc_id)
    auth.audit(user["id"], "web", "doc_text", f"doc={doc_id}")
    path = doc.get("file_path")
    if not path:
        raise HTTPException(status_code=400, detail="文档无本地文件")
    text, page_spans = chunking.parse_document_with_pages(path, doc_id)
    text, page_spans = _ocr_preview(user["id"], doc, path, text, page_spans)
    return {"filename": doc["filename"], "text": text[:20000], "truncated": len(text) > 20000}
