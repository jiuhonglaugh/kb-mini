"""业务服务层 / 公共工具：网页与 MCP 共用，所有查询强制带 user_id，杜绝越权。"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path

import numpy as np
from fastapi import HTTPException

from .. import auth, chunkers, chunking, embedding, feedback_service, permissions, profiles, sandbox_config, settings_store, token_scope, vectorstore
from .. import rerank as rerank_lib
from ..config import UPLOAD_DIR, settings
from ..database import get_db


def _cfg(user_id: int) -> dict:
    """取该用户生效配置（含真实密钥），供执行层使用。检索/切块参数仍在这里。"""
    return settings_store.effective(user_id)


def _embed_cfg(user_id: int, profile_row) -> dict:
    """把一个向量化接口合进用户配置：embedding_* 来自接口，其余（top_k/chunker 等）保留全局。"""
    cfg = dict(settings_store.effective(user_id))
    cfg.update(profiles.to_embedding_cfg(profile_row))
    return cfg


def _embed_error(profile_row, exc: Exception) -> HTTPException:
    """向量化接口不可用 → 503 + 可执行提示（统一措辞，前端直接展示 detail）。"""
    name = ""
    if isinstance(profile_row, dict):
        name = str(profile_row.get("name") or "")
    reason = str(exc) or exc.__class__.__name__
    if len(reason) > 200:
        reason = reason[:200] + "…"
    where = f"向量化接口「{name}」" if name else "向量化接口"
    return HTTPException(
        status_code=503,
        detail=(
            f"{where}当前不可用：{reason}。"
            "请到「系统设置 → 向量化接口」核对地址 / 密钥并点「测试」，或稍后重试；"
            "接口恢复前无法创建知识库、上传文档与重建索引。"
        ),
    )


def _kb_embed_cfg(user_id: int, kb: dict):
    """按知识库绑定取向量化 cfg。

    - 已绑定：按 profile id 取（个人接口 / 团队接口均可，id 全局唯一，详情页/团队库检索都走这里）。
    - 未绑定：团队库先回退「团队默认接口」，再回退全局配置；个人库直接用全局配置。
    """
    pid = kb.get("embed_profile_id")
    if not pid:
        tid = kb.get("team_id")
        if tid:
            trow = profiles.resolve_team_profile(int(tid), profiles.KIND_EMBEDDING)
            if trow is not None:
                return _embed_cfg(user_id, trow), trow
        return _cfg(user_id), None
    row = profiles.get_profile_by_id(profiles.KIND_EMBEDDING, int(pid))
    if row is None:
        raise HTTPException(status_code=409, detail="该知识库绑定的向量化接口已被删除，请重新绑定")
    return _embed_cfg(user_id, row), row


def _target_kb_rows(user_id: int, kb_id: int | None, kb_ids: list[int] | None) -> list[dict]:
    """确定检索涉及的知识库；kb_ids 优先，其次 kb_id，为空则全部（按日常可见范围收敛）。

    显式指定库时按「可直接访问范围」判定：管理员兜底可检索任意团队知识库，
    但任何人的个人知识库仍只对本人可见（accessible_kb_ids 里没有他人个人库）。
    """
    if kb_ids:
        allowed = set(permissions.accessible_kb_ids(user_id))
        vis = sorted({int(x) for x in kb_ids} & allowed)
    elif kb_id is not None:
        allowed = set(permissions.accessible_kb_ids(user_id))
        vis = [int(kb_id)] if int(kb_id) in allowed else []
    else:
        vis = permissions.visible_kb_ids(user_id)
    if not vis:
        return []
    marks = ",".join("?" for _ in vis)
    with get_db() as conn:
        rows = conn.execute(f"SELECT * FROM knowledge_bases WHERE id IN ({marks})", vis).fetchall()
    return [dict(r) for r in rows]


def infer_kb_id(doc_ids: list[int] | None) -> int | None:
    """未显式指定知识库时，若所选文档全部落在同一个知识库，返回该 kb_id；否则 None。

    这样「问答实验」按文档勾选检索时，审计 / 历史能归属到具体知识库（而不是永远 kb_id=0），
    库级参数覆盖（如重排绑定）也能生效；跨库勾选多库文档仍返回 None（按跨库记录）。
    """
    ids = [int(x) for x in (doc_ids or []) if int(x or 0) > 0]
    if not ids:
        return None
    marks = ",".join("?" for _ in ids)
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT DISTINCT kb_id FROM documents WHERE id IN ({marks})", ids
        ).fetchall()
    kbs = {int(r["kb_id"]) for r in rows if r["kb_id"]}
    return next(iter(kbs)) if len(kbs) == 1 else None


def _kb_rerank_override(target_kbs: list[dict]) -> tuple[int | None, int | None, float | None]:
    """兼容入口：实现已收口到 params.kb_rerank_override（库级重排绑定 / 候选倍率 / 精排过滤线）。"""
    from .. import params

    return params.kb_rerank_override(target_kbs)


# ==================== 自定义切块方法 ====================
# 文件类型归一化：把文件后缀映射到切块方法支持的类型标签。
# md 合并 markdown；json 合并 jsonl（同类后缀归一到同一标签）。
# 前端 ALL_TYPES = txt/md/json/csv/log/docx/pdf/html/xml/yaml/image
_SUFFIX_TYPE = {
    ".txt": "txt", ".text": "txt", ".md": "md", ".markdown": "md", ".mdx": "md",
    ".json": "json", ".jsonl": "json", ".csv": "csv", ".log": "log",
    ".docx": "docx", ".doc": "docx", ".pdf": "pdf", ".html": "html",
    ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image",
    ".bmp": "image", ".tif": "image", ".tiff": "image",
    ".htm": "html", ".xml": "xml", ".yaml": "yaml", ".yml": "yaml",
}


# 同义类型归一：老数据里可能仍存 markdown / jsonl，统一并入 md / json。
_TYPE_ALIAS = {"markdown": "md", "jsonl": "json"}


def normalize_type(t) -> str:
    s = str(t or "").strip().lower()
    return _TYPE_ALIAS.get(s, s)


def file_type_of(filename: str) -> str:
    """按文件名推断归一化类型标签；未知后缀返回后缀名（去点、小写）。"""
    suffix = Path(filename or "").suffix.lower()
    if not suffix:
        return ""
    return _SUFFIX_TYPE.get(suffix, suffix.lstrip("."))


# 上传接受的文件类型说明（给用户看；前端 filetypes.js 里有同一份文案）
UPLOAD_SUPPORT_TEXT = (
    "PDF / DOCX / Markdown / TXT / CSV / JSON / HTML / XML / YAML / LOG / "
    "图片(PNG、JPG、JPEG、WEBP、BMP、TIF、TIFF)"
)


def validate_upload(filename: str, data: bytes | None = None) -> str:
    """上传前的文件类型校验：返回失败原因（中文，直接给用户看），空串表示通过。

    - 只收 _SUFFIX_TYPE 登记过的后缀，其余（.doc 以外的 .xls/.pptx/.zip 等）一律拒绝并说明；
    - .doc 例外：旧版二进制 Word 解析不了。只有文件头是 ZIP 包（PK\\x03\\x04，
      常见于把 .docx 另存/改名成 .doc）才当 docx 放行，否则提示另存为 .docx。
    """
    name = Path(filename or "").name
    suffix = Path(name).suffix.lower()
    if not suffix:
        return f"「{name}」缺少文件扩展名，无法判断类型；支持 {UPLOAD_SUPPORT_TEXT}"
    if suffix not in _SUFFIX_TYPE:
        return f"不支持的文件类型 {suffix}；支持 {UPLOAD_SUPPORT_TEXT}"
    if suffix == ".doc" and (data or b"")[:4] != b"PK\x03\x04":
        return "不支持旧版 Word（.doc）格式，请用 Word / WPS 另存为 .docx 后再上传"
    return ""


def method_supports(method: dict, ftype: str) -> bool:
    """方法是否声明支持该文件类型。types 为空视为支持所有（兼容旧方法）。"""
    types = method.get("types") or []
    if not types:
        return True
    if not ftype:
        return True
    target = normalize_type(ftype)
    return target in [normalize_type(t) for t in types]


def _kb_out(row: dict) -> dict:
    row.setdefault("embed_profile_id", None)
    row.setdefault("embed_profile_name", "")
    row.setdefault("rerank_profile_id", None)
    row["rerank_profile_name"] = row.get("rerank_profile_name") or ""
    row.setdefault("rerank_candidate_multiplier", None)
    row.setdefault("rerank_min_score", None)
    row.setdefault("index_status", "ready")
    row.setdefault("chunk_method_map", {})
    if isinstance(row.get("chunk_method_map"), str):
        try:
            row["chunk_method_map"] = json.loads(row["chunk_method_map"] or "{}")
        except Exception:  # noqa: BLE001
            row["chunk_method_map"] = {}
    row.setdefault("chunk_method_id", "")
    row.setdefault("parse_method_map", {})
    if isinstance(row.get("parse_method_map"), str):
        try:
            row["parse_method_map"] = json.loads(row["parse_method_map"] or "{}")
        except Exception:  # noqa: BLE001
            row["parse_method_map"] = {}
    row["needs_reindex"] = row.get("index_status") != "ready"
    row["team_id"] = row.get("team_id")
    row["team_name"] = row.get("team_name") or ""
    row["owner_id"] = row.get("owner_id") or row.get("user_id")
    row["visibility"] = row.get("visibility") or "team"
    row["default_access"] = row.get("default_access") or "read"
    row["default_allow_download"] = bool(row.get("default_allow_download"))
    return row
