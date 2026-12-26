"""数据清理（仅管理员，全局配置）。"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, cleanup
from .common import _admin

router = APIRouter()


@router.get("/cleanup/overview")
def cleanup_overview(admin=Depends(_admin)):
    auth.audit(admin["id"], "web", "cleanup_overview")
    return cleanup.overview()


@router.get("/cleanup/config")
def cleanup_get_config(admin=Depends(_admin)):
    return {**cleanup.get_config(), "scope": "global"}


@router.put("/cleanup/config")
def cleanup_save_config(payload: dict, admin=Depends(_admin)):
    try:
        result = cleanup.save_config(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auth.audit(admin["id"], "web", "cleanup_config", json.dumps(payload, ensure_ascii=False)[:200])
    return {**result, "scope": "global"}


@router.post("/cleanup/preview")
def cleanup_preview(admin=Depends(_admin)):
    return cleanup.preview()


@router.post("/cleanup/run")
def cleanup_run(admin=Depends(_admin)):
    result = cleanup.run(operator=admin["username"], trigger="manual")
    return result
