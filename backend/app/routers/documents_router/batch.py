"""文档批量操作：批量下载（zip）、批量删除（含评测用例引用保护）、批量重建索引。"""
from __future__ import annotations

import io
import zipfile
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from ... import auth, permissions, scheduler, services, tasks
from ...schemas import BatchIdsIn, OkOut
from .common import _resolve_doc_file

router = APIRouter()


@router.post("/documents/batch-download")
def batch_download_documents(payload: BatchIdsIn, user=Depends(auth.current_user)):
    """批量下载：把选中的源文档打包成 zip 返回。"""
    if not payload.ids:
        raise HTTPException(status_code=400, detail="未选择文档")
    buf = io.BytesIO()
    added = 0
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        used_names: dict[str, int] = {}
        for doc_id in payload.ids:
            try:
                permissions.require_doc_access(user["id"], doc_id, "download")
                doc = services.get_document(user["id"], doc_id)
                fp = _resolve_doc_file(doc, user["id"])
            except HTTPException:
                # 越权跳过时逐条留 denied 审计（补齐既有观察项）
                auth.audit(user["id"], "web", "access_denied",
                           f"batch_download doc={doc_id}", status="denied",
                           resource_type="doc", resource_id=doc_id)
                continue
            name = Path(doc["filename"]).name
            if name in used_names:
                used_names[name] += 1
                stem, ext = (name.rsplit(".", 1) + [""])[:2]
                name = f"{stem}({used_names[name]})" + (f".{ext}" if ext else "")
            else:
                used_names[name] = 1
            zf.write(fp, arcname=name)
            added += 1
    if added == 0:
        raise HTTPException(status_code=404, detail="所选文档均无法下载")
    buf.seek(0)
    zip_name = quote("kb_documents.zip")
    return StreamingResponse(
        buf, media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{zip_name}",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/documents/batch-delete", response_model=OkOut)
def batch_delete_documents(payload: BatchIdsIn, force: bool = False, user=Depends(auth.current_user)):
    """批量删除文档：逐个校验归属后删除；其中被评测用例引用的需 force=1 才一并删除。"""
    if not payload.ids:
        raise HTTPException(status_code=400, detail="未选择文档")
    if not force:
        blocked = []
        for doc_id in payload.ids:
            try:
                refs = services.eval_case_doc_refs(int(doc_id))
            except Exception:  # noqa: BLE001 - 无权限/不存在交给下面逐个删除处理
                refs = []
            if refs:
                blocked.append((int(doc_id), len(refs)))
        if blocked:
            detail = "、".join(f"#{d}（{n} 条用例）" for d, n in blocked[:5])
            raise HTTPException(
                status_code=409,
                detail=(
                    f"选中文档中有 {len(blocked)} 个被评测用例作为期望文档引用：{detail}。"
                    "删除后这些用例的文档判据将失效，建议改用「更新内容」保留文档与历史引用；确需删除请再次确认。"
                ),
            )
    deleted = 0
    for doc_id in payload.ids:
        try:
            services.delete_document(user["id"], doc_id, force=force)
            deleted += 1
        except HTTPException:
            continue
    auth.audit(user["id"], "web", "batch_delete_doc", f"n={deleted}")
    return OkOut(message=f"已删除 {deleted} 个文档")


@router.post("/documents/batch-reindex")
def batch_reindex_documents(payload: BatchIdsIn, user=Depends(auth.current_user)):
    """批量重建索引：异步执行，返回 task_id 供轮询。"""
    if not payload.ids:
        raise HTTPException(status_code=400, detail="未选择文档")
    docs = []
    for doc_id in payload.ids:
        try:
            doc = services.get_document(user["id"], doc_id)
        except HTTPException:
            continue
        if doc["status"] != "ready" or not doc["file_path"]:
            continue
        docs.append({
            "id": doc["id"], "file_path": doc["file_path"],
            "kb_id": doc["kb_id"], "filename": doc["filename"],
        })
    if not docs:
        raise HTTPException(status_code=400, detail="所选文档均不可重建")
    task = tasks.create_task(user["id"], total_files=len(docs), kind="reindex")
    scheduler.submit(
        "reindex",
        lambda: services.batch_reindex(
            task, docs, payload.remove_blank_lines, getattr(payload, "chunk_method_id", None),
            getattr(payload, "chunk_method_map", None), getattr(payload, "parse_method_map", None)),
        title=f"重建索引 {len(docs)} 篇文档",
        owner_id=user["id"], task=task,
    )
    auth.audit(user["id"], "web", "batch_reindex", f"n={len(docs)}")
    return {"task_id": task.id, "total_files": len(docs)}
