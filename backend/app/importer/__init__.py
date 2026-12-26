"""ZIP 批量导入解析：安全解压、保留目录层级、跳过系统/不支持文件。

用于飞书 / 语雀 / Confluence 等导出的压缩包一次性入库，不依赖外部平台 API。
"""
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
from .zip import _safe_parts, decode_name, parse_zip

__all__ = [
    "MAX_ARCHIVE_BYTES",
    "MAX_ENTRIES",
    "MAX_FILE_BYTES",
    "MAX_RATIO",
    "MAX_TOTAL_BYTES",
    "SKIP_DIRS",
    "SKIP_NAMES",
    "SUPPORTED_EXTS",
    "_safe_parts",
    "decode_name",
    "parse_zip",
    "io",
    "zipfile",
    "PurePosixPath",
    "HTTPException",
]
