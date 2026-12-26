"""文档路由公共辅助：本地源文件定位（防路径穿越）与 MIME 推断。"""
from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import HTTPException

from ...config import UPLOAD_DIR


def _resolve_doc_file(doc: dict, user_id: int) -> Path:
    """校验文档文件存在且位于上传目录内（防路径穿越/越权）。"""
    path = doc.get("file_path")
    if not path:
        raise HTTPException(status_code=404, detail="文档无本地文件（可能是旧数据）")
    try:
        fp = Path(path).resolve()
        root = UPLOAD_DIR.resolve()
        fp.relative_to(root)  # 越界会抛 ValueError
    except (ValueError, OSError):
        raise HTTPException(status_code=403, detail="文件路径非法")
    if not fp.is_file():
        raise HTTPException(status_code=404, detail="源文档文件不存在")
    return fp


def _content_type(filename: str) -> str:
    return mimetypes.guess_type(filename)[0] or "application/octet-stream"
