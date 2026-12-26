"""ZIP 批量导入解析：安全解压、保留目录层级、跳过系统/不支持文件。"""
from __future__ import annotations

import io
import zipfile
from pathlib import PurePosixPath

from fastapi import HTTPException

from .constants import (
    MAX_ARCHIVE_BYTES,
    MAX_ENTRIES,
    MAX_FILE_BYTES,
    MAX_RATIO,
    MAX_TOTAL_BYTES,
    SKIP_DIRS,
    SKIP_NAMES,
    SUPPORTED_EXTS,
)


def decode_name(info: zipfile.ZipInfo) -> str:
    """Windows 中文 ZIP 常无 UTF-8 标志位，按 cp437 误读；尝试还原 GBK。"""
    raw = info.filename
    if info.flag_bits & 0x800:
        return raw
    try:
        return raw.encode("cp437").decode("gbk")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return raw


def _safe_parts(name: str) -> list[str]:
    norm = name.replace("\\", "/")
    if norm.startswith("/") or ":" in norm.split("/")[0]:
        raise HTTPException(status_code=400, detail=f"压缩包包含非法路径：{name}")
    parts = [p for p in norm.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise HTTPException(status_code=400, detail=f"压缩包包含非法路径：{name}")
    return parts


def parse_zip(
    data: bytes, *, include_path: bool = True, strip_root: bool = True
) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """返回 (可导入 [(文档名, 字节), ...], 跳过明细 [{name, reason}, ...])。

    - include_path=True：以相对路径作为文档名（如「产品手册/安装说明.md」），
      便于保留目录层级；False 则仅用文件名。
    - strip_root=True：所有文件都位于同一个顶层目录时自动去掉该层。
    """
    if not data:
        raise HTTPException(status_code=400, detail="空压缩包")
    if len(data) > MAX_ARCHIVE_BYTES:
        raise HTTPException(status_code=400, detail="压缩包超过 100MB 上限")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise HTTPException(status_code=400, detail="压缩包格式无效，请上传 .zip 文件")

    candidates: list[tuple[str, list[str], bytes]] = []
    skipped: list[dict] = []
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise HTTPException(status_code=400, detail=f"压缩包条目超过 {MAX_ENTRIES} 个上限")
        total = 0
        for info in infos:
            display = decode_name(info)
            if info.is_dir():
                continue
            if info.flag_bits & 0x1:
                raise HTTPException(status_code=400, detail="压缩包含加密文件，暂不支持导入")
            parts = _safe_parts(display)
            if any(p in SKIP_DIRS for p in parts[:-1]) or parts[-1].lower() in SKIP_NAMES:
                skipped.append({"name": "/".join(parts), "reason": "系统/隐藏文件"})
                continue
            if PurePosixPath(parts[-1]).suffix.lower() not in SUPPORTED_EXTS:
                skipped.append({"name": "/".join(parts), "reason": "不支持的文件类型"})
                continue
            if info.file_size > MAX_FILE_BYTES:
                skipped.append({"name": "/".join(parts), "reason": "单文件超过 20MB"})
                continue
            total += info.file_size
            if total > MAX_TOTAL_BYTES:
                raise HTTPException(status_code=400, detail="解压后内容超过 300MB 上限")
            if info.compress_size and info.file_size / info.compress_size > MAX_RATIO:
                raise HTTPException(status_code=400, detail=f"压缩包内容异常（压缩比过高）：{'/'.join(parts)}")
            content = zf.read(info)
            if len(content) > MAX_FILE_BYTES:
                skipped.append({"name": "/".join(parts), "reason": "单文件超过 20MB"})
                continue
            candidates.append(("/".join(parts), parts, content))

    if strip_root and candidates:
        roots = {parts[0] for _, parts, _ in candidates if len(parts) > 1}
        if len(roots) == 1 and all(len(parts) > 1 and parts[0] in roots for _, parts, _ in candidates):
            candidates = [(name, parts[1:], content) for name, parts, content in candidates]

    files: list[tuple[str, bytes]] = []
    seen: set[str] = set()
    for name, parts, content in candidates:
        doc_name = "/".join(parts) if include_path else parts[-1]
        if doc_name in seen:
            skipped.append({"name": name, "reason": "同名文档重复"})
            continue
        seen.add(doc_name)
        files.append((doc_name, content))
    if not files:
        raise HTTPException(status_code=400, detail="压缩包中没有可导入的文档")
    return files, skipped
