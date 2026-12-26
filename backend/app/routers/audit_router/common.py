"""审计日志路由共用的路由对象、访问校验与日期归一化（原 audit_router.py 头部提取）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ... import auth, permissions

router = APIRouter(prefix="/api/audit", tags=["audit"])


def _require_audit_access(user=Depends(auth.current_user)):
    """审计日志访问校验：管理员，或被管理员授予 audit.view 能力的用户。"""
    permissions.require_capability(user, "audit.view")
    return user


def _normalize_date(value: str, end: bool = False) -> str:
    """统一成 SQLite datetime('now') 的 'YYYY-MM-DD HH:MM:SS' 便于字符串比较。

    兼容三种输入：
    - YYYY-MM-DD          补全到当天 00:00:00 / 23:59:59
    - YYYY-MM-DDTHH:MM    补秒到 :00 / :59
    - YYYY-MM-DDTHH:MM:SS 仅把 T 换成空格（datetime-local step=1）
    """
    s = value.strip().replace("T", " ")
    if len(s) <= 10:
        return s[:10] + (" 23:59:59" if end else " 00:00:00")
    if len(s) == 16:  # YYYY-MM-DD HH:MM
        return s + (":59" if end else ":00")
    return s
