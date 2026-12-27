"""检索 / 问答 / 测试历史与问答历史 的网页 REST 路由。"""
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

router = APIRouter(prefix="/api", tags=["qa"])


# ---------- 检索 / 问答 ----------
def _apply_rest_scope(user: dict) -> None:
    """REST 路径：API token 且配置开启时按 token 权限过滤；网页用户不受限。"""
    tid = user.get("tid")
    if tid is not None and settings.restrict_api_token_rest:
        token_scope.apply(user["id"], tid)
    else:
        token_scope.clear_scope()
def _eff_kb_id(kb_id: int | None, kb_ids: list[int] | None, doc_ids: list[int] | None) -> int | None:
    """只勾选了文档、未显式给库时：所选文档同属一个库则回填 kb_id（审计/历史归属该库，库级参数生效）。"""
    if kb_id is not None or kb_ids or not doc_ids:
        return kb_id
    return services.infer_kb_id(doc_ids)


@router.post("/retrieve", response_model=RetrieveOut)
def retrieve(payload: RetrieveIn, user=Depends(auth.current_user)):
    _apply_rest_scope(user)
    return services.retrieve(
        user["id"], _eff_kb_id(payload.kb_id, payload.kb_ids, payload.doc_ids), payload.query,
        payload.top_k, payload.threshold, payload.hybrid, payload.save,
        channel="web", doc_query=payload.doc_query or "", kb_ids=payload.kb_ids,
        doc_ids=payload.doc_ids, embed_profile_id=payload.embed_profile_id,
        rerank=payload.rerank, rerank_profile_id=payload.rerank_profile_id,
        rewrite=payload.rewrite,
    )
@router.post("/ask", response_model=AskOut)
def ask(payload: AskIn, user=Depends(auth.current_user)):
    _apply_rest_scope(user)
    return services.ask(
        user["id"], _eff_kb_id(payload.kb_id, payload.kb_ids, payload.doc_ids), payload.query, payload.top_k,
        payload.threshold, doc_query=payload.doc_query or "", kb_ids=payload.kb_ids,
        doc_ids=payload.doc_ids, embed_profile_id=payload.embed_profile_id,
        qa_profile_id=payload.qa_profile_id,
        rerank=payload.rerank, rerank_profile_id=payload.rerank_profile_id,
        rewrite=payload.rewrite,
    )
@router.get("/kbs/{kb_id}/tests")
def list_tests(
    kb_id: int, page: int = 0, page_size: int = 0, user=Depends(auth.current_user)
):
    if page > 0 or page_size > 0:
        return services.list_tests_paged(user["id"], kb_id, page or 1, page_size or 20)
    return services.list_tests(user["id"], kb_id)
@router.get("/tests/{test_id}")
def get_test(test_id: int, user=Depends(auth.current_user)):
    return services.get_test(user["id"], test_id)
@router.delete("/tests/{test_id}", response_model=OkOut)
def delete_test(test_id: int, user=Depends(auth.current_user)):
    services.delete_test(user["id"], test_id)
    auth.audit(user["id"], "web", "delete_test", str(test_id))
    return OkOut(message="已删除")
@router.get("/kbs/{kb_id}/qa-history")
def list_qa_history(
    kb_id: int, page: int = 1, page_size: int = 20, user=Depends(auth.current_user)
):
    return services.list_qa_history(user["id"], kb_id, page, page_size)
@router.get("/qa-history/{qa_id}")
def get_qa(qa_id: int, user=Depends(auth.current_user)):
    return services.get_qa(user["id"], qa_id)
@router.delete("/qa-history/{qa_id}", response_model=OkOut)
def delete_qa(qa_id: int, user=Depends(auth.current_user)):
    services.delete_qa(user["id"], qa_id)
    auth.audit(user["id"], "web", "delete_qa", str(qa_id))
    return OkOut(message="已删除")
