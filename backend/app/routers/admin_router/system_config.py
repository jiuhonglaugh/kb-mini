"""全局系统配置（仅管理员）：解析沙箱、MCP 访问控制、系统运行参数。"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, mcp_server, runtime_config, sandbox_config
from .common import _admin

router = APIRouter()


# ---------- 解析沙箱配置（仅管理员，全局）----------
@router.get("/sandbox/config")
def sandbox_get_config(admin=Depends(_admin)):
    auth.audit(admin["id"], "web", "sandbox_get_config")
    return sandbox_config.public()


@router.put("/sandbox/config")
def sandbox_save_config(payload: dict, admin=Depends(_admin)):
    try:
        result = sandbox_config.save(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auth.audit(admin["id"], "web", "sandbox_save_config", json.dumps(payload, ensure_ascii=False)[:200])
    return {**result, "scope": "global"}


# ---------- MCP 访问控制（仅管理员，全局，改完即时生效）----------
@router.get("/mcp-access")
def mcp_access_get(admin=Depends(_admin)):
    return mcp_server.mcp_access_state()


@router.put("/mcp-access")
def mcp_access_save(payload: dict, admin=Depends(_admin)):
    try:
        state = mcp_server.save_mcp_access(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    hosts = ",".join(state["extra_hosts"]) or "(空)"
    auth.audit(
        admin["id"], "web", "mcp_access_update",
        f"hosts={hosts[:300]} disable_dns_rebinding={int(state['disable_dns_rebinding'])}",
    )
    return state


# ---------- 系统运行参数（仅管理员；全局热生效、范围校验、留痕可回滚）----------
@router.get("/config")
def system_config_get(admin=Depends(_admin)):
    auth.audit(admin["id"], "web", "sys_config_get")
    return runtime_config.state()


@router.put("/config")
def system_config_save(payload: dict, admin=Depends(_admin)):
    """保存系统参数。请求体：{"values": {"hybrid_alpha": 0.6, ...}}（也兼容直接传裸键值对）"""
    values = payload.get("values") if isinstance(payload, dict) and isinstance(payload.get("values"), dict) else payload
    try:
        result = runtime_config.update(values, admin["id"])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    changed = result.get("changed") or {}
    if changed:
        detail = "; ".join(f"{k}: {v['before']} -> {v['after']}" for k, v in changed.items())
        auth.audit(admin["id"], "web", "sys_config_update", detail[:500])
    return result


@router.post("/config/reset")
def system_config_reset(payload: dict, admin=Depends(_admin)):
    """把若干项恢复为 .env 默认值。请求体：{"keys": ["hybrid_alpha", ...]}"""
    keys = payload.get("keys") if isinstance(payload, dict) else None
    try:
        result = runtime_config.reset(keys or [], admin["id"])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if result.get("changed"):
        auth.audit(admin["id"], "web", "sys_config_reset", ",".join(sorted(result["changed"].keys()))[:500])
    return result


@router.post("/config/rollback")
def system_config_rollback(payload: dict, admin=Depends(_admin)):
    """回滚到某条历史记录之前的状态。请求体：{"id": "<历史记录 id>"}"""
    entry_id = str((payload or {}).get("id") or "").strip()
    if not entry_id:
        raise HTTPException(status_code=400, detail="缺少要回滚的记录 id")
    try:
        result = runtime_config.rollback(entry_id, admin["id"])
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auth.audit(admin["id"], "web", "sys_config_rollback", entry_id)
    return result


@router.get("/config/history")
def system_config_history(admin=Depends(_admin)):
    return {"history": runtime_config.history(30)}


@router.get("/config/export")
def system_config_export(admin=Depends(_admin)):
    """当前最终生效配置快照（密钥脱敏），供排障 / 贴给运维。"""
    auth.audit(admin["id"], "web", "sys_config_export")
    return runtime_config.export_effective()
