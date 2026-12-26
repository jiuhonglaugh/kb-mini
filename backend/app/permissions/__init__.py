"""团队知识库权限判定（唯一收口）。

设计原则：
- 用户身份永远来自凭证；权限只从这里判定，REST / MCP / 网页三条链路共用。
- 两层分离：管理员管「准入」（建团队、授系统能力、分配团队角色、接管库）；
  团队知识库创建者（owner_id）管「自己建的库」的全部授权（库级/文档级 ACL、下载开关）。
- 个人库（team_id IS NULL）只有创建者可见，完全兼容旧版行为。
- P1 数据归属约定：团队库的 documents/chunks.user_id 统一记为库的 user_id（创建者），
  从而复用既有的 user_id 强制过滤；上传者归属留痕在 P2 通过 uploaded_by 补充。

模块划分：
- common   ：请求级缓存、档位/角色常量、norm_level/min_level/is_admin 等小工具、_deny 拒绝审计
- users    ：只读用户、系统能力（CAPABILITIES）、可管理/审计可见用户树、团队角色查询
- kb_access：可见/可访问库、有效档位计算（_kb_access/_action_allowed/effective_access）、
              库级与文档级强制判定、effective_doc_ids、库授权管理权
- scopes   ：空间维度（personal / team:<id> / all）解析、审计 WHERE 条件、空间内库与活动用户、全局空间选择器
- matrix   ：权限总览矩阵与当前用户角色快照

对外仍通过 `from app import permissions` / `permissions.xxx` 统一引用，导出名与拆分前一致。
"""
from __future__ import annotations

from .common import (
    CAPABILITIES,
    LEVELS,
    RANK,
    ROLE_FLOOR_LEVEL,
    ROLE_MAX_LEVEL,
    TEAM_ROLES,
    _cached,
    _channel,
    _deny,
    _perm_cache,
    clear_cache,
    is_admin,
    is_super_admin,
    min_level,
    norm_level,
)
from .users import (
    _descendant_user_ids,
    audit_visible_user_ids,
    can_create_team_kb,
    can_manage_user,
    get_team,
    get_team_role,
    global_capabilities,
    has_capability,
    is_readonly_user,
    managed_user_ids,
    require_capability,
    require_developer,
    require_team_kb_create,
    team_allows_kb_create,
)
from .kb_access import (
    _action_allowed,
    _compute_accessible_kb_ids,
    _compute_effective_doc_ids,
    _compute_visible_kb_ids,
    _denied_status,
    _kb_access,
    accessible_kb_ids,
    can_manage_kb_acl,
    effective_access,
    effective_doc_ids,
    kb_owner_id,
    require_doc_access,
    require_kb_access,
    require_manage_kb_acl,
    visible_kb_ids,
)
from .scopes import (
    audit_scope_clause,
    common_team_id,
    default_scope,
    resolve_scope,
    scope_activity_user_ids,
    scope_kb_ids,
    scope_options,
)
from .matrix import (
    MATRIX_COLUMNS,
    MATRIX_NOTES,
    MATRIX_ROWS,
    _row,
    permission_matrix,
)

__all__ = [
    "CAPABILITIES", "LEVELS", "RANK", "ROLE_FLOOR_LEVEL", "ROLE_MAX_LEVEL", "TEAM_ROLES",
    "_cached", "_channel", "_deny", "_perm_cache", "clear_cache",
    "is_admin", "is_super_admin", "min_level", "norm_level",
    "_descendant_user_ids", "audit_visible_user_ids", "can_create_team_kb", "can_manage_user",
    "get_team", "get_team_role", "global_capabilities", "has_capability", "is_readonly_user",
    "managed_user_ids", "require_capability", "require_developer", "require_team_kb_create",
    "team_allows_kb_create",
    "_action_allowed", "_compute_accessible_kb_ids", "_compute_effective_doc_ids",
    "_compute_visible_kb_ids", "_denied_status", "_kb_access", "accessible_kb_ids",
    "can_manage_kb_acl", "effective_access", "effective_doc_ids", "kb_owner_id",
    "require_doc_access", "require_kb_access", "require_manage_kb_acl", "visible_kb_ids",
    "audit_scope_clause", "common_team_id", "default_scope", "resolve_scope",
    "scope_activity_user_ids", "scope_kb_ids", "scope_options",
    "MATRIX_COLUMNS", "MATRIX_NOTES", "MATRIX_ROWS", "_row", "permission_matrix",
]
