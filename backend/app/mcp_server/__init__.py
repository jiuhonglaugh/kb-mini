"""MCP Server：Streamable HTTP，面向内网，API Token 鉴权。

安全要点：
- 身份只从 Authorization / X-API-Key 里的 Token 解析，工具参数绝不接收 user_id。
- 所有查询走 services 层，强制按当前用户过滤，A 用户无法访问 B 的数据。
- 每次工具调用写审计日志。

模块划分：
- security：主机白名单校验（含 CIDR）与 SDK TransportSecurityMiddleware 补丁
- access  ：FastMCP 单例、白名单热生效、安全页状态快照与保存
- tools   ：Token 上下文解析与 6 个 MCP 工具注册（import 时完成注册）

对外仍通过 `from app import mcp_server` / `mcp_server.mcp` 统一引用，导出名与拆分前一致。
"""
from __future__ import annotations

from .security import (
    BUILTIN_ALLOWED_HOSTS,
    MAX_EXTRA_HOSTS,
    _CIDR_HINT,
    _HOST_CHARS,
    _canonical_cidr,
    _check_host,
    _cidr_net_port,
    _dedupe,
    _env_extra_hosts,
    _has_port,
    _host_matches_cidr,
    _ip_matches_cidr,
    _origin_matches_cidr,
    _origins_for,
    _sdk_validate_host,
    _sdk_validate_origin,
    _split_host_port,
    _split_raw,
    allowed_hosts_effective,
    dns_rebinding_disabled,
    extra_hosts,
    logger,
    normalize_extra_hosts,
)
from .access import mcp, mcp_access_state, refresh_security, save_mcp_access
from .tools import (
    _ip,
    _user_from_ctx,
    get_chunks,
    get_document,
    list_documents,
    list_knowledge_bases,
    retrieve,
    submit_feedback,
)

__all__ = [
    "logger", "BUILTIN_ALLOWED_HOSTS", "MAX_EXTRA_HOSTS", "_HOST_CHARS",
    "_split_raw", "_dedupe", "_CIDR_HINT", "_canonical_cidr", "_cidr_net_port",
    "_split_host_port", "_ip_matches_cidr", "_host_matches_cidr", "_origin_matches_cidr",
    "_sdk_validate_host", "_sdk_validate_origin", "_check_host", "_has_port",
    "normalize_extra_hosts", "_env_extra_hosts", "extra_hosts",
    "allowed_hosts_effective", "dns_rebinding_disabled", "_origins_for",
    "mcp", "refresh_security", "mcp_access_state", "save_mcp_access",
    "_user_from_ctx", "_ip",
    "list_knowledge_bases", "list_documents", "retrieve", "get_document",
    "get_chunks", "submit_feedback",
]
