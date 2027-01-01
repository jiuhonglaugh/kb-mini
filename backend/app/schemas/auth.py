"""认证、用户与 API Token 模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=128)


# 首次初始化管理员（字段与 RegisterIn 相同，语义分开便于前端区分）
class InitIn(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=128)


class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    is_admin: bool
    created_at: str
    disabled: bool = False
    last_login_at: str | None = None
    is_super_admin: bool = False
    created_by: int = 0
    created_by_name: str = ""
    capabilities: list[str] = Field(default_factory=list)  # 全局系统能力 key
    is_readonly: bool = False  # 只读用户：无任何可编辑资源（隐藏解析与切块菜单）


class UserCreateIn(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    is_admin: bool = False
    capabilities: list[dict] = Field(default_factory=list)
    # [{"capability": "team.create", "scope_type": "global", "scope_id": 0}]


class UserUpdateIn(BaseModel):
    """管理员更新用户：禁用状态。"""
    disabled: bool | None = None


class UserPasswordIn(BaseModel):
    password: str = Field(min_length=6, max_length=128)


class ChangePasswordIn(BaseModel):
    """当前用户自行修改密码：需提供旧密码校验。"""
    old_password: str
    new_password: str = Field(min_length=6, max_length=128)


class TokenCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    doc_ids: list[int] = Field(default_factory=list)  # 授权文档白名单；空=无权访问任何文档
    mcp_images: bool = True  # MCP retrieve 命中图片块时是否附原图（image content）


class TokenOut(BaseModel):
    id: int
    name: str
    prefix: str
    created_at: str
    last_used_at: str | None = None
    revoked: bool
    doc_count: int = 0  # 交集后实际有效文档数
    kb_count: int = 0   # 交集后覆盖的知识库数
    team_count: int = 0  # 交集后覆盖的团队数
    stale_count: int = 0  # 因人员权限变更而失效的授权文档数
    query_rewrite: str = "off"  # 服务端问题改写档位：off / fallback / always
    mcp_images: bool = True  # MCP retrieve 命中图片块时是否附原图（image content）


class TokenRewriteIn(BaseModel):
    """更新 Token 的问题改写档位。"""
    mode: str = "off"


class TokenMcpImagesIn(BaseModel):
    """更新 Token 的「MCP 返回原图」开关。"""
    enabled: bool = True


class TokenCreatedOut(TokenOut):
    """仅创建时返回一次明文。"""
    token: str


class TokenPermissionsIn(BaseModel):
    """整表替换某 token 的文档授权。"""
    doc_ids: list[int] = Field(default_factory=list)


class TokenPermissionsOut(BaseModel):
    """token 权限回显：仅为交集后的实际有效范围，另列失效授权供清理。"""
    doc_ids: list[int]
    docs: list[dict] = Field(default_factory=list)  # [{doc_id, filename, kb_id, kb_name, team_id, team_name}]
    stale_doc_ids: list[int] = Field(default_factory=list)
    stale_docs: list[dict] = Field(default_factory=list)
    team_ids: list[int] = Field(default_factory=list)
    team_count: int = 0
    kb_count: int = 0
