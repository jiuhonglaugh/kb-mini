"""文档管理 / 上传导入 / 任务 / 原文与切块 / 批量操作 的网页 REST 路由（按域拆包）。

- `common.py`：源文件定位（防路径穿越）与 MIME 推断
- `upload.py`：文档列表、单文件 / 批量 / ZIP 上传、任务查询与取消
- `documents.py`：单文档详情、下载、原文预览、源文件、切块、编辑切块、重建索引、覆盖更新、删除、纯文本
- `batch.py`：批量下载（zip）、批量删除、批量重建索引
"""
from __future__ import annotations

from fastapi import APIRouter

from . import batch, documents, upload
from .batch import (
    batch_delete_documents,
    batch_download_documents,
    batch_reindex_documents,
)
from .common import _content_type, _resolve_doc_file
from .documents import (
    delete_document,
    document_file,
    document_source,
    document_text,
    download_document,
    edit_chunk,
    get_chunks,
    get_document,
    reindex_document,
    reindex_document_async,
    update_document_content,
)
from .upload import (
    cancel_task,
    get_task,
    import_zip,
    list_documents,
    upload_document,
    upload_documents_batch,
)

router = APIRouter(prefix="/api", tags=["kb"])
# 注册顺序与原单文件保持一致
router.include_router(upload.router)
router.include_router(documents.router)
router.include_router(batch.router)

__all__ = [
    "router",
    "list_documents",
    "upload_document",
    "upload_documents_batch",
    "import_zip",
    "get_task",
    "cancel_task",
    "get_document",
    "download_document",
    "document_source",
    "document_file",
    "get_chunks",
    "edit_chunk",
    "reindex_document",
    "reindex_document_async",
    "update_document_content",
    "delete_document",
    "batch_download_documents",
    "batch_delete_documents",
    "batch_reindex_documents",
    "document_text",
    "_resolve_doc_file",
    "_content_type",
]
