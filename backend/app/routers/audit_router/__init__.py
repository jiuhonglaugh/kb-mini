"""审计日志查询（原 audit_router.py 按域拆包）。

受控权限，需管理员授予 audit.view（管理员天然可用）：
- 访问控制：管理员或被授予 audit.view 的用户才能访问审计页面与接口，其他用户 403；
- 数据范围：默认仅看自己的记录；父用户（创建者的 created_by 树）可指定自己创建的子用户查询（含多级）；
  管理员可看全部并按用户筛选；空间维度（个人 / 团队 / 全部）仅做范围收敛，全部（all）仅管理员可用。

- `common.py`：共享 `router`（前缀 `/api/audit`）、访问校验依赖与日期归一化
- `meta.py`：动作字典、可筛选空间维度、可筛选用户列表
- `logs.py`：分页查询审计日志、单条召回明细
"""
from __future__ import annotations

from .common import _normalize_date, _require_audit_access, router
from . import meta, logs

# 子模块导入即完成路由注册（按原顺序）；再导出原有处理函数，调用方零改动
from .meta import audit_action_dict, list_audit_scopes, list_audit_users
from .logs import _row_visible, get_audit_log_detail, list_audit_logs

__all__ = [
    "router",
    "audit_action_dict",
    "list_audit_scopes",
    "list_audit_users",
    "list_audit_logs",
    "get_audit_log_detail",
    "_require_audit_access",
    "_normalize_date",
    "_row_visible",
]
