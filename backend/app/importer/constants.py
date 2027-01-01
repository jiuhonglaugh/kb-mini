"""ZIP 批量导入的大小上限、支持后缀与跳过清单。"""
from __future__ import annotations

MAX_ARCHIVE_BYTES = 100 * 1024 * 1024   # 100 MB
MAX_ENTRIES = 500
MAX_FILE_BYTES = 20 * 1024 * 1024       # 单文件 20 MB
MAX_TOTAL_BYTES = 300 * 1024 * 1024     # 解压后总计 300 MB
MAX_RATIO = 100                         # 压缩比上限，防 zip 炸弹

SUPPORTED_EXTS = {
    ".txt", ".text", ".md", ".markdown", ".mdx",
    ".csv", ".json", ".jsonl", ".log",
    ".docx", ".pdf", ".html", ".htm", ".xml", ".yaml", ".yml",
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff",
}
SKIP_DIRS = {"__MACOSX", ".git", "node_modules"}
SKIP_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}
