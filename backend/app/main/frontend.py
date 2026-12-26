"""单容器部署：由 FastAPI 托管构建好的 Vue 静态资源。"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# 开发模式下 frontend/dist 不存在或 KB_SERVE_FRONTEND=0 时不启用，交给 Vite dev server。
# 前端使用相对路径 /api（同源），因此静态页与后端放在同一端口即可，无需反向代理。
_SERVE_FRONTEND = os.environ.get("KB_SERVE_FRONTEND", "1") != "0"
# Docker 内默认挂载点 /app/frontend/dist；本地开发为 ../frontend/dist
# 原 app/main.py 为 parents[2]；包化后 app/main/frontend.py 需 parents[3] 才指向 kb-app。
_FRONTEND_DIST = Path(os.environ.get("KB_FRONTEND_DIST", str(Path(__file__).resolve().parents[3] / "frontend" / "dist")))

_assets = _FRONTEND_DIST / "assets"


def _spa_fallback(full_path: str):
    # 未匹配的 API 路径返回 JSON 404，不要把接口错误伪装成 HTML 首页
    if full_path == "api" or full_path.startswith("api/"):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    # 已存在的真实静态文件（favicon、logo 等）优先原样返回
    candidate = (_FRONTEND_DIST / full_path).resolve()
    try:
        candidate.relative_to(_FRONTEND_DIST.resolve())
    except ValueError:
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    if candidate.is_file():
        return FileResponse(str(candidate))
    # 其余交给前端路由（History 模式），返回 index.html
    index = _FRONTEND_DIST / "index.html"
    if index.is_file():
        return FileResponse(str(index))
    return JSONResponse({"detail": "Not Found"}, status_code=404)


def setup(app: FastAPI) -> None:
    if not (_SERVE_FRONTEND and _FRONTEND_DIST.is_dir()):
        return
    if _assets.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets)), name="assets")
    app.add_api_route("/{full_path:path}", _spa_fallback, include_in_schema=False)
