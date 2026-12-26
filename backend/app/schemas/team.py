"""团队知识库与 ACL 授权模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class TeamCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    default_kb_access: str = "read"


class TeamUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    default_kb_access: str | None = None
    allow_kb_create: bool | None = None


class TeamMemberIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    role: str = "viewer"


class TeamMemberRoleIn(BaseModel):
    role: str


class TeamInviteIn(BaseModel):
    max_uses: int = Field(default=10, ge=1, le=1000)
    expires_days: int = Field(default=7, ge=1, le=365)


class TeamJoinIn(BaseModel):
    code: str = Field(min_length=4, max_length=64)


class CapabilitiesIn(BaseModel):
    capabilities: list[dict] = Field(default_factory=list)
    # [{"capability": "team.create", "scope_type": "global", "scope_id": 0}]


class KBAclItemIn(BaseModel):
    user_id: int
    access_level: str = "read"
    allow_download: bool | None = None


class KBAclIn(BaseModel):
    items: list[KBAclItemIn] = Field(default_factory=list)


class DocAclIn(BaseModel):
    user_id: int  # 被授权人
    access_level: str = "read"
    allow_download: bool | None = None


class BatchDocAclIn(BaseModel):
    doc_ids: list[int]
    user_id: int  # 被授权人
    access_level: str = "read"
    allow_download: bool | None = None


class KBOwnershipIn(BaseModel):
    to_user_id: int
    reason: str = ""
