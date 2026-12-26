"""全局配置：全部通过环境变量 / .env 覆盖，代码里只给默认值。"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .paths import BASE_DIR, DATA_DIR, DB_PATH, ENV_FILE, UPLOAD_DIR
from .settings import Settings, get_settings, settings

__all__ = [
    "BASE_DIR",
    "DATA_DIR",
    "DB_PATH",
    "ENV_FILE",
    "UPLOAD_DIR",
    "Settings",
    "get_settings",
    "settings",
    "os",
    "lru_cache",
    "Path",
    "load_dotenv",
    "Field",
    "BaseSettings",
    "SettingsConfigDict",
]
