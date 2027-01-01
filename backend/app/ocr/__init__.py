"""OCR 本地模型仓库与接口：清单 / 下载进度 / 取消 / 卸载 / 可用性测试。"""
from __future__ import annotations

from .catalog import MODELS, get_model, list_public
from .service import test_ocr
from .store import (
    cancel_download,
    installed_info,
    is_installed,
    list_models,
    model_dir,
    models_root,
    remove_model,
    start_download,
)

__all__ = [
    "MODELS", "get_model", "list_public",
    "list_models", "start_download", "cancel_download", "remove_model",
    "is_installed", "installed_info", "model_dir", "models_root",
    "test_ocr",
]
