"""Pydantic 请求/响应模型（按业务域拆分为子模块，全量再导出保持调用方零改动）。"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from .auth import (
    ChangePasswordIn,
    InitIn,
    LoginIn,
    RegisterIn,
    TokenCreatedOut,
    TokenCreateIn,
    TokenMcpImagesIn,
    TokenOut,
    TokenPermissionsIn,
    TokenPermissionsOut,
    TokenRewriteIn,
    UserCreateIn,
    UserOut,
    UserPasswordIn,
    UserUpdateIn,
)
from .devtools import (
    ChunkDevIn,
    ChunkMethodGroupIn,
    ChunkMethodGroupOut,
    ChunkMethodIn,
    ChunkMethodOut,
    ChunkPreviewIn,
    ParseDevIn,
    ParseMethodGroupIn,
    ParseMethodGroupOut,
    ParseMethodIn,
)
from .knowledge import (
    BatchIdsIn,
    ChunkEditIn,
    KBCreateIn,
    KBOut,
    KBUpdateIn,
    NameConflictsIn,
    ReindexIn,
)
from .retrieval import (
    AskIn,
    AskOut,
    OkOut,
    RetrieveIn,
    RetrievedItem,
    RetrieveOut,
    TestRecordOut,
)
from .settings import (
    LLMModelsIn,
    LLMTestIn,
    ProfileIn,
    ProfileTestIn,
)
from .team import (
    BatchDocAclIn,
    CapabilitiesIn,
    DocAclIn,
    KBAclIn,
    KBAclItemIn,
    KBOwnershipIn,
    TeamCreateIn,
    TeamInviteIn,
    TeamJoinIn,
    TeamMemberIn,
    TeamMemberRoleIn,
    TeamUpdateIn,
)

__all__ = [
    "RegisterIn", "InitIn", "LoginIn", "UserOut", "UserCreateIn", "UserUpdateIn",
    "UserPasswordIn", "ChangePasswordIn", "TokenCreateIn", "TokenOut",
    "TokenCreatedOut", "TokenPermissionsIn", "TokenPermissionsOut", "TokenRewriteIn", "TokenMcpImagesIn",
    "KBCreateIn", "KBOut", "KBUpdateIn", "ChunkEditIn",
    "RetrieveIn", "RetrievedItem", "RetrieveOut", "AskIn", "AskOut",
    "TestRecordOut", "OkOut",
    "LLMModelsIn", "LLMTestIn",
    "ChunkPreviewIn", "ChunkDevIn", "ParseDevIn",
    "ChunkMethodIn", "ChunkMethodGroupIn", "ChunkMethodGroupOut",
    "ParseMethodIn", "ParseMethodGroupIn", "ParseMethodGroupOut", "ChunkMethodOut",
    "ReindexIn", "BatchIdsIn", "NameConflictsIn",
    "ProfileIn", "ProfileTestIn",
    "TeamCreateIn", "TeamUpdateIn", "TeamMemberIn", "TeamMemberRoleIn",
    "TeamInviteIn", "TeamJoinIn", "CapabilitiesIn",
    "KBAclItemIn", "KBAclIn", "DocAclIn", "BatchDocAclIn", "KBOwnershipIn",
]
