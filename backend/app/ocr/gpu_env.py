"""本地 OCR 的 GPU 环境体检：只读探测 + 接入自动安装的 GPU 组件（写盘动作在 ocr.gpu_install）。

自动安装的组件放在数据目录 gpu_libs/（不写系统 Python、不进镜像）：启动时 activate()
把它插到 sys.path 最前，import onnxruntime 优先命中 GPU 版；pip 装的 nvidia-* 运行库与它
同级，onnxruntime.preload_dlls() 能直接找到。

为什么需要它：onnxruntime 的 CUDA 支持取决于运行环境（显卡驱动、装了
CPU 版还是 GPU 版 onnxruntime、CUDA / cuDNN 运行库版本），每台机器都不一样，
镜像里不可能内置（也不应该塞几百 MB 的 CUDA 库），所以给管理员一套「先检查、
再按提示装指定依赖」的流程：

- 命令行：backend/gpu_check.py（直接 python 跑，`--json` 输出可粘贴的 JSON）
- 界面：OCR 接口里选 GPU 时点「检查本机 GPU 环境」，走 GET /api/ocr/gpu/check

本模块只读探测：nvidia-smi、已安装的 onnxruntime 发行版、CUDA/cuDNN 动态库，
然后给出结论（ready / need_ort_gpu / need_libs / no_driver ...）和建议命令。
"""
from __future__ import annotations

import glob
import os
import platform
import re
import shutil
import site
import subprocess
import sys
import time
from pathlib import Path

from ..config import DATA_DIR

# ---------------------------------------------------------------------------
# 自动安装的 GPU 组件目录（数据卷内，容器重建 / 升级镜像不丢；由 ocr.gpu_install 写入）
# ---------------------------------------------------------------------------
_REMOVE_MARK = ".remove-on-start"


def gpu_libs_dir() -> Path:
    """自动安装的 GPU 组件目录：<数据目录>/gpu_libs。"""
    return Path(DATA_DIR) / "gpu_libs"


_ACTIVATE = {"done": False, "dll_dirs": []}


def activate() -> bool:
    """把自动安装的 GPU 组件接进当前进程（启动时调用；重复调用无害）。

    - 目录存在：插到 sys.path 最前面，import onnxruntime 优先命中这里的 GPU 版；
      pip 装的 nvidia-* 运行库与它同级，onnxruntime.preload_dlls() 能直接找到；
      Windows 上再把各 DLL 目录加进 DLL 搜索路径（preload_dlls 的兜底查找也靠 PATH）；
    - 带「待移除」标记（界面点了移除、但当时组件正被进程占用删不掉）：这里直接把目录删掉，
      本次进程继续用 CPU 版 onnxruntime。
    """
    d = gpu_libs_dir()
    if not d.is_dir():
        return False
    if (d / _REMOVE_MARK).exists():
        shutil.rmtree(d, ignore_errors=True)
        return False
    s = str(d)
    if s not in sys.path:
        sys.path.insert(0, s)
    if os.name == "nt" and not _ACTIVATE["done"]:
        nv = d / "nvidia"
        subs = sorted(nv.iterdir()) if nv.is_dir() else []
        for sub in subs:
            if not sub.is_dir():
                continue
            for cand in (sub / "bin", sub / "bin" / "x86_64", sub / "bin" / "arm64", sub / "lib"):
                if not cand.is_dir():
                    continue
                try:
                    _ACTIVATE["dll_dirs"].append(os.add_dll_directory(str(cand)))
                except Exception:  # noqa: BLE001
                    pass
                os.environ["PATH"] = str(cand) + os.pathsep + os.environ.get("PATH", "")
    _ACTIVATE["done"] = True
    return True


def loaded_from_auto() -> bool:
    """当前进程加载的 onnxruntime 是否来自自动安装目录 gpu_libs。"""
    mod = sys.modules.get("onnxruntime")
    f = getattr(mod, "__file__", "") or ""
    if not f:
        return False
    try:
        Path(f).resolve().relative_to(gpu_libs_dir().resolve())
        return True
    except Exception:  # noqa: BLE001
        return False


def _dir_size_mb(p: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(str(p)):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return round(total / 1048576)


# ---------------------------------------------------------------------------
# onnxruntime-gpu 版本 → 需要的 CUDA / cuDNN（来自 onnxruntime 官方 CUDA EP 文档）
#   1.27 起，PyPI 上的 onnxruntime-gpu 默认按 CUDA 13.0 + cuDNN 9 构建
#   1.21 ~ 1.26：CUDA 12.8 + cuDNN 9
#   1.18 ~ 1.20：CUDA 12.x + cuDNN 9
# ---------------------------------------------------------------------------
_CUDA_MAJOR_TOOLKITS = {12: "CUDA 12.x", 13: "CUDA 13.x"}


def _parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


def _ort_requirement(version: str) -> dict:
    """按 onnxruntime 版本给出 CUDA / cuDNN 要求。"""
    t = _parse_version(version)
    major = t[0] if t else 0
    minor = t[1] if len(t) > 1 else 0
    if (major, minor) >= (1, 27):
        cuda_major, cudnn_major = 13, 9
    elif (major, minor) >= (1, 21):
        cuda_major, cudnn_major = 12, 9
    elif (major, minor) >= (1, 18):
        cuda_major, cudnn_major = 12, 9
    else:
        cuda_major, cudnn_major = 12, 8
    return {
        "cuda_major": cuda_major,
        "cuda": f"{_CUDA_MAJOR_TOOLKITS.get(cuda_major, f'CUDA {cuda_major}.x')}（{cuda_major}.0 及以上）",
        "cudnn_major": cudnn_major,
        "cudnn": f"cuDNN {cudnn_major}.x",
    }


# ---------------------------------------------------------------------------
# 显卡 / 驱动
# ---------------------------------------------------------------------------
def _probe_driver() -> dict:
    """调用 nvidia-smi 取显卡、驱动版本和驱动支持的最高 CUDA 版本。"""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"available": False, "reason": "未找到 nvidia-smi（没有 NVIDIA 显卡，或驱动未安装）"}
    try:
        out = subprocess.run([exe], capture_output=True, text=True, timeout=10)
    except Exception as e:  # noqa: BLE001
        return {"available": False, "reason": f"执行 nvidia-smi 失败：{str(e)[:80]}"}
    text = (out.stdout or "") + "\n" + (out.stderr or "")
    if out.returncode != 0 and "NVIDIA-SMI has failed" in text:
        return {"available": False, "reason": "nvidia-smi 报错：显卡驱动未正常工作"}
    # 两种表头：老版 "Driver Version: 551.23   CUDA Version: 12.4"；
    # 新版（驱动 570+）"NVIDIA-SMI 610.88   KMD Version: 610.88   CUDA UMD Version: 13.3"
    m = re.search(r"Driver Version:\s*([\d.]+)", text) or re.search(r"NVIDIA-SMI\s+([\d.]+)", text)
    driver = m.group(1) if m else ""
    m = re.search(r"CUDA(?:\s+UMD)?\s+Version:\s*([\d.]+)", text)
    cuda = m.group(1) if m else ""
    gpus: list[dict] = []
    try:
        q = subprocess.run(
            [exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
        )
        for line in (q.stdout or "").splitlines():
            parts = [p.strip() for p in line.split(",")]
            if parts and parts[0]:
                mb = 0
                if len(parts) > 1:
                    try:
                        mb = int(float(parts[1]))
                    except ValueError:
                        mb = 0
                gpus.append({"name": parts[0], "memory_mb": mb})
    except Exception:  # noqa: BLE001
        pass
    return {
        "available": True,
        "driver_version": driver,
        "cuda_version": cuda,          # 驱动支持的最高 CUDA 运行时版本（不是装没装 Toolkit）
        "gpus": gpus,
    }


# ---------------------------------------------------------------------------
# onnxruntime 安装情况
# ---------------------------------------------------------------------------
def _dist_version(name: str) -> str | None:
    try:
        import importlib.metadata as md

        return md.version(name)
    except Exception:  # noqa: BLE001
        return None


def _probe_onnxruntime() -> dict:
    info: dict = {
        "importable": False,
        "version": "",
        "cpu_pkg": _dist_version("onnxruntime") or "",
        "gpu_pkg": _dist_version("onnxruntime-gpu") or "",
        "providers": [],
        "gpu_build": False,
        "error": "",
        "file": "",
        "auto": False,
    }
    try:
        import onnxruntime

        info["importable"] = True
        info["version"] = str(getattr(onnxruntime, "__version__", "") or "")
        providers = list(onnxruntime.get_available_providers())
        info["providers"] = providers
        # 能否用 CUDA 只看有没有这个执行提供者：CPU 版包没有
        info["gpu_build"] = "CUDAExecutionProvider" in providers
        info["file"] = str(getattr(onnxruntime, "__file__", "") or "")
        info["auto"] = loaded_from_auto()
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)[:160]
    if not info["version"]:
        info["version"] = info["gpu_pkg"] or info["cpu_pkg"]
    return info


# ---------------------------------------------------------------------------
# CUDA / cuDNN 动态库检测
# ---------------------------------------------------------------------------
_LIB_PATTERNS: dict[str, tuple[str, ...]] = {
    "cudart": ("cudart64_*.dll", "libcudart.so*"),
    "cublas": ("cublas64_*.dll", "cublasLt64_*.dll", "libcublas.so*", "libcublasLt.so*"),
    "cudnn": ("cudnn*.dll", "libcudnn*.so*"),
}
_LIB_LABEL = {"cudart": "CUDA Runtime", "cublas": "cuBLAS", "cudnn": "cuDNN"}
# 只认现代版本主号：CUDA 10~13、cuDNN 8~10。老软件（如 PhysX 自带的 cudart64_65.dll，其实是 CUDA 6.5）
# 混在 PATH 里，不排除会误判成"已装 CUDA"。
_LIB_MAJOR_RANGE = {"cudart": (10, 13), "cublas": (10, 13), "cudnn": (8, 10)}


def _site_roots() -> list[Path]:
    roots: list[Path] = []
    gl = gpu_libs_dir()
    if gl.is_dir():
        roots.append(gl)
    try:
        for p in site.getsitepackages():
            roots.append(Path(p))
    except Exception:  # noqa: BLE001
        pass
    try:
        up = site.getusersitepackages()
        if up:
            roots.append(Path(up))
    except Exception:  # noqa: BLE001
        pass
    return [p for p in roots if p.is_dir()]


def _lib_search_dirs() -> list[Path]:
    """可能放着 CUDA / cuDNN 动态库的目录（去重、保序）。"""
    dirs: list[Path] = []
    for key, val in os.environ.items():
        if key.upper() in ("CUDA_PATH", "CUDNN_PATH", "CUDA_HOME") or key.upper().startswith("CUDA_PATH_V"):
            if val:
                base = Path(val)
                dirs += [base, base / "bin", base / "lib64", base / "lib", base / "lib" / "x64"]
    if os.name == "nt":
        for base in (Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA"),
                     Path(r"C:\Program Files\NVIDIA\CUDNN"),
                     Path(r"C:\Program Files\NVIDIA\CUDNN\v9")):
            if base.is_dir():
                dirs.append(base)
                dirs += [p / "bin" for p in base.iterdir() if p.is_dir()]
                dirs += [p for p in base.glob("v*/bin")]
                dirs += [p for p in base.glob("*/bin")]
        dirs.append(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")
    else:
        for pat in ("/usr/local/cuda*", "/usr/local/cuda*/lib64", "/usr/lib/x86_64-linux-gnu",
                    "/usr/lib64", "/usr/lib/aarch64-linux-gnu", "/usr/local/lib"):
            dirs += [Path(p) for p in glob.glob(pat) if os.path.isdir(p)]
    # PATH 只挑名字像 CUDA/cuDNN/Torch 的条目，全扫一遍太慢也容易混进无关的旧 dll
    for p in os.environ.get("PATH", "").split(os.pathsep):
        low = p.lower()
        if p and os.path.isdir(p) and any(k in low for k in ("cuda", "cudnn", "nvidia", "torch")):
            dirs.append(Path(p))
    for root in _site_roots():
        nv = root / "nvidia"
        if nv.is_dir():
            try:
                for sub in nv.iterdir():
                    if sub.is_dir():
                        # CUDA 13 的 consolidate 布局：Windows 在 bin/<arch>/，Linux 在 lib/；
                        # cuDNN 单独在 nvidia/cudnn/{bin,lib}/。都扫一遍
                        dirs += [sub / "bin", sub / "lib", sub / "bin" / "x86_64", sub / "bin" / "arm64"]
            except OSError:
                pass
        for sub in ("torch/lib", "torch/bin"):
            t = root / sub
            if t.is_dir():
                dirs.append(t)
    seen: set[str] = set()
    out: list[Path] = []
    for d in dirs:
        k = str(d).lower()
        if k not in seen and d.is_dir():
            seen.add(k)
            out.append(d)
    return out


def _lib_major(role: str, path: str) -> int:
    """从文件名里猜主版本：cudart64_13.dll / libcudart.so.13 / cudnn64_9.dll ..."""
    name = os.path.basename(path)
    major = 0
    if role == "cudart":
        m = re.search(r"cudart64_(\d+)|libcudart\.so\.(\d+)", name)
        if m:
            major = int(m.group(1) or m.group(2))
    elif role == "cublas":
        m = re.search(r"(?:cublasLt|cublas)64_(\d+)|libcublas(?:Lt)?\.so\.(\d+)", name)
        if m:
            major = int(m.group(1) or m.group(2))
    else:
        m = re.search(r"cudnn(?:_[a-z_]+)?64_(\d+)|libcudnn(?:_[a-z_]+)?\.so\.(\d+)", name)
        if m:
            major = int(m.group(1) or m.group(2))
    lo, hi = _LIB_MAJOR_RANGE[role]
    return major if lo <= major <= hi else 0


def _probe_libs() -> dict:
    found: dict[str, list[str]] = {k: [] for k in _LIB_PATTERNS}
    majors: dict[str, list[int]] = {k: [] for k in _LIB_PATTERNS}
    dirs = _lib_search_dirs()
    for role, patterns in _LIB_PATTERNS.items():
        hits: list[str] = []
        seen: set[str] = set()
        for d in dirs:
            for pat in patterns:
                try:
                    for f in d.glob(pat):
                        if f.is_file():
                            key = str(f).lower()
                            if key not in seen:
                                seen.add(key)
                                hits.append(str(f))
                except OSError:
                    continue
        ver_list = sorted({m for m in (_lib_major(role, h) for h in hits) if m})
        # 同目录下混着的远古版本（主号不在支持范围）直接丢掉，不展示也不参与判断
        hits = [h for h in hits if _lib_major(role, h)]
        found[role] = hits[:6]
        majors[role] = ver_list
    return {"files": found, "majors": majors}


# ---------------------------------------------------------------------------
# 汇总
# ---------------------------------------------------------------------------
def _probe_container() -> dict:
    """是否跑在容器里、容器能看到哪些 NVIDIA 设备（判断 Docker 有没有映射 GPU）。"""
    is_container = False
    if os.path.exists("/.dockerenv"):
        is_container = True
    try:
        cg = Path("/proc/1/cgroup").read_text(encoding="utf-8", errors="ignore")
        if any(k in cg for k in ("docker", "kubepods", "containerd", "lxc")):
            is_container = True
    except Exception:  # noqa: BLE001
        pass
    if os.environ.get("container") or os.environ.get("KUBERNETES_SERVICE_HOST"):
        is_container = True
    devices: list[str] = []
    if os.name != "nt":
        devices = sorted(glob.glob("/dev/nvidia*"))
    return {"is_container": is_container, "nvidia_devices": devices}


_CACHE: dict = {"ts": 0.0, "data": None}
_CACHE_TTL = 30.0


def probe(force: bool = False) -> dict:
    """体检本机 GPU 推理环境，返回可直接序列化的报告（不抛异常）。

    检查要调 nvidia-smi（Windows 上几秒），结果缓存 30 秒；用户点「重新检查」时传 force。
    """
    activate()  # 启动后才装上的 GPU 组件：每次体检先挂上（当前进程已导入 CPU 版时仍需重启）
    now = time.time()
    if not force and _CACHE["data"] is not None and now - float(_CACHE["ts"]) < _CACHE_TTL:
        return _CACHE["data"]
    report = _build_report()
    _CACHE["ts"] = now
    _CACHE["data"] = report
    return report


def _build_report() -> dict:
    plat = f"{platform.system()} {platform.release()} · Python {platform.python_version()}"
    ort = _probe_onnxruntime()
    driver = _probe_driver()
    libs = _probe_libs()
    box = _probe_container()
    in_box = bool(box["is_container"])
    req = _ort_requirement(ort["version"] or "1.27")
    gpu_pkg_cmd = f'python -m pip install -U "onnxruntime-gpu=={ort["version"]}"' if ort["version"] \
        else 'python -m pip install -U "onnxruntime-gpu"'
    extra_cmd = f'python -m pip install -U "onnxruntime-gpu[cuda,cudnn]=={ort["version"]}"' if ort["version"] \
        else 'python -m pip install -U "onnxruntime-gpu[cuda,cudnn]"'
    req_txt = f"{req['cuda']} + {req['cudnn']}"

    details: list[str] = []
    steps: list[dict] = []

    if in_box:
        dev_txt = f"已映射 GPU 设备（{len(box['nvidia_devices'])} 个 /dev/nvidia*）" if box["nvidia_devices"] \
            else "未见 GPU 设备映射（/dev/nvidia* 不存在）"
        details.append(f"运行环境：Docker 容器内 · {dev_txt}")

    if ort["importable"]:
        kind = "GPU 版" if ort["gpu_build"] else "CPU 版"
        details.append(f"onnxruntime {ort['version']}（{kind}）")
        if ort["gpu_pkg"] and ort["cpu_pkg"] and not ort["gpu_build"]:
            details.append("提示：onnxruntime 与 onnxruntime-gpu 同时存在，但当前加载的是 CPU 版，GPU 版还没生效（自动安装的需重启服务）")
    else:
        details.append(f"onnxruntime 不可用：{ort['error'] or '未安装'}")

    if driver["available"]:
        names = "、".join(g["name"] for g in driver["gpus"]) or "NVIDIA 显卡"
        details.append(f"显卡：{names} · 驱动 {driver['driver_version']}（驱动支持到 CUDA {driver['cuda_version']}）")
    else:
        details.append(f"显卡：{driver['reason']}")

    gl = gpu_libs_dir()
    gl_present = gl.is_dir()
    gl_size = _dir_size_mb(gl) if gl_present else 0
    if gl_present:
        if ort.get("auto"):
            details.append(f"GPU 组件来源：数据目录里自动安装的 gpu_libs（约 {gl_size} MB），已生效")
        else:
            details.append(f"数据目录里已有自动安装的 GPU 组件（约 {gl_size} MB），当前进程加载的还是原来的 onnxruntime，重启服务后生效")

    lib_desc = []
    for role in ("cudart", "cublas", "cudnn"):
        ms = libs["majors"].get(role) or []
        if ms:
            lib_desc.append(f"{_LIB_LABEL[role]} " + "/".join(str(m) for m in ms))
    details.append("运行库：" + ("、".join(lib_desc) if lib_desc else "未检测到 CUDA / cuDNN 动态库"))

    # ---- 判定 ----
    status, summary = "unknown", ""
    missing = [r for r in ("cudart", "cublas", "cudnn") if not libs["files"].get(r)]
    mismatch = [r for r in ("cudart", "cublas", "cudnn")
                if libs["majors"].get(r) and req["cudnn_major" if r == "cudnn" else "cuda_major"] not in libs["majors"][r]]

    if not ort["importable"]:
        status = "no_ort"
        summary = "未检测到可用的 onnxruntime，无法启用本地 OCR；请先安装后端依赖（requirements.txt）"
    elif not driver["available"]:
        if in_box:
            status = "container_no_gpu"
            summary = ("当前在容器内运行，但容器里看不到 NVIDIA 显卡（nvidia-smi 不可用）："
                       "多半是启动容器时没映射 GPU，需在宿主机处理后重建容器")
            steps.append({
                "text": "① 先在宿主机执行 nvidia-smi，确认能列出显卡；不能则先装/升级 NVIDIA 驱动",
                "cmd": "nvidia-smi",
            })
            steps.append({
                "text": "② 宿主机需安装 NVIDIA Container Toolkit（让 Docker 能把显卡透进容器）",
                "cmd": "",
            })
            steps.append({
                "text": "③ 启动容器时加 --gpus all；用 compose 则在服务下加 gpus: all（docker-compose.yml 里已留注释示例），然后 docker compose up -d --force-recreate 重建容器",
                "cmd": "docker run --gpus all ...   # 或 compose: gpus: all",
            })
            steps.append({
                "text": "④ 如果这台设备本来没有 NVIDIA 显卡（如 N100 等 NAS），GPU 不可用属正常，直接用 CPU 模式即可",
                "cmd": "",
            })
        else:
            status = "no_driver"
            summary = "未检测到 NVIDIA 显卡或驱动（nvidia-smi 不可用），无法使用 GPU 加速；本地 OCR 请继续用 CPU 模式"
            steps.append({"text": "没有 NVIDIA 显卡：直接用 CPU 模式即可（N100 等无独显设备同样适用）", "cmd": ""})
            steps.append({"text": "有 NVIDIA 显卡但检测不到：安装或重装 NVIDIA 驱动，重启后重新检查", "cmd": "nvidia-smi"})
            steps.append({"text": "如果服务其实跑在 Docker 里：需给容器加 --gpus all（compose 里 gpus: all）并装 NVIDIA Container Toolkit", "cmd": ""})
    elif not ort["gpu_build"]:
        status = "need_ort_gpu"
        if in_box:
            summary = (f"显卡已映射进容器，但当前装的是 CPU 版 onnxruntime {ort['version']}，用不了 GPU："
                       f"需在容器/镜像里装 onnxruntime-gpu（要求 {req_txt}），镜像体积会相应变大")
            steps.append({
                "text": "先在容器里试装（容器名按实际改，compose 默认 kb-mini）；装完重启容器；"
                        "注意容器重建后这次安装会丢失，长期使用请写进 Dockerfile",
                "cmd": f"docker exec -it kb-mini sh -c 'pip uninstall -y onnxruntime && {extra_cmd}' && docker restart kb-mini",
            })
            steps.append({
                "text": f"正式做法：在 Dockerfile 的 pip install 那行加上 \"onnxruntime-gpu[cuda,cudnn]=={ort['version']}\" 后重建镜像",
                "cmd": "",
            })
        else:
            summary = (f"显卡可用，但当前是 CPU 版 onnxruntime {ort['version']}，需要换成 onnxruntime-gpu"
                       f"（要求 {req_txt}）")
            steps.append({
                "text": "第 1 步：卸载 CPU 版 onnxruntime（两个包不能共存）",
                "cmd": "python -m pip uninstall -y onnxruntime",
            })
            steps.append({
                "text": f"第 2 步：安装同版本的 onnxruntime-gpu（缺 CUDA/cuDNN 运行库的话，把包名换成 \"onnxruntime-gpu[cuda,cudnn]=={ort['version']}\"）",
                "cmd": gpu_pkg_cmd,
            })
        if driver["cuda_version"] and _parse_version(driver["cuda_version"])[0] < req["cuda_major"]:
            steps.append({
                "text": f"当前驱动只支持到 CUDA {driver['cuda_version']}，需把 NVIDIA 驱动升级到支持 {req['cuda']} 的版本后再装 onnxruntime-gpu",
                "cmd": "",
            })
        steps.append({"text": "装完重启后端服务，再点一次「重新检查」；状态变成已就绪即可保存并点「测试」", "cmd": ""})
    elif missing or mismatch:
        status = "need_libs"
        parts = []
        if missing:
            parts.append("缺少 " + "、".join(_LIB_LABEL[r] for r in missing))
        if mismatch:
            parts.append("版本不匹配 " + "、".join(
                f"{_LIB_LABEL[r]}（检测到 {libs['majors'][r]}，需要 {req['cudnn_major' if r == 'cudnn' else 'cuda_major']}）"
                for r in mismatch))
        summary = (f"onnxruntime-gpu {ort['version']} 已安装，但 {'；'.join(parts)}；"
                   f"该版本需要 {req_txt}")
        scope = "（在容器内执行，或写进 Dockerfile 重建镜像）" if in_box else ""
        steps.append({
            "text": f"方案 A（推荐）：用 pip 安装对应版本的 CUDA / cuDNN 运行库{scope}",
            "cmd": extra_cmd,
        })
        steps.append({
            "text": f"方案 B：手动安装 CUDA Toolkit（{req['cuda']}）并把 cuDNN {req['cudnn']} 的 bin 目录加入 PATH；"
                    f"当前驱动支持到 CUDA {driver['cuda_version']}，不够的话先升级显卡驱动",
            "cmd": "",
        })
        steps.append({"text": "装完重启后端服务，再点「重新检查」确认", "cmd": ""})
    else:
        status = "ready"
        summary = (f"GPU 环境已就绪：onnxruntime-gpu {ort['version']} + {req_txt}；"
                   f"保存接口后点「测试」做一次真实推理确认")
        steps.append({"text": "直接保存接口并点「测试」即可；若测试提示回退 CPU，把检查结果发回来定位", "cmd": ""})

    # 是否适合提供「自动安装」（前端据此决定是否显示自动安装按钮；不合适的给出原因）
    auto = {"possible": False, "extras": bool(missing or mismatch), "reason": "", "target": str(gl)}
    if status in ("need_ort_gpu", "need_libs"):
        drv_ver = driver.get("cuda_version") or ""
        if driver.get("available") and drv_ver and _parse_version(drv_ver)[0] < req["cuda_major"]:
            auto["reason"] = (f"显卡驱动只支持到 CUDA {drv_ver}，低于 onnxruntime-gpu 需要的 {req['cuda']}；"
                              "请先把 NVIDIA 驱动升级到支持该版本后再试")
        elif driver.get("available"):
            auto["possible"] = True
        else:
            auto["reason"] = "本机没有可用的 NVIDIA 显卡 / 驱动，装 GPU 版也用不上"
    elif status == "ready":
        auto["reason"] = "GPU 环境已就绪，无需再装"

    return {
        "status": status,
        "ready": status == "ready",
        "auto_install": auto,
        "gpu_libs": {"dir": str(gl), "present": gl_present, "size_mb": gl_size,
                     "auto": bool(ort.get("auto"))},
        "summary": summary,
        "details": details,
        "steps": steps,
        "platform": plat,
        "container": box,
        "requirement": req,
        "onnxruntime": ort,
        "driver": driver,
        "libs": libs,
        "cli": "python gpu_check.py --json",
    }


def render_text(report: dict) -> str:
    """把 probe() 结果渲染成命令行可读文本。"""
    lines = ["== 本地 OCR GPU 环境检查 ==", f"系统：{report['platform']}"]
    lines += [f"· {d}" for d in report["details"]]
    lines.append("")
    lines.append(f"结论：[{report['status']}] {report['summary']}")
    for i, s in enumerate(report["steps"], 1):
        if s.get("cmd"):
            lines.append(f"  {i}. {s['text']}")
            lines.append(f"     {s['cmd']}")
        else:
            txt = s.get("text") or ""
            if txt:
                lines.append(f"  {i}. {txt}")
    lines.append("")
    lines.append("如需把结果发给别人排查：python gpu_check.py --json")
    return "\n".join(lines)
