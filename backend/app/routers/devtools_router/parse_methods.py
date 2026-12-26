"""解析方法（内置 + 个人 + 团队共享）及其分组的增删改查路由。"""
from __future__ import annotations

from fastapi import Depends

from ... import auth, permissions, services
from ...schemas import OkOut, ParseMethodGroupIn, ParseMethodIn
from .common import router


@router.get("/parse-methods")
def list_parse_methods(team_id: int | None = None, user=Depends(auth.current_user)):
    """内置 + 个人方法 + 我已加入团队的共享方法（带 scope / team_id / team_name / can_edit）。"""
    return {
        "methods": services.list_parse_methods(user["id"], team_id=team_id),
        "scopes": services.method_scopes(user["id"]),
    }


@router.get("/parse-methods/{method_id}/affected-documents")
def parse_method_affected_documents(method_id: str, user=Depends(auth.current_user)):
    """解析方法保存新代码后受影响的文档，供提示并一键重建。"""
    return services.affected_documents(user["id"], method_id, "parse")


@router.post("/parse-methods")
def save_parse_method(payload: ParseMethodIn, user=Depends(auth.current_user)):
    permissions.require_developer(user, "parse_method_save")
    m = services.save_parse_method(user["id"], payload.model_dump())
    auth.audit(user["id"], "web", "parse_method_commit" if payload.commit else "parse_method_save", payload.id)
    return m


@router.delete("/parse-methods/{method_id}")
def delete_parse_method(method_id: str, user=Depends(auth.current_user)):
    permissions.require_developer(user, "parse_method_delete")
    services.delete_parse_method(user["id"], method_id)
    auth.audit(user["id"], "web", "parse_method_delete", method_id)
    return OkOut(message="已删除")


@router.post("/parse-methods/{method_id}/default")
def set_default_parse_method(method_id: str, user=Depends(auth.current_user)):
    permissions.require_developer(user, "parse_method_default")
    services.set_default_parse_method(user["id"], method_id)
    auth.audit(user["id"], "web", "parse_method_set_default", method_id)
    return OkOut(message="已设为默认解析方法")


@router.post("/parse-methods/default")
def clear_default_parse_method(user=Depends(auth.current_user)):
    permissions.require_developer(user, "parse_method_default")
    services.set_default_parse_method(user["id"], "")
    auth.audit(user["id"], "web", "parse_method_clear_default", "")
    return OkOut(message="已取消默认解析方法")


@router.get("/parse-method-groups")
def list_parse_method_groups(user=Depends(auth.current_user)):
    return {"groups": services.list_parse_method_groups(user["id"])}


@router.post("/parse-method-groups")
def save_parse_method_group(payload: ParseMethodGroupIn, user=Depends(auth.current_user)):
    permissions.require_developer(user, "parse_group_save")
    return services.save_parse_method_group(user["id"], payload.model_dump())


@router.delete("/parse-method-groups/{group_id}")
def delete_parse_method_group(group_id: str, user=Depends(auth.current_user)):
    permissions.require_developer(user, "parse_group_delete")
    services.delete_parse_method_group(user["id"], group_id)
    auth.audit(user["id"], "web", "parse_method_group_delete", group_id)
    return OkOut(message="已删除空分组")
