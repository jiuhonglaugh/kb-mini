"""本地 OCR 推理层：用已下载的 PP-OCR ONNX 权重识别整页 / 整图文字。

- 权重来自 app.ocr.store 的安装目录（manifest 里按 role 标出 det / rec / cls / dict），
  不随镜像分发；未下载时这里直接返回不可用原因，不触发任何网络请求。
- 依赖 rapidocr + onnxruntime（CPU 版即可）+ Pillow：延迟导入，缺依赖时给出明确提示，
  不阻断其它功能（远程视觉接口不需要这些依赖的推理部分，但渲染页图仍需 Pillow）。
  精简版（slim）镜像不装 rapidocr / onnxruntime，这里的本地推理整体不可用，
  能力探测见 runtime_status()（接口层 /api/ocr/models 的 local_runtime 字段）。
- 推理全局串行（同一时刻只跑一页），线程数取接口 options.threads（默认 3），
  避免批量入库时把 NAS 的 CPU 吃满、影响正常问答。
- options.device = gpu 时尝试 CUDAExecutionProvider；当前 onnxruntime 没有可用
  CUDA 提供者时自动回落 CPU，并通过 note 告知调用方。
"""
from __future__ import annotations

import importlib
import threading
from pathlib import Path

from .catalog import get_model
from .store import installed_info, is_installed, model_dir

_INIT_LOCK = threading.Lock()
_RUN_LOCK = threading.Lock()
_ENGINES: dict[tuple, tuple[object, str]] = {}
_MAX_ENGINES = 2  # 最多缓存两个引擎实例，避免多模型把内存吃满

_DEFAULT_THREADS = 3

# 本地 OCR 推理所需依赖（模块名, 包名）；slim 镜像只装核心依赖，这里会缺 rapidocr / onnxruntime
_LOCAL_DEPS = (("numpy", "numpy"), ("onnxruntime", "onnxruntime"),
               ("rapidocr", "rapidocr"), ("PIL", "Pillow"))


class OcrError(RuntimeError):
    """本地 OCR 不可用或识别失败。"""


def runtime_status() -> tuple[bool, str]:
    """检查推理依赖是否齐全（未安装时返回可读原因）。"""
    missing: list[str] = []
    for mod, pkg in _LOCAL_DEPS:
        try:
            importlib.import_module(mod)
        except Exception:  # noqa: BLE001
            missing.append(pkg)
    if missing:
        return False, (
            f"本地 OCR 运行环境未就绪（缺少依赖：{'、'.join(missing)}）。"
            "精简版（slim）镜像不含本地 OCR 组件，请改用远程视觉接口，或换用完整版镜像（latest）"
        )
    return True, ""


def check_local_model(model_id: str) -> tuple[bool, str]:
    """本地接口是否可用：推理依赖齐全 + 模型存在且已下载。"""
    ok, msg = runtime_status()
    if not ok:
        return False, msg
    m = get_model(model_id)
    if m is None:
        return False, "本地 OCR 模型不存在"
    if not is_installed(model_id):
        return False, f"本地模型「{m['name']}」尚未下载，请先在模型接口中下载"
    return True, ""


def _gpu_unavailable_reason() -> str:
    """GPU 推理不可用的原因（原因可读、给界面看）；可用时返回空串。

    注意区分两种常见情况：装的 onnxruntime 是 CPU 版（根本没有 CUDA 执行提供者，
    需要改装 onnxruntime-gpu），或装了 GPU 版但缺 CUDA / cuDNN 运行库。
    """
    try:
        import onnxruntime

        providers = onnxruntime.get_available_providers()
    except Exception as e:  # noqa: BLE001
        return f"onnxruntime 不可用（{e}）"
    if "CUDAExecutionProvider" not in providers:
        return "当前安装的 onnxruntime 为 CPU 版，不含 CUDA 执行提供者，需改装 onnxruntime-gpu"
    return ""


def _cuda_available() -> bool:
    return not _gpu_unavailable_reason()


def _model_files(model_id: str) -> dict[str, Path]:
    """按 role 取出已安装模型的权重文件路径。"""
    info = installed_info(model_id) or {}
    base = model_dir(model_id)
    files: dict[str, Path] = {}
    for f in info.get("files") or []:
        role = str(f.get("role") or "").strip()
        name = str(f.get("name") or "").strip()
        if role and name:
            files[role] = base / name
    for role in ("det", "rec", "dict"):
        if role not in files or not files[role].is_file():
            raise OcrError(f"本地模型文件不完整（缺少 {role}），请重新下载模型")
    return files


def _get_engine(model_id: str, threads: int, want_gpu: bool,
                text_score: float = 0.5, det_limit_side: int = 736):
    """取（或懒加载）RapidOCR 实例，返回 (engine, note)。

    text_score / det_limit_side 属于引擎初始化参数，不同取值要各自缓存实例。
    """
    key = (model_id, int(threads), bool(want_gpu), float(text_score), int(det_limit_side))
    with _INIT_LOCK:
        cached = _ENGINES.get(key)
        if cached is not None:
            return cached
        from rapidocr import RapidOCR  # 延迟导入，缺依赖时由调用方提前拦住

        files = _model_files(model_id)
        note = ""
        use_gpu = bool(want_gpu)
        if want_gpu:
            reason = _gpu_unavailable_reason()
            if reason:
                use_gpu = False
                note = f"GPU 不可用（{reason}），已自动回退 CPU"
        if use_gpu:
            # onnxruntime-gpu 1.21+ 提供 preload_dlls：把 pip 安装的 CUDA / cuDNN 运行库
            # （nvidia-* 包、PyTorch 自带 lib 等）先加载进来，否则可能找不到 DLL。
            try:
                import onnxruntime

                if hasattr(onnxruntime, "preload_dlls"):
                    onnxruntime.preload_dlls()
            except Exception:  # noqa: BLE001
                pass  # 预加载失败不致命，交给下面的引擎初始化再判断/回退
        params = {
            "Global.log_level": "error",
            "Global.use_cls": "cls" in files,
            "Det.model_path": str(files["det"]),
            "Rec.model_path": str(files["rec"]),
            "Rec.rec_keys_path": str(files["dict"]),
            "EngineConfig.onnxruntime.intra_op_num_threads": int(threads),
            "EngineConfig.onnxruntime.use_cuda": use_gpu,
            # 行置信度下限：低于它的文字行直接丢弃（默认 0.5 与 RapidOCR 出厂值一致）
            "Global.text_score": float(text_score),
            # 检测输入短边基准：文字太小时先放大到该尺寸再检测，调大更易检出小字但更慢
            "Det.limit_side_len": int(det_limit_side),
        }
        if "cls" in files:
            # 模型清单里的方向分类权重都是 PP-OCRv5 的 textline_ori（输入 80×160）。
            # RapidOCR 的默认 Cls 配置是 PP-OCRv4（48×192），不声明版本会按 48×192
            # 预处理，喂给 80×160 的模型直接报 “Got invalid dimensions”。
            from rapidocr.utils.typings import OCRVersion

            params["Cls.model_path"] = str(files["cls"])
            params["Cls.ocr_version"] = OCRVersion.PPOCRV5
        try:
            eng = RapidOCR(params=params)
        except Exception as e:  # noqa: BLE001
            if not use_gpu:
                raise
            # GPU 版 onnxruntime 装了但 CUDA / cuDNN 运行库没配好：回退 CPU，不让整个识别失败
            raw = str(e).strip()
            lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
            brief = (lines[-1] if lines else type(e).__name__)[:120]
            note = f"GPU 初始化失败（{brief}），已自动回退 CPU"
            params["EngineConfig.onnxruntime.use_cuda"] = False
            eng = RapidOCR(params=params)
        if len(_ENGINES) >= _MAX_ENGINES:
            _ENGINES.clear()
        _ENGINES[key] = (eng, note)
        return eng, note


def _text_cols(text: str) -> int:
    """估算文本占几个等宽列（全角字符算 2 列），用来校准坐标→空格的换算。"""
    import unicodedata

    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text) or 1


def _layout_text(res) -> str:
    """按每个文字框的坐标还原版面：同一行的框合并、行首按缩进比例补空格。

    RapidOCR 自带的 to_markdown 只按 y 排序换行，会把缩进全部丢掉；代码 / YAML /
    命令截图一旦没了缩进结构就散架。这里用检测框的 x0 相对左边距、除以字符宽度
    （同图各行 宽度/列数 的中位数）换算成缩进列数；同一行被切成多段的（如
    ``replicas:`` 与 ``1``）按框间距补空格合并。
    """
    boxes = getattr(res, "boxes", None)
    txts = getattr(res, "txts", None)
    if boxes is None or txts is None:
        return ""
    items: list[dict] = []
    for box, txt in zip(boxes, txts):
        t = str(txt or "").strip()
        if not t:
            continue
        try:
            xs = [float(p[0]) for p in box]
            ys = [float(p[1]) for p in box]
        except Exception:  # noqa: BLE001
            continue
        items.append({
            "x0": min(xs), "x1": max(xs), "y0": min(ys), "y1": max(ys), "txt": t,
        })
    if not items:
        return ""
    for it in items:
        it["w"] = max(1.0, it["x1"] - it["x0"])
        it["h"] = max(0.0, it["y1"] - it["y0"])
    # 逐行归并：与已有行纵向重叠过半、或中心高度接近的框视为同一行
    items.sort(key=lambda it: ((it["y0"] + it["y1"]) / 2, it["x0"]))
    lines: list[dict] = []
    for it in items:
        cy = (it["y0"] + it["y1"]) / 2
        hit = None
        for ln in lines:
            overlap = min(ln["bottom"], it["y1"]) - max(ln["top"], it["y0"])
            mh = min(ln["height"], it["h"])
            if overlap > 0.5 * mh or abs(ln["cy"] - cy) < 0.35 * mh:
                hit = ln
                break
        if hit is None:
            lines.append({"top": it["y0"], "bottom": it["y1"], "height": it["h"], "cy": cy, "items": [it]})
        else:
            hit["items"].append(it)
            hit["top"] = min(hit["top"], it["y0"])
            hit["bottom"] = max(hit["bottom"], it["y1"])
            hit["height"] = hit["bottom"] - hit["top"]
            hit["cy"] = (hit["top"] + hit["bottom"]) / 2
    # 字符宽度估计：各行（宽度 / 列数）的中位数，只取 ≥4 列的样本免得标点太短的抖动
    widths = [it["w"] / _text_cols(it["txt"]) for it in items if _text_cols(it["txt"]) >= 4]
    char_w = sorted(widths)[len(widths) // 2] if widths else 0.0
    if char_w < 1.0:
        char_w = 0.0
    base_x = min(min(it["x0"] for it in ln["items"]) for ln in lines)
    out: list[str] = []
    prev = None
    for ln in lines:
        parts = sorted(ln["items"], key=lambda it: it["x0"])
        text = parts[0]["txt"]
        for p, cur in zip(parts, parts[1:]):
            gap = cur["x0"] - p["x1"]
            spaces = 0 if (not char_w or gap <= 0.4 * char_w) else max(1, min(6, int(round(gap / char_w))))
            text += " " * spaces + cur["txt"]
        x0 = parts[0]["x0"]
        indent = max(0, min(40, int(round((x0 - base_x) / char_w)))) if char_w else 0
        # 行间距明显大于字高视为段落间隔，保留空行
        if prev is not None and (ln["top"] - prev["bottom"]) > 0.8 * max(prev["height"], ln["height"]):
            out.append("")
        out.append(" " * indent + text)
        prev = ln
    return "\n".join(out).strip()


def _result_text(res, layout: bool = True) -> str:
    """把 RapidOCR 输出按版面还原成带换行 / 缩进的文本。layout=False 时退化为按行拼接。"""
    txts = getattr(res, "txts", None)
    if txts is None or len(txts) == 0:
        return ""
    if layout:
        try:
            laid = _layout_text(res)
            if laid:
                return laid
        except Exception:  # noqa: BLE001
            pass
    try:
        md = res.to_markdown()
        if md and md != "没有检测到任何文本。":
            return str(md).strip()
    except Exception:  # noqa: BLE001
        pass
    return "\n".join(str(t) for t in txts if str(t).strip()).strip()


def normalize_options(raw) -> dict:
    """把 options 归一成推理用配置；非法 / 缺失值一律回落默认（与 profiles.write._ocr_options 同口径）。"""
    if not isinstance(raw, dict):
        raw = {}
    try:
        threads = int(raw.get("threads") or _DEFAULT_THREADS)
    except (TypeError, ValueError):
        threads = _DEFAULT_THREADS
    threads = max(1, min(threads, 32))
    device = str(raw.get("device") or "cpu").strip().lower()
    if device not in ("cpu", "gpu"):
        device = "cpu"
    try:
        text_score = float(raw.get("text_score", 0.5))
    except (TypeError, ValueError):
        text_score = 0.5
    text_score = max(0.0, min(text_score, 1.0))
    try:
        det_limit_side = int(raw.get("det_limit_side", 736))
    except (TypeError, ValueError):
        det_limit_side = 736
    det_limit_side = max(320, min(det_limit_side, 2048))
    layout = raw.get("layout", True)
    if isinstance(layout, str):
        layout = layout.strip().lower() not in ("0", "false", "no", "off", "")
    return {
        "threads": threads, "device": device, "text_score": text_score,
        "det_limit_side": det_limit_side, "layout": bool(layout),
    }


def recognize(image, model_id: str, options: dict | None = None) -> tuple[str, str]:
    """识别一张图片，返回 (文本, note)。

    image 可以是 PIL.Image / 文件路径 / PNG·JPEG 字节 / numpy 数组（RapidOCR 均可接收）。
    note 用于附带提示（如 GPU 回退 CPU）。失败抛 OcrError。
    """
    opts = normalize_options(options or {})
    try:
        engine, note = _get_engine(
            model_id, opts["threads"], opts["device"] == "gpu",
            opts["text_score"], opts["det_limit_side"],
        )
        with _RUN_LOCK:
            res = engine(image)
    except OcrError:
        raise
    except Exception as e:  # noqa: BLE001
        # ONNXRuntimeError 的 str() 是一整段嵌套 traceback，取最后一行有效信息给界面
        raw = str(e).strip()
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        brief = lines[-1] if lines else type(e).__name__
        raise OcrError(f"本地 OCR 识别失败：{brief[:200]}") from e
    return _result_text(res, layout=opts["layout"]), note
