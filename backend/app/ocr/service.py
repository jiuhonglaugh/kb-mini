"""OCR 接口可用性测试：本地引擎看模型是否已下载，远程视觉接口发图实测。"""
from __future__ import annotations

from .. import llm
from .catalog import get_model
from .store import installed_info, is_installed


def test_ocr(engine: str, model_id: str, base_url: str, api_key: str, model: str,
             timeout: float = 30.0) -> tuple[bool, str]:
    """测试一条 OCR 接口配置是否可用。返回 (ok, message)。"""
    engine = (engine or "local").strip().lower()
    if engine == "vision":
        if not str(base_url or "").strip() or not str(model or "").strip():
            return False, "请先填写接口地址与模型名称"
        return llm.test_vision(str(base_url), str(api_key or ""), str(model), timeout=timeout)

    m = get_model(model_id)
    if m is None:
        return False, "请先选择要使用的本地 OCR 模型"
    if not is_installed(model_id):
        return False, f"本地模型「{m['name']}」尚未下载，请先点击「下载模型」再测试"
    info = installed_info(model_id) or {}
    mb = float(info.get("total_size") or m.get("total_size") or 0) / (1024 * 1024)
    return True, f"本地模型已就绪：{m['name']}（约 {mb:.1f} MB）"
