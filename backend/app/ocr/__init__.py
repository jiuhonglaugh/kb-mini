"""OCR：本地模型仓库（清单 / 下载 / 校验 / 卸载）、可用性测试、推理与入库识别。"""
from __future__ import annotations

from .catalog import MODELS, get_model, list_public
from .gpu_env import probe as probe_gpu
from .ingest import apply_docx_images, apply_ocr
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
    "apply_ocr",
    "apply_docx_images",
    "probe_gpu",
]
