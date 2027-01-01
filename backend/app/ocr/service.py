"""OCR 接口可用性测试：本地引擎跑一张内置测试图，远程视觉接口发图实测。"""
from __future__ import annotations

import time

from .. import llm
from .catalog import get_model
from .store import installed_info


def _probe_image():
    """生成一张带英文与数字的测试图（Pillow 默认字体，不依赖系统字体）。"""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (360, 80), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=36)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    draw.text((16, 18), "OCR TEST 2027", font=font, fill="black")
    return img


def test_ocr(engine: str, model_id: str, base_url: str, api_key: str, model: str,
             timeout: float = 30.0, options: dict | None = None) -> tuple[bool, str]:
    """测试一条 OCR 接口配置是否可用。返回 (ok, message)。"""
    engine = (engine or "local").strip().lower()
    if engine == "vision":
        if not str(base_url or "").strip() or not str(model or "").strip():
            return False, "请先填写接口地址与模型名称"
        return llm.test_vision(str(base_url), str(api_key or ""), str(model), timeout=timeout)

    m = get_model(model_id)
    if m is None:
        return False, "请先选择要使用的本地 OCR 模型"
    from . import infer

    ok, msg = infer.check_local_model(model_id)
    if not ok:
        return False, msg
    info = installed_info(model_id) or {}
    mb = float(info.get("total_size") or m.get("total_size") or 0) / (1024 * 1024)
    # 用内置测试图跑一遍，确认推理环境真的可用，同时给出单页耗时参考
    try:
        img = _probe_image()
        t0 = time.perf_counter()
        text, note = infer.recognize(img, model_id, options or {})
        ms = int((time.perf_counter() - t0) * 1000)
    except Exception as e:  # noqa: BLE001
        lines = [ln.strip() for ln in str(e).splitlines() if ln.strip()]
        brief = (lines[-1] if lines else type(e).__name__)[:160]
        return False, f"本地模型已安装，但推理失败：{brief}"
    if "2027" not in (text or ""):
        return False, "本地引擎识别结果异常（测试图未识别出预期文字），请重新下载模型后再试"
    out = f"本地模型已就绪：{m['name']}（约 {mb:.1f} MB，测试图识别 {ms} ms）"
    if note:
        out += f"；{note}"
    return True, out
