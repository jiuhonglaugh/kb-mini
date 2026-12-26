"""团队 / 成员 / 系统能力 / 邀请 / 知识库归属 的 REST 路由（P1）。

授权权边界（两层分离）：
- 平台层（系统管理员）：建团队、授全局系统能力、开关团队「允许创建知识库」、任命团队 owner、接管/转让库所有权。
- 团队层（团队 owner/admin）：管理本团队成员与角色、发邀请码、在本团队开关允许时创建/转入知识库。
- 资源层（团队知识库创建者 owner_id）：管理自己建的库内 ACL/下载开关/Token 范围。
- 建库不再按人逐条授能力：改为团队级开关 teams.allow_kb_create（默认开启，仅系统管理员可改）。
"""
from __future__ import annotations

from fastapi import APIRouter

from .common import _channel, _require_team_admin_or_owner, _team_or_404, _teams_of
from . import capabilities, invites, kb_ownership, members, profiles, teams

router = APIRouter(prefix="/api", tags=["team"])
router.include_router(teams.router)
router.include_router(members.router)
router.include_router(invites.router)
router.include_router(capabilities.router)
router.include_router(kb_ownership.router)
router.include_router(profiles.router)

__all__ = ["router", "_teams_of"]
