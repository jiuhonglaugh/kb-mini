"""自动安装本地 OCR 的 GPU 组件：onnxruntime-gpu（+ 按需的 CUDA / cuDNN 运行库）。

为什么装在数据目录：镜像里的 site-packages 在容器重建（改配置、升级镜像）后会被清掉，
data 目录是持久卷，装在 <数据目录>/gpu_libs 重建也不丢；宿主机直接运行同理（backend/data/gpu_libs）。

生效方式：启动时 ocr.gpu_env.activate() 把 gpu_libs 插到 sys.path 最前，import onnxruntime
优先命中这里的 GPU 版；pip 装的 nvidia-* 运行库与它同级，onnxruntime.preload_dlls() 直接找得到。
所以安装完要重启一次后端进程才生效（接口 POST /api/ocr/gpu/restart 负责重启）。

安装是后台线程（pip 下载 1~2 GB 需要几分钟），前端轮询 install_status()；失败时把原因和
pip 输出尾部留在状态里，界面展示后让用户照原来的手动步骤装。

下载源：按 _MIRRORS 顺序逐个试，某个源报错（比如镜像返回 403）或卡住失败就换下一个，
官方 PyPI 只做最后兜底（国内直连往往只有几十 KB/s）。状态里带已下载大小与速度，前端展示进度；
用户可随时取消（cancel_install 杀掉 pip 进程并清理半成品目录）。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .gpu_env import activate, gpu_libs_dir, loaded_from_auto, probe

_LOCK = threading.Lock()
_TAIL_KEEP = 140      # 内存里保留的 pip 输出行数
_TAIL_SHOW = 12       # 返回给前端的最后若干行（失败时给用户看）
# 候选源按顺序尝试：某个源报错（如清华对 pip 返回 403）或卡住失败，立刻换下一个。
# 腾讯云 / 阿里云实测都比官方快得多（本机：腾讯 ~30 MB/s、阿里 ~2 MB/s、官方 ~0.06 MB/s），
# 清华用 pip 拉索引会被 403，排后面；官方 PyPI 只做最后兜底。
_MIRRORS = (
    ("https://mirrors.cloud.tencent.com/pypi/simple", "腾讯云镜像源"),
    ("https://mirrors.aliyun.com/pypi/simple", "阿里云镜像源"),
    ("https://pypi.tuna.tsinghua.edu.cn/simple", "清华镜像源"),
    (None, "官方 PyPI 源"),
)

_STATE: dict = {
    "state": "idle",        # idle | running | success | failed | cancelled
    "started_at": 0.0,
    "finished_at": 0.0,
    "spec": "",             # 实际安装的包（onnxruntime-gpu[cuda,cudnn]==1.32.0）
    "extras": False,        # 是否包含 CUDA / cuDNN 运行库
    "mirror": "",           # 当前 / 实际使用的源
    "downloaded_mb": 0.0,   # 已下载到临时目录的大小（按体积估算，仅 running 时有意义）
    "speed_mbps": 0.0,      # 最近下载速度 MB/s（滑动平均）
    "step": "",             # 当前步骤（pip 最后一行输出）
    "tail": [],             # pip 输出尾部
    "error": "",
    "returncode": 0,
    "message": "",
}

_CANCEL = threading.Event()             # 用户点了「取消安装」
_PROC: subprocess.Popen | None = None   # 正在跑的 pip 子进程（取消时结束它）
_TMP_DIR: Path | None = None            # pip 临时目录：下载进度按它的体积估算
_SAMPLE = {"ts": 0.0, "size": 0, "speed": 0.0}   # 进度采样：上次时间 / 字节数 / 速度（B/s）


class _Cancelled(Exception):
    """用户主动取消安装（不是失败，状态记 cancelled）。"""


def _safe_ver(v: str) -> str:
    """版本号只留合法字符，避免拼进 pip 参数时带奇怪字符。"""
    return re.sub(r"[^0-9A-Za-z._+-]", "", str(v or ""))


def _dir_bytes(p: Path) -> int:
    """目录总字节数（统计失败的文件直接跳过）。"""
    total = 0
    for root, _dirs, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return total


def _progress() -> tuple[float, float]:
    """已下载大小与速度（MB、MB/s）：pip 的临时目录随下载增长，按两次采样的增量算速度。"""
    tmp = _TMP_DIR
    if tmp is None:
        return 0.0, 0.0
    now = time.time()
    size = _dir_bytes(tmp)
    with _LOCK:
        ts, prev, rate = _SAMPLE["ts"], _SAMPLE["size"], _SAMPLE["speed"]
        if ts <= 0:
            _SAMPLE.update(ts=now, size=size)
        elif now - ts >= 0.2:
            inst = max(0.0, (size - prev) / (now - ts))
            # 速度做滑动平均，避免界面数字来回跳；新的一轮下载（文件被清空）重新起算
            rate = inst if (rate <= 0 or size < prev) else rate * 0.4 + inst * 0.6
            _SAMPLE.update(ts=now, size=size, speed=rate)
    return round(size / 1048576, 1), round(rate / 1048576, 2)


def install_status() -> dict:
    """当前安装状态（前端轮询用）。"""
    with _LOCK:
        st = dict(_STATE)
        st["tail"] = list(_STATE["tail"][-_TAIL_SHOW:])
        running = _STATE["state"] == "running"
        st["elapsed"] = round(max(0.0, time.time() - float(_STATE["started_at"])), 1) if running else 0.0
    if running:
        st["downloaded_mb"], st["speed_mbps"] = _progress()
    else:
        st["downloaded_mb"], st["speed_mbps"] = 0.0, 0.0
    st["target"] = str(gpu_libs_dir())
    return st


def _log(line: str) -> None:
    line = re.sub(r"\s+", " ", str(line or "")).strip()
    if not line:
        return
    with _LOCK:
        _STATE["tail"].append(line[:400])
        if len(_STATE["tail"]) > _TAIL_KEEP:
            del _STATE["tail"][:-_TAIL_KEEP]
        _STATE["step"] = line[:160]


def _rmtree(p: Path) -> None:
    try:
        if p.is_dir():
            shutil.rmtree(p)
    except OSError:
        pass


def _run(cmd: list[str], env: dict) -> int:
    """跑 pip 子进程，输出逐行写进状态；返回退出码。"""
    global _PROC
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="replace", bufsize=1, env=env,
    )
    _PROC = proc
    assert proc.stdout is not None
    try:
        for raw in proc.stdout:
            _log(raw.rstrip())
    finally:
        _PROC = None
        try:
            proc.stdout.close()
        except Exception:  # noqa: BLE001
            pass
    return proc.wait()


def _worker(spec: str, extras: bool) -> None:
    target = gpu_libs_dir()
    staging = target.with_name(target.name + ".staging")
    old = target.with_name(target.name + ".old")
    tmp = target.with_name(target.name + ".tmp")
    global _TMP_DIR
    final: dict = {"state": "failed", "error": "安装异常中止", "returncode": 0, "step": "安装失败"}
    run = rotate = False
    try:
        for p in (staging, old, tmp):
            _rmtree(p)
        staging.mkdir(parents=True, exist_ok=True)
        tmp.mkdir(parents=True, exist_ok=True)
        _TMP_DIR = tmp
        base = [sys.executable, "-m", "pip", "install", "--no-cache-dir",
                "--disable-pip-version-check", "--progress-bar", "off", "--no-input",
                "--upgrade", "--timeout", "30", "--retries", "1",
                "--target", str(staging), spec]
        env = os.environ.copy()
        # 下载缓存 / 解压临时文件放数据卷里（容器 /tmp 常常很小），装完就删
        env.update(PIP_DISABLE_PIP_VERSION_CHECK="1", TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp))
        rc = 1
        for idx, label in _MIRRORS:
            if _CANCEL.is_set():
                raise _Cancelled()
            cmd = base + (["-i", idx] if idx else [])
            with _LOCK:
                _STATE["mirror"] = label
                _SAMPLE.update(ts=0.0, size=0, speed=0.0)
            _log(f"使用{label}安装 {spec}（首次下载约 1~2 GB，需要几分钟）…")
            rc = _run(cmd, env)
            if _CANCEL.is_set():
                raise _Cancelled()
            if rc == 0:
                break
            more = "，换下一个源重试…" if idx is not None else "，不再重试"
            _log(f"{label}安装失败（退出码 {rc}）{more}")
        if rc != 0:
            raise RuntimeError(f"pip 安装失败（退出码 {rc}），可看下方最后几行输出，或按手动步骤安装")

        _log("下载解压完成，校验安装结果…")
        if not (staging / "onnxruntime").is_dir():
            raise RuntimeError("pip 已结束但安装目录里没有 onnxruntime 包，可能下载不完整，请重试")

        # 替换正式目录：旧目录先挪开，再把 staging 改名就位；失败则把旧目录挪回去
        if target.exists():
            try:
                target.rename(old)
                run = True
            except OSError as e:
                raise RuntimeError(f"旧组件文件被占用，无法替换（先重启服务再重试）：{str(e)[:120]}")
        try:
            staging.rename(target)
            rotate = True
        except OSError as e:
            if run and old.exists():
                try:
                    old.rename(target)
                    run = False
                except OSError:
                    pass
            raise RuntimeError(f"写入安装目录失败：{str(e)[:120]}")
        _rmtree(old)
        final = {"state": "success", "error": "", "returncode": 0, "step": "安装完成",
                 "message": f"{spec} 已安装到数据目录，重启服务后生效"}
    except _Cancelled:
        final = {"state": "cancelled", "error": "", "returncode": 0, "step": "已取消安装",
                 "message": "已取消自动安装，可重新开始"}
    except Exception as e:  # noqa: BLE001
        final = {"state": "failed", "error": (str(e) or type(e).__name__)[:300],
                 "returncode": 0, "step": "安装失败"}
    finally:
        # 先清完临时 / 中转目录，再把终态写进状态：前端看到 success / failed / cancelled 时
        # 目录已经干净（否则轮询会看到终态还有残留，页面上也容易误导）
        _TMP_DIR = None
        _rmtree(tmp)
        if not rotate:
            _rmtree(staging)
        with _LOCK:
            _STATE.update(finished_at=time.time(), **final)


def start_install() -> dict:
    """开始后台安装。返回当前状态；不满足条件时抛 RuntimeError（原因给前端直接展示）。"""
    rep = probe(force=True)
    hint = rep.get("auto_install") or {}
    target = gpu_libs_dir()
    with _LOCK:
        running = _STATE["state"] == "running"
    if running:
        return install_status()
    if not hint.get("possible"):
        raise RuntimeError(hint.get("reason") or f"当前环境不需要或无法自动安装（状态：{rep.get('status')}）")

    extras = bool(hint.get("extras"))
    need_mb = 4600 if extras else 1500
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        free_mb = shutil.disk_usage(str(target.parent)).free // 1048576
    except OSError as e:
        raise RuntimeError(f"数据目录不可写：{str(e)[:120]}")
    if free_mb < need_mb:
        raise RuntimeError(
            f"数据目录剩余空间不足：可用 {free_mb} MB，自动安装约需 {need_mb} MB"
            "（下载缓存 + 解压后的组件）；请先清理空间或改用手动安装"
        )

    ver = _safe_ver((rep.get("onnxruntime") or {}).get("version") or "")
    spec = "onnxruntime-gpu" + ("[cuda,cudnn]" if extras else "") + (f"=={ver}" if ver else "")
    _CANCEL.clear()
    with _LOCK:
        _STATE.update(state="running", started_at=time.time(), finished_at=0.0, spec=spec,
                      extras=extras, mirror="", step="准备安装目录…", tail=[], error="",
                      returncode=0, message="", downloaded_mb=0.0, speed_mbps=0.0)
        _SAMPLE.update(ts=0.0, size=0, speed=0.0)
    threading.Thread(target=_worker, args=(spec, extras), name="kb-gpu-install", daemon=True).start()
    return install_status()


def cancel_install() -> dict:
    """取消正在进行的自动安装：结束 pip 进程，后台线程清理半成品目录后状态变 cancelled。"""
    with _LOCK:
        running = _STATE["state"] == "running"
    if not running:
        return install_status()
    _CANCEL.set()
    proc = _PROC
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass
    return install_status()


def request_uninstall() -> dict:
    """移除自动安装的 GPU 组件；正被本进程使用时打标记，下次启动时删（返回 pending_restart）。"""
    with _LOCK:
        if _STATE["state"] == "running":
            raise RuntimeError("正在安装中，请等安装结束（或重启服务）后再移除")
    target = gpu_libs_dir()
    if not target.exists():
        return {"removed": True, "pending_restart": False, "message": "没有自动安装的 GPU 组件"}
    if not loaded_from_auto():
        try:
            shutil.rmtree(target)
            return {"removed": True, "pending_restart": False,
                    "message": "已移除自动安装的 GPU 组件，重启服务后回到 CPU 版 onnxruntime"}
        except OSError:
            pass  # 删不掉（被占用）：走标记
    try:
        (target / ".remove-on-start").write_text("1", encoding="utf-8")
    except OSError as e:
        raise RuntimeError(f"标记移除失败：{str(e)[:120]}")
    return {"removed": False, "pending_restart": True,
            "message": "已标记移除：重启服务后自动删除并回到 CPU 版 onnxruntime"}


def schedule_restart(delay: float = 1.0) -> None:
    """延后一点重启当前后端进程（同一解释器 + 同一命令行重新拉起，用来让刚装的 GPU 组件生效）。"""
    def _do() -> None:
        time.sleep(max(0.1, float(delay)))
        try:
            os.execv(sys.executable, [sys.executable, *sys.argv])
        except Exception as e:  # noqa: BLE001
            print(f"[ocr][WARN] 自动重启失败：{e}；请手动重启服务")

    threading.Thread(target=_do, name="kb-restart", daemon=True).start()


__all__ = ["install_status", "start_install", "cancel_install", "request_uninstall", "schedule_restart", "activate"]
