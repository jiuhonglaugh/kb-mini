"""切块方法（内置 + 个人 + 团队共享）及其分组的增删改查路由。"""
from __future__ import annotations

from fastapi import Depends

from ... import auth, permissions, services
from ...schemas import ChunkMethodGroupIn, ChunkMethodIn, OkOut
from .common import router


@router.get("/chunk-methods")
def list_chunk_methods(team_id: int | None = None, user=Depends(auth.current_user)):
    """内置 + 个人方法 + 我已加入团队的共享方法（带 scope / team_id / team_name / can_edit）。"""
    return {
        "methods": services.list_chunk_methods(user["id"], team_id=team_id),
        "scopes": services.method_scopes(user["id"]),
    }


@router.get("/chunk-methods/{method_id}/affected-documents")
def chunk_method_affected_documents(method_id: str, user=Depends(auth.current_user)):
    """提交新代码后受影响（仍用旧版本切块产物 / 绑定在该方法上）的文档，供提示并一键重建。"""
    return services.affected_documents(user["id"], method_id, "chunk")


@router.post("/chunk-methods")
def save_chunk_method(payload: ChunkMethodIn, user=Depends(auth.current_user)):
    permissions.require_developer(user, "chunk_method_save")
    m = services.save_chunk_method(user["id"], payload.model_dump())
    auth.audit(user["id"], "web", "chunk_method_commit" if payload.commit else "chunk_method_save", payload.id)
    return m


@router.delete("/chunk-methods/{method_id}")
def delete_chunk_method(method_id: str, user=Depends(auth.current_user)):
    permissions.require_developer(user, "chunk_method_delete")
    services.delete_chunk_method(user["id"], method_id)
    auth.audit(user["id"], "web", "chunk_method_delete", method_id)
    return OkOut(message="已删除")


@router.post("/chunk-methods/{method_id}/default")
def set_default_chunk_method(method_id: str, user=Depends(auth.current_user)):
    permissions.require_developer(user, "chunk_method_default")
    services.set_default_chunk_method(user["id"], method_id)
    auth.audit(user["id"], "web", "chunk_method_set_default", method_id)
    return OkOut(message="已设为默认切块方法")


@router.post("/chunk-methods/default")
def clear_default_chunk_method(user=Depends(auth.current_user)):
    permissions.require_developer(user, "chunk_method_default")
    services.set_default_chunk_method(user["id"], "")
    auth.audit(user["id"], "web", "chunk_method_clear_default", "")
    return OkOut(message="已取消默认切块方法")


@router.get("/chunk-method-groups")
def list_chunk_method_groups(user=Depends(auth.current_user)):
    return {"groups": services.list_chunk_method_groups(user["id"])}


@router.post("/chunk-method-groups")
def save_chunk_method_group(payload: ChunkMethodGroupIn, user=Depends(auth.current_user)):
    permissions.require_developer(user, "chunk_group_save")
    return services.save_chunk_method_group(user["id"], payload.model_dump())


@router.delete("/chunk-method-groups/{group_id}")
def delete_chunk_method_group(group_id: str, user=Depends(auth.current_user)):
    permissions.require_developer(user, "chunk_group_delete")
    services.delete_chunk_method_group(user["id"], group_id)
    auth.audit(user["id"], "web", "chunk_method_group_delete", group_id)
    return OkOut(message="已删除空分组")
