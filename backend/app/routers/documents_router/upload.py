"""文档列表 / 上传导入（单文件、批量、ZIP）与后台任务查询、取消。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ... import auth, importer, permissions, scheduler, services, tasks

router = APIRouter()


@router.get("/kbs/{kb_id}/documents")
def list_documents(
    kb_id: int, page: int = 0, page_size: int = 0,
    keyword: str | None = None, status: str | None = None,
    user=Depends(auth.current_user),
):
    # 传了 page/page_size 则分页返回，否则保持原样（兼容 MCP 与旧前端）
    auth.audit(user["id"], "web", "list_docs", f"kb={kb_id}")
    if page > 0 or page_size > 0:
        return services.list_documents_paged(
            user["id"], kb_id, page or 1, page_size or 20, keyword=keyword, status=status
        )
    return services.list_documents(user["id"], kb_id)


@router.post("/kbs/{kb_id}/documents", status_code=201)
def upload_document(
    kb_id: int, file: UploadFile = File(...),
    remove_blank_lines: bool = Form(False),
    method_id: str = Form(""),
    user=Depends(auth.current_user),
):
    data = file.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="空文件")
    doc = services.add_document(
        user["id"], kb_id, file.filename or "untitled", data,
        remove_blank_lines=remove_blank_lines,
        method_id_override=(method_id or None),
    )
    auth.audit(user["id"], "web", "upload_doc", f"kb={kb_id} {file.filename}")
    return doc


@router.post("/kbs/{kb_id}/documents/batch")
def upload_documents_batch(
    kb_id: int, files: list[UploadFile] = File(...),
    remove_blank_lines: bool = Form(False),
    method_id: str = Form(""),
    user=Depends(auth.current_user),
):
    """批量上传：立即返回 task_id，后台线程向量化，前端轮询进度。"""
    kb = services.get_kb(user["id"], kb_id)  # 鉴权 + 存在性
    if not files:
        raise HTTPException(status_code=400, detail="未选择文件")
    payloads = []
    for f in files:
        data = f.file.read()
        if data:
            payloads.append((f.filename or "untitled", data))
    if not payloads:
        raise HTTPException(status_code=400, detail="文件均为空")
    task = tasks.create_task(user["id"], total_files=len(payloads))
    scheduler.submit(
        "ingest",
        lambda: services.batch_ingest(task, kb_id, payloads, remove_blank_lines, (method_id or None)),
        title=f"{kb['name']}：上传入库 {len(payloads)} 个文件",
        owner_id=user["id"], task=task,
    )
    auth.audit(user["id"], "web", "batch_upload", f"kb={kb_id} n={len(payloads)}")
    return {"task_id": task.id, "total_files": len(payloads)}


@router.post("/kbs/{kb_id}/import/zip")
def import_zip(
    kb_id: int, file: UploadFile = File(...),
    include_path: bool = Form(True),
    strip_root: bool = Form(True),
    remove_blank_lines: bool = Form(False),
    method_id: str = Form(""),
    user=Depends(auth.current_user),
):
    """ZIP 批量导入：解压后复用 batch_ingest 后台向量化，返回 task_id 与跳过明细。"""
    kb = services.get_kb(user["id"], kb_id)
    permissions.require_kb_access(user["id"], kb_id, "edit")
    payloads, skipped = importer.parse_zip(
        file.file.read(), include_path=include_path, strip_root=strip_root
    )
    task = tasks.create_task(user["id"], total_files=len(payloads), kind="import")
    task.skipped = skipped
    scheduler.submit(
        "import",
        lambda: services.batch_ingest(task, kb_id, payloads, remove_blank_lines, (method_id or None)),
        title=f"{kb['name']}：ZIP 导入 {len(payloads)} 个文件",
        owner_id=user["id"], task=task,
    )
    auth.audit(user["id"], "web", "batch_import",
               f"kb={kb_id} n={len(payloads)} skip={len(skipped)}", kb_id=kb_id)
    return {"task_id": task.id, "total_files": len(payloads), "skipped": skipped}


@router.get("/tasks/{task_id}")
def get_task(task_id: str, user=Depends(auth.current_user)):
    t = tasks.get_task(task_id, user["id"])
    if t is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return t.snapshot()


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: str, user=Depends(auth.current_user)):
    """请求中止后台任务（上传/重建）：仅所有者、且仍在运行时生效。"""
    ok = tasks.request_cancel(task_id, user["id"])
    if ok:
        # 仍在统一调度器队列里排队的，直接标记取消，不用等轮到它
        scheduler.cancel_queued_for_task(task_id, user["id"])
    if not ok:
        raise HTTPException(status_code=404, detail="任务不存在或已结束")
    auth.audit(user["id"], "web", "cancel_task", task_id)
    return {"ok": True, "message": "已请求停止"}
