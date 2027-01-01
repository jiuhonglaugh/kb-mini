"""文档列表 / 上传导入（单文件、批量、ZIP）与后台任务查询、取消。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from ... import auth, importer, permissions, scheduler, services, tasks
from ...schemas import NameConflictsIn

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


@router.post("/kbs/{kb_id}/documents/name-conflicts")
def check_name_conflicts(kb_id: int, payload: NameConflictsIn, user=Depends(auth.current_user)):
    """上传前同名检测：返回与库内已有文档同名的文件清单，供前端确认是否覆盖更新。"""
    conflicts = services.find_name_conflicts(user["id"], kb_id, payload.names)
    return {"conflicts": conflicts, "total": len(conflicts)}


@router.post("/kbs/{kb_id}/documents", status_code=201)
def upload_document(
    kb_id: int, file: UploadFile = File(...),
    remove_blank_lines: bool = Form(False),
    method_id: str = Form(""),
    overwrite: bool = Form(False),
    user=Depends(auth.current_user),
):
    data = file.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="空文件")
    doc = services.add_document(
        user["id"], kb_id, file.filename or "untitled", data,
        remove_blank_lines=remove_blank_lines,
        method_id_override=(method_id or None),
        overwrite=overwrite,
    )
    auth.audit(user["id"], "web", "upload_doc", f"kb={kb_id} {file.filename}")
    return doc


@router.post("/kbs/{kb_id}/documents/batch")
def upload_documents_batch(
    kb_id: int, files: list[UploadFile] = File(...),
    remove_blank_lines: bool = Form(False),
    method_id: str = Form(""),
    overwrite: bool = Form(False),
    user=Depends(auth.current_user),
):
    """批量上传：立即返回 task_id，后台线程向量化，前端轮询进度。

    overwrite=1 时同名文档覆盖更新原文档内容（保留 doc_id）；否则同名文件按失败明细返回。
    """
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
    # 批量上传先整体校验类型：有不支持的整批拒绝并列出原因，避免部分文件"上传成功却没内容"
    bad = []
    for name, data in payloads:
        reason = services.validate_upload(name, data)
        if reason:
            bad.append(f"{name}：{reason}")
    if bad:
        shown = "；".join(bad[:3]) + (f"；等共 {len(bad)} 个文件" if len(bad) > 3 else "")
        raise HTTPException(status_code=400, detail=f"以下文件无法上传：{shown}")
    task = tasks.create_task(user["id"], total_files=len(payloads))
    scheduler.submit(
        "ingest",
        lambda: services.batch_ingest(task, kb_id, payloads, remove_blank_lines, (method_id or None), overwrite=overwrite),
        title=f"{kb['name']}：上传入库 {len(payloads)} 个文件",
        owner_id=user["id"], task=task,
    )
    auth.audit(user["id"], "web", "batch_upload", f"kb={kb_id} n={len(payloads)} overwrite={int(bool(overwrite))}")
    return {"task_id": task.id, "total_files": len(payloads)}


@router.post("/kbs/{kb_id}/import/zip")
def import_zip(
    kb_id: int, file: UploadFile = File(...),
    include_path: bool = Form(True),
    strip_root: bool = Form(True),
    remove_blank_lines: bool = Form(False),
    method_id: str = Form(""),
    overwrite: bool = Form(False),
    user=Depends(auth.current_user),
):
    """ZIP 批量导入：解压后复用 batch_ingest 后台向量化，返回 task_id 与跳过明细。

    overwrite=1 时压缩包内与库内同名的文档覆盖更新原文档内容（保留 doc_id）。
    """
    kb = services.get_kb(user["id"], kb_id)
    permissions.require_kb_access(user["id"], kb_id, "edit")
    payloads, skipped = importer.parse_zip(
        file.file.read(), include_path=include_path, strip_root=strip_root
    )
    task = tasks.create_task(user["id"], total_files=len(payloads), kind="import")
    task.skipped = skipped
    scheduler.submit(
        "import",
        lambda: services.batch_ingest(task, kb_id, payloads, remove_blank_lines, (method_id or None), overwrite=overwrite),
        title=f"{kb['name']}：ZIP 导入 {len(payloads)} 个文件",
        owner_id=user["id"], task=task,
    )
    auth.audit(user["id"], "web", "batch_import",
               f"kb={kb_id} n={len(payloads)} skip={len(skipped)} overwrite={int(bool(overwrite))}", kb_id=kb_id)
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
