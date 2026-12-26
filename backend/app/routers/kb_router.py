"""知识库 / 知识库与文档 ACL / 公共配置 的网页 REST 路由。"""
from __future__ import annotations

import io
import mimetypes
import threading
import zipfile
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

import builtins as _builtins
import contextlib
import time
import traceback

from .. import auth, chunkers, chunking, importer, permissions, profiles, sandbox_config, services, settings_store, tasks, token_scope
from ..config import UPLOAD_DIR, settings
from ..database import get_db
from ..schemas import (
    AskIn,
    AskOut,
    BatchDocAclIn,
    BatchIdsIn,
    ChunkDevIn,
    ChunkEditIn,
    ChunkMethodIn,
    ChunkMethodGroupIn,
    ChunkPreviewIn,
    KBCreateIn,
    KBOut,
    KBUpdateIn,
    OkOut,
    ParseDevIn,
    ParseMethodGroupIn,
    ParseMethodIn,
    DocAclIn,
    KBAclIn,
    ReindexIn,
    RetrieveIn,
    RetrieveOut,
    TestRecordOut,
)

router = APIRouter(prefix="/api", tags=["kb"])


@router.get("/kbs", response_model=list[KBOut])
def list_kbs(user=Depends(auth.current_user)):
    kbs = services.list_kbs(user["id"])
    auth.audit(user["id"], "web", "list_kbs", f"n={len(kbs)}")
    return kbs
@router.post("/kbs", response_model=KBOut)
def create_kb(payload: KBCreateIn, user=Depends(auth.current_user)):
    kb = services.create_kb(
        user["id"], payload.name, payload.description,
        embed_profile_id=payload.embed_profile_id,
        rerank_profile_id=payload.rerank_profile_id,
        rerank_candidate_multiplier=payload.rerank_candidate_multiplier,
        rerank_min_score=payload.rerank_min_score,
        chunk_size=payload.chunk_size, chunk_overlap=payload.chunk_overlap,
        chunk_method_id=payload.chunk_method_id,
        chunk_method_map=payload.chunk_method_map,
        parse_method_map=payload.parse_method_map,
        team_id=payload.team_id,
        visibility=payload.visibility,
        default_access=payload.default_access,
        default_allow_download=payload.default_allow_download,
    )
    auth.audit(user["id"], "web", "create_kb", f"kb={kb['id']} team={kb.get('team_id') or 0}",
               kb_id=kb["id"], team_id=int(kb.get("team_id") or 0))
    return kb
@router.get("/kbs/{kb_id}", response_model=KBOut)
def get_kb(kb_id: int, user=Depends(auth.current_user)):
    kb = services.get_kb(user["id"], kb_id)
    auth.audit(user["id"], "web", "get_kb", str(kb_id))
    return kb
@router.put("/kbs/{kb_id}", response_model=KBOut)
def update_kb(kb_id: int, payload: KBUpdateIn, user=Depends(auth.current_user)):
    kb = services.update_kb(
        user["id"], kb_id, payload.name, payload.description,
        payload.chunk_size, payload.chunk_overlap,
        embed_profile_id=payload.embed_profile_id,
        rerank_profile_id=payload.rerank_profile_id,
        rerank_candidate_multiplier=payload.rerank_candidate_multiplier,
        rerank_min_score=payload.rerank_min_score,
        force_rebind=payload.force_rebind,
        chunk_method_id=payload.chunk_method_id,
        chunk_method_map=payload.chunk_method_map,
        parse_method_map=payload.parse_method_map,
        visibility=payload.visibility,
        default_access=payload.default_access,
        default_allow_download=payload.default_allow_download,
    )
    auth.audit(user["id"], "web", "update_kb", str(kb_id))
    return kb
@router.delete("/kbs/{kb_id}", response_model=OkOut)
def delete_kb(kb_id: int, user=Depends(auth.current_user)):
    services.delete_kb(user["id"], kb_id)
    auth.audit(user["id"], "web", "delete_kb", str(kb_id))
    return OkOut(message="已删除")
@router.get("/kbs/{kb_id}/effective-access")
def kb_effective_access(kb_id: int, user=Depends(auth.current_user)):
    return permissions.effective_access(user["id"], kb_id)
@router.get("/kbs/{kb_id}/acl")
def get_kb_acl(kb_id: int, user=Depends(auth.current_user)):
    permissions.require_manage_kb_acl(user, kb_id)
    with get_db() as conn:
        rows = conn.execute(
            """SELECT a.user_id, u.username, a.access_level, a.allow_download, a.created_at
               FROM kb_acl a JOIN users u ON u.id=a.user_id
               WHERE a.kb_id=? ORDER BY u.username""",
            (kb_id,),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}
@router.put("/kbs/{kb_id}/acl")
def put_kb_acl(kb_id: int, payload: KBAclIn, user=Depends(auth.current_user)):
    permissions.require_manage_kb_acl(user, kb_id)
    with get_db() as conn:
        conn.execute("DELETE FROM kb_acl WHERE kb_id=?", (kb_id,))
        for item in payload.items:
            level = permissions.norm_level(item.access_level, "read")
            conn.execute(
                """INSERT INTO kb_acl(kb_id, user_id, access_level, allow_download, granted_by)
                   VALUES(?,?,?,?,?)""",
                (kb_id, item.user_id, level,
                 None if item.allow_download is None else int(item.allow_download), user["id"]),
            )
    auth.audit(user["id"], "web", "acl_change", f"kb_acl kb={kb_id} n={len(payload.items)}",
               kb_id=kb_id, resource_type="kb", resource_id=kb_id)
    return {"ok": True, "count": len(payload.items)}
@router.delete("/kbs/{kb_id}/acl/{user_id}", response_model=OkOut)
def delete_kb_acl(kb_id: int, user_id: int, user=Depends(auth.current_user)):
    permissions.require_manage_kb_acl(user, kb_id)
    with get_db() as conn:
        conn.execute("DELETE FROM kb_acl WHERE kb_id=? AND user_id=?", (kb_id, user_id))
    auth.audit(user["id"], "web", "acl_change", f"kb_acl_del kb={kb_id} user={user_id}",
               kb_id=kb_id, resource_type="kb", resource_id=kb_id)
    return OkOut(message="已撤销库级例外")
@router.delete("/documents/{doc_id}/acl/{user_id}", response_model=OkOut)
def delete_doc_acl(doc_id: int, user_id: int, user=Depends(auth.current_user)):
    with get_db() as conn:
        row = conn.execute("SELECT kb_id FROM documents WHERE id=?", (doc_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    permissions.require_manage_kb_acl(user, int(row["kb_id"]))
    with get_db() as conn:
        conn.execute("DELETE FROM doc_acl WHERE doc_id=? AND user_id=?", (doc_id, user_id))
    auth.audit(user["id"], "web", "acl_change", f"doc_acl_del doc={doc_id} user={user_id}",
               kb_id=int(row["kb_id"]), resource_type="doc", resource_id=doc_id)
    return OkOut(message="已撤销文档级例外")
@router.get("/kbs/{kb_id}/doc-acl")
def get_doc_acl(kb_id: int, user=Depends(auth.current_user)):
    permissions.require_manage_kb_acl(user, kb_id)
    with get_db() as conn:
        rows = conn.execute(
            """SELECT a.doc_id, d.filename, a.user_id, u.username, a.access_level, a.allow_download
               FROM doc_acl a
               JOIN documents d ON d.id=a.doc_id
               JOIN users u ON u.id=a.user_id
               WHERE d.kb_id=? ORDER BY a.doc_id, u.username""",
            (kb_id,),
        ).fetchall()
    return {"items": [dict(r) for r in rows]}
@router.put("/documents/{doc_id}/acl")
def put_doc_acl(doc_id: int, payload: DocAclIn, user=Depends(auth.current_user)):
    with get_db() as conn:
        row = conn.execute("SELECT kb_id FROM documents WHERE id=?", (doc_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    permissions.require_manage_kb_acl(user, int(row["kb_id"]))
    level = permissions.norm_level(payload.access_level, "read")
    with get_db() as conn:
        conn.execute(
            """INSERT INTO doc_acl(doc_id, user_id, access_level, allow_download, granted_by)
               VALUES(?,?,?,?,?)
               ON CONFLICT(doc_id, user_id) DO UPDATE SET
                 access_level=excluded.access_level, allow_download=excluded.allow_download,
                 granted_by=excluded.granted_by, created_at=datetime('now')""",
            (doc_id, payload.user_id, level,
             None if payload.allow_download is None else int(payload.allow_download), user["id"]),
        )
    auth.audit(user["id"], "web", "acl_change", f"doc_acl doc={doc_id} level={level}",
               kb_id=int(row["kb_id"]), resource_type="doc", resource_id=doc_id, capability=level)
    return {"ok": True}
@router.post("/documents/batch-acl")
def put_batch_doc_acl(payload: BatchDocAclIn, user=Depends(auth.current_user)):
    """批量给当前用户可管理的文档设置同一 ACL（用于「固定的人对固定文档」）。"""
    if not payload.doc_ids:
        raise HTTPException(status_code=400, detail="未选择文档")
    level = permissions.norm_level(payload.access_level, "read")
    dl = None if payload.allow_download is None else int(payload.allow_download)
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT id, kb_id FROM documents WHERE id IN ({','.join('?' for _ in payload.doc_ids)})",
            list(payload.doc_ids),
        ).fetchall()
    for r in rows:
        permissions.require_manage_kb_acl(user, int(r["kb_id"]))
    with get_db() as conn:
        for doc_id in {int(r["id"]) for r in rows}:
            conn.execute(
                """INSERT INTO doc_acl(doc_id, user_id, access_level, allow_download, granted_by)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(doc_id, user_id) DO UPDATE SET
                     access_level=excluded.access_level, allow_download=excluded.allow_download,
                     granted_by=excluded.granted_by, created_at=datetime('now')""",
                (doc_id, payload.user_id, level, dl, user["id"]),
            )
    auth.audit(user["id"], "web", "acl_change", f"batch_doc_acl n={len(rows)} level={level}",
               resource_type="doc", capability=level)
    return {"ok": True, "count": len(rows)}
@router.get("/documents/{doc_id}/effective-access")
def doc_effective_access(doc_id: int, user=Depends(auth.current_user)):
    with get_db() as conn:
        row = conn.execute("SELECT kb_id FROM documents WHERE id=?", (doc_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="文档不存在")
    return permissions.effective_access(user["id"], int(row["kb_id"]), doc_id)
@router.get("/config")
def public_config(user=Depends(auth.current_user)):
    """前端用的当前用户非敏感配置（不暴露任何密钥）。"""
    cfg = settings_store.effective(user["id"])
    auth.audit(user["id"], "web", "get_config")
    # 问答可用：沿用旧配置（.env / 用户设置里的 key）或「问答服务接口」里已配置可用接口
    qa_usable = bool(str(cfg["qa_api_key"]).strip()) or profiles.has_usable_qa_profile(user["id"])
    src = settings_store.sources(user["id"])
    return {
        "qa_enabled": bool(cfg["qa_enabled"]) and qa_usable,
        "hybrid_enabled": bool(cfg["enable_hybrid"]),
        "rerank_enabled": bool(cfg.get("rerank_enabled", True)),
        # 以下供前端「本次生效参数」提示条显示默认值与来源（库级 > 个人 > 系统）
        "default_top_k": int(cfg.get("default_top_k") or 5),
        "default_threshold": float(cfg.get("default_threshold") or 0),
        "defaults_source": {
            "top_k": src.get("default_top_k", "system"),
            "threshold": src.get("default_threshold", "system"),
            "hybrid": src.get("enable_hybrid", "system"),
            "rerank": src.get("rerank_enabled", "system"),
        },
    }
@router.get("/my-kbs")
def my_kbs(user=Depends(auth.current_user)):
    """当前用户的知识库列表（供设置页选择文档来源）。"""
    kbs = services.list_kbs(user["id"])
    return [{"id": k["id"], "name": k["name"]} for k in kbs]
@router.get("/kbs/{kb_id}/document-list")
def document_list(kb_id: int, user=Depends(auth.current_user)):
    """某知识库下的文档列表（id + 文件名），供切块预览选择。"""
    services.get_kb(user["id"], kb_id)  # 鉴权
    owner = permissions.kb_owner_id(user["id"], kb_id)
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, filename FROM documents WHERE kb_id=? AND user_id=? AND status='ready' ORDER BY id DESC",
            (kb_id, owner),
        ).fetchall()
    return [{"id": r["id"], "filename": r["filename"]} for r in rows]
