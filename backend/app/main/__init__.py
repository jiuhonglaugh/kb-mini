"""应用入口：FastAPI 同时提供 REST API 与 MCP（Streamable HTTP）。

TLS/HTTPS 由外层反向代理负责，本服务只监听内网明文端口。
"""
from __future__ import annotations

import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# PWA 的 Web App Manifest 必须带正确的 MIME（application/manifest+json），
# 否则部分浏览器会拒绝解析 manifest，导致“安装到桌面”不可用。
# 精简版 Linux 镜像（python:3.11-slim）可能没有 /etc/mime.types，这里显式登记一次，幂等。
mimetypes.add_type("application/manifest+json", ".webmanifest")

from .. import embedding
from ..config import settings
from ..database import init_db
from ..mcp_auth import McpAuthMiddleware
from ..mcp_server import mcp
from ..middleware import McpSlashMiddleware
from ..routers import (
    admin_router, audit_router, auth_router, dashboard_router,
    devtools_router, documents_router, eval_router, feedback_router, kb_router, profiles_router,
    qa_router, scope_router, team_router,
)
from .errors import _runtime_error_handler, _unhandled_error_handler
from .frontend import (
    _FRONTEND_DIST,
    _SERVE_FRONTEND,
    _assets,
    _spa_fallback,
    setup as _setup_frontend,
)
from .lifecycle import lifespan, mcp_asgi

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

# ===== 统一错误出口 =====
app.add_exception_handler(RuntimeError, _runtime_error_handler)
app.add_exception_handler(Exception, _unhandled_error_handler)

# /mcp -> /mcp/ 路径规范化 + MCP 层 Token 鉴权（均在路由/mount 之前注册）
# 注意：add_middleware 后进先出，Auth 会包在 Slash 外层
app.add_middleware(McpSlashMiddleware, mcp_path=settings.mcp_path)
app.add_middleware(McpAuthMiddleware, mcp_path=settings.mcp_path)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(kb_router.router)
app.include_router(documents_router.router)
app.include_router(qa_router.router)
app.include_router(devtools_router.router)
app.include_router(admin_router.router)
app.include_router(profiles_router.router)
app.include_router(audit_router.router)
app.include_router(dashboard_router.router)
app.include_router(team_router.router)
app.include_router(eval_router.router)
app.include_router(feedback_router.router)
app.include_router(scope_router.router)


@app.get("/api/health")
def health():
    info = embedding.current_info()
    return {
        "ok": True,
        "embedding": (
            {"model": info.model, "dim": info.dim, "style": info.style} if info else None
        ),
        "qa_enabled": settings.qa_enabled,
    }


# 挂载 MCP（Streamable HTTP）。子应用内部路径设为 "/"，故外部 /mcp 即端点。
app.mount(settings.mcp_path, mcp_asgi, name="mcp")

# ===== 单容器部署：由 FastAPI 托管构建好的 Vue 静态资源 =====
_setup_frontend(app)

__all__ = [
    "app",
    "health",
    "lifespan",
    "mcp_asgi",
    "_runtime_error_handler",
    "_unhandled_error_handler",
    "_SERVE_FRONTEND",
    "_FRONTEND_DIST",
    "_assets",
    "_spa_fallback",
    "init_db",
    "mimetypes",
    "os",
    "asynccontextmanager",
    "Path",
    "FastAPI",
    "CORSMiddleware",
    "FileResponse",
    "JSONResponse",
    "StaticFiles",
    "embedding",
    "settings",
    "mcp",
]
