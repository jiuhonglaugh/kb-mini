"""OCR：本地模型仓库（清单 / 下载 / 校验 / 卸载）、可用性测试、推理与入库识别。

本地 OCR 推理（rapidocr + onnxruntime）只在「完整版（full / latest）」镜像里安装；
精简版（slim）镜像只保留远程视觉接口能力，用 :func:`local_runtime` 探测当前进程是否具备本地推理能力。
"""
from __future__ import annotations

from .catalog import MODELS, get_model, list_public
from .gpu_env import activate as activate_gpu_libs, probe as probe_gpu
from .gpu_install import (
    cancel_install as gpu_cancel_install,
    install_status as gpu_install_status,
    request_uninstall as gpu_uninstall,
    schedule_restart as restart_service,
    start_install as gpu_start_install,
)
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


def local_runtime() -> dict:
    """当前进程能否跑本地 OCR 推理：{"available": bool, "reason": str}。

    精简版（slim）镜像没装 rapidocr / onnxruntime / Pillow 时 available=False，
    reason 是可读原因（前端据此禁用本地引擎选项，接口层据此拒绝模型下载）。
    """
    from .infer import runtime_status

    ok, reason = runtime_status()
    return {"available": ok, "reason": reason}


__all__ = [
    "MODELS", "get_model", "list_public",
    "list_models", "start_download", "cancel_download", "remove_model",
    "is_installed", "installed_info", "model_dir", "models_root",
    "local_runtime",
    "test_ocr",
    "apply_ocr",
    "apply_docx_images",
    "probe_gpu",
    "activate_gpu_libs",
    "gpu_install_status", "gpu_start_install", "gpu_cancel_install", "gpu_uninstall", "restart_service",
]
