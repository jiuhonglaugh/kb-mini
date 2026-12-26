"""切块 / 解析方法管理与自定义代码工作台（chunk-dev / parse-dev）的共享路由对象。"""
from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["devtools"])
