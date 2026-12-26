"""MCP 实例与访问控制：FastMCP 单例、白名单热生效、安全页状态快照与保存。"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from .. import sys_config
from ..config import settings
from .security import (
    BUILTIN_ALLOWED_HOSTS,
    _env_extra_hosts,
    _origins_for,
    allowed_hosts_effective,
    dns_rebinding_disabled,
    extra_hosts,
    normalize_extra_hosts,
)


mcp = FastMCP(
    "KB Mini",
    streamable_http_path="/",
    json_response=False,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=not dns_rebinding_disabled(),
        allowed_hosts=allowed_hosts_effective(),
        # Origin 缺省时 SDK 直接放行；这里仍为显式带了 Origin 的客户端补全白名单。
        allowed_origins=_origins_for(allowed_hosts_effective()),
    ),
)


def refresh_security() -> dict:
    """把当前生效的白名单 / 保护开关写入 SDK 传输安全对象：改完即生效，无需重启。

    SDK（mcp 1.30.0）的 TransportSecurityMiddleware 持有上面那个 TransportSecuritySettings
    对象引用，每次请求都重新读取 allowed_hosts / allowed_origins /
    enable_dns_rebinding_protection，因此替换字段值即时生效。
    注意不要重建 FastMCP 实例——那会让已挂载的 mcp_asgi 与现有会话失效。
    """
    ts = mcp.settings.transport_security
    hosts = allowed_hosts_effective()
    ts.allowed_hosts = hosts
    ts.allowed_origins = _origins_for(hosts)
    ts.enable_dns_rebinding_protection = not dns_rebinding_disabled()
    return {"allowed_hosts": hosts, "dns_rebinding_protection": ts.enable_dns_rebinding_protection}


def mcp_access_state() -> dict:
    """「安全 → MCP 访问控制」页面用的状态快照。"""
    return {
        "scope": "global",  # 作用域标记：全局配置，所有用户共用，仅管理员可改
        "mcp_path": getattr(settings, "mcp_path", "/mcp"),
        "builtin_hosts": list(BUILTIN_ALLOWED_HOSTS),
        "extra_hosts": extra_hosts(),
        "effective_hosts": allowed_hosts_effective(),
        "disable_dns_rebinding": dns_rebinding_disabled(),
        "env_default": {
            "extra_hosts": _env_extra_hosts(),
            "disable_dns_rebinding": bool(getattr(settings, "mcp_disable_dns_rebinding", False)),
        },
        "overridden": {
            "allowed_hosts": sys_config.has("mcp_allowed_hosts"),
            "disable_dns_rebinding": sys_config.has("mcp_disable_dns_rebinding"),
        },
        "cidr_supported": True,
        "hot_apply": True,
    }


def save_mcp_access(payload: dict) -> dict:
    """保存白名单与保护开关（仅管理员接口调用）：校验 → 落库 → 立即热生效。"""
    if not isinstance(payload, dict):
        raise ValueError("请求体格式无效")
    patch: dict = {}
    if "allowed_hosts" in payload:
        patch["mcp_allowed_hosts"] = normalize_extra_hosts(payload.get("allowed_hosts"))
    if "disable_dns_rebinding" in payload:
        v = payload.get("disable_dns_rebinding")
        if isinstance(v, str):
            v = v.strip().lower() in ("1", "true", "yes", "on")
        patch["mcp_disable_dns_rebinding"] = bool(v)
    if not patch:
        raise ValueError("没有可保存的修改")
    sys_config.update(patch)
    refresh_security()
    return mcp_access_state()
