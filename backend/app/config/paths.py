"""项目数据路径与 .env 加载（相对本文件定位，避免受启动 cwd 影响）。"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# 项目内的数据目录（相对本文件定位，避免受启动 cwd 影响）
# 可用 KB_DB_PATH / KB_UPLOAD_DIR 环境变量覆盖（便于测试隔离）
BASE_DIR = Path(__file__).resolve().parents[2]
# .env 路径：默认 backend/.env（本地开发），可用 KB_ENV_FILE 覆盖（如 Docker 下
# 指向统一数据目录 /app/data/config/.env）。这样所有持久化配置集中在一处。
ENV_FILE = Path(os.environ.get("KB_ENV_FILE", str(BASE_DIR / ".env")))
# 先把 .env 载入 os.environ，使下面这些用 os.environ.get 直接读取的变量
# （KB_DATA_DIR / KB_UPLOAD_DIR / KB_DB_PATH，以及 main.py 的 KB_SERVE_FRONTEND /
# KB_FRONTEND_DIST）也能享受 .env 配置。override=False 保证真正的系统环境变量
# 优先级最高（也保证测试脚本在 import 前写入的 os.environ 不被覆盖）。
load_dotenv(ENV_FILE, override=False)
DATA_DIR = Path(os.environ.get("KB_DATA_DIR", str(BASE_DIR / "data")))
UPLOAD_DIR = Path(os.environ.get("KB_UPLOAD_DIR", str(DATA_DIR / "uploads")))
DB_PATH = Path(os.environ.get("KB_DB_PATH", str(DATA_DIR / "kb.sqlite3")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
