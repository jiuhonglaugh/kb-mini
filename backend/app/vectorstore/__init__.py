"""向量存储与检索。

个人版数据量小，采用 SQLite 存 float32 BLOB + numpy 载入做暴力余弦检索，
稳定、零额外依赖，且天然支持 user_id/kb_id 强制过滤。
数据量大后可平滑替换为 ANN 库，接口不变。
"""
from __future__ import annotations

import sqlite3

import numpy as np

from ..config import settings
from ..database import get_db
from .common import blob_to_vec, insert_chunks, load_kb_vectors, vec_to_blob
from .scoring import _keyword_scores, cosine_scores, hybrid_score
from .search import search

__all__ = [
    "_keyword_scores",
    "blob_to_vec",
    "cosine_scores",
    "hybrid_score",
    "insert_chunks",
    "load_kb_vectors",
    "search",
    "vec_to_blob",
    "sqlite3",
    "np",
    "settings",
    "get_db",
]
