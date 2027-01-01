"""OCR 本地模型仓库：安装态判定、后台下载（进度 / 取消 / 校验）与卸载。

- 模型文件落在 DATA_DIR/models/ocr/<model_id>/，随 data 目录持久化；
  镜像内不含任何权重，首次选用时下载。
- 下载先写同级的 <model_id>.partial/ 临时目录，全部文件校验通过、
  写入 manifest.json 后整体改名，避免半成品被当成已安装。
- 进度只保留在进程内（重启后未完成的下载视为未安装，重新下载即可）。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ..config import DATA_DIR
from .catalog import MODELS, get_model

_CHUNK = 128 * 1024
_HTTP_TIMEOUT = httpx.Timeout(connect=15.0, read=60.0, write=30.0, pool=15.0)

_LOCK = threading.RLock()
_JOBS: dict[str, dict] = {}

_ACTIVE_STATES = ("downloading", "verifying", "cancelling")


class _Cancelled(Exception):
    pass


def models_root() -> Path:
    """OCR 模型根目录（测试可通过 KB_DATA_DIR 指向临时目录）。"""
    return Path(DATA_DIR) / "models" / "ocr"


def model_dir(model_id: str) -> Path:
    return models_root() / model_id


def _staging_dir(model_id: str) -> Path:
    return models_root() / f"{model_id}.partial"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fp:
        while True:
            block = fp.read(1024 * 1024)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def installed_info(model_id: str) -> dict | None:
    """读取已安装模型的 manifest；文件缺失或大小不符时视为未安装，返回 None。"""
    d = model_dir(model_id)
    mf = d / "manifest.json"
    if not mf.is_file():
        return None
    try:
        info = json.loads(mf.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(info, dict):
        return None
    for f in info.get("files") or []:
        p = d / str(f.get("name") or "")
        try:
            if not p.is_file() or p.stat().st_size != int(f.get("size") or -1):
                return None
        except OSError:
            return None
    return info


def is_installed(model_id: str) -> bool:
    return get_model(model_id) is not None and installed_info(model_id) is not None


def _public_job(job: dict) -> dict:
    return {
        "phase": job.get("status") or "downloading",
        "bytes_done": int(job.get("bytes_done") or 0),
        "bytes_total": int(job.get("bytes_total") or 0),
        "percent": round(float(job.get("percent") or 0.0), 1),
        "speed": int(job.get("speed") or 0),
        "eta": int(job.get("eta") or 0),
        "file": str(job.get("file") or ""),
        "error": str(job.get("error") or ""),
    }


def _state_of(model_id: str) -> dict:
    """计算单个模型的安装/下载状态（含进度）。"""
    with _LOCK:
        job = _JOBS.get(model_id)
        if job is not None and job.get("status") in _ACTIVE_STATES:
            prog = _public_job(job)
            state = "cancelling" if job.get("status") == "cancelling" else "downloading"
            return {"state": state, "progress": prog, "error": ""}
        if job is not None and job.get("status") == "failed":
            prog = _public_job(job)
            return {"state": "failed", "progress": prog, "error": prog["error"]}
    info = installed_info(model_id)
    if info is not None:
        return {
            "state": "installed",
            "progress": None,
            "error": "",
            "installed_size": int(info.get("total_size") or 0),
            "installed_at": str(info.get("installed_at") or ""),
        }
    return {"state": "not_installed", "progress": None, "error": ""}


def list_models() -> list[dict]:
    """清单 + 安装/下载状态，供 /api/ocr/models 返回。"""
    from .catalog import list_public

    out = []
    for m in list_public():
        st = _state_of(m["id"])
        item = {**m, **st}
        out.append(item)
    return out


def _touch(job: dict) -> None:
    """按约 0.5s 窗口刷新速度 / 剩余时间 / 百分比。"""
    now = time.time()
    last = float(job.get("_last_t") or now)
    if now - last < 0.5 and job["bytes_done"] < job["bytes_total"]:
        return
    delta_b = job["bytes_done"] - int(job.get("_last_b") or 0)
    delta_t = max(now - last, 1e-6)
    speed = max(0.0, delta_b / delta_t) if last else 0.0
    total = int(job.get("bytes_total") or 0)
    remain = max(0, total - job["bytes_done"])
    job["speed"] = int(speed)
    job["eta"] = int(remain / speed) if speed > 1 else 0
    job["percent"] = round(job["bytes_done"] * 100.0 / total, 1) if total else 0.0
    job["_last_t"] = now
    job["_last_b"] = job["bytes_done"]


def _run(model_id: str, model: dict, job: dict) -> None:
    staging = _staging_dir(model_id)
    cancel: threading.Event = job["_cancel"]
    try:
        staging.mkdir(parents=True, exist_ok=True)
        total = int(job["bytes_total"])
        written: list[dict] = []
        for f in model["files"]:
            job["file"] = f["name"]
            part = staging / (f["name"] + ".part")
            target = staging / f["name"]
            with httpx.stream("GET", f["url"], follow_redirects=True, timeout=_HTTP_TIMEOUT) as resp:
                if resp.status_code != 200:
                    raise RuntimeError(f"下载 {f['name']} 失败：HTTP {resp.status_code}")
                with open(part, "wb") as fp:
                    for chunk in resp.iter_bytes(_CHUNK):
                        if cancel.is_set():
                            raise _Cancelled()
                        if chunk:
                            fp.write(chunk)
                            job["bytes_done"] += len(chunk)
                            _touch(job)
            if cancel.is_set():
                raise _Cancelled()
            size = part.stat().st_size
            expect = int(f.get("size") or 0)
            if expect and size != expect:
                raise RuntimeError(f"{f['name']} 大小校验失败（期望 {expect} 字节，实际 {size} 字节）")
            sha = str(f.get("sha256") or "").lower()
            if sha:
                with _LOCK:
                    job["status"] = "verifying"
                got = sha256_file(part).lower()
                if got != sha:
                    raise RuntimeError(f"{f['name']} 完整性校验失败（SHA-256 不一致），请重试下载")
                with _LOCK:
                    job["status"] = "cancelling" if cancel.is_set() else "downloading"
            os.replace(part, target)
            written.append({"name": f["name"], "role": f.get("role") or "", "size": size, "sha256": sha})

        manifest = {
            "id": model["id"],
            "name": model["name"],
            "family": model["family"],
            "variant": model["variant"],
            "total_size": total,
            "installed_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "files": written,
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        final = model_dir(model_id)
        if final.exists():
            shutil.rmtree(final)
        os.replace(staging, final)
        with _LOCK:
            job["bytes_done"] = total
            job["percent"] = 100.0
            job["eta"] = 0
            job["file"] = ""
            job["status"] = "done"
    except _Cancelled:
        shutil.rmtree(staging, ignore_errors=True)
        with _LOCK:
            _JOBS.pop(model_id, None)
    except Exception as e:  # noqa: BLE001
        shutil.rmtree(staging, ignore_errors=True)
        with _LOCK:
            job["status"] = "failed"
            job["error"] = str(e)[:300]
            job["speed"] = 0
            job["eta"] = 0


def start_download(model_id: str) -> dict:
    """启动后台下载；模型不存在抛 KeyError，已安装/正在下载直接返回当前状态。"""
    model = get_model(model_id)
    if model is None:
        raise KeyError(model_id)
    with _LOCK:
        job = _JOBS.get(model_id)
        if job is not None and job.get("status") in _ACTIVE_STATES:
            return _state_of(model_id)
        if installed_info(model_id) is not None:
            return _state_of(model_id)
        staging = _staging_dir(model_id)
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        total = sum(int(f.get("size") or 0) for f in model["files"])
        _JOBS[model_id] = {
            "status": "downloading",
            "bytes_done": 0,
            "bytes_total": total,
            "percent": 0.0,
            "speed": 0,
            "eta": 0,
            "file": "",
            "error": "",
            "started_at": time.time(),
            "_last_t": time.time(),
            "_last_b": 0,
            "_cancel": threading.Event(),
        }
        job = _JOBS[model_id]
        t = threading.Thread(target=_run, args=(model_id, model, job), daemon=True, name=f"ocr-dl-{model_id}")
        job["_thread"] = t
        t.start()
    return _state_of(model_id)


def cancel_download(model_id: str) -> dict:
    """请求取消下载；下载线程会在下一个分块处退出并清理临时文件。"""
    with _LOCK:
        job = _JOBS.get(model_id)
        if job is not None and job.get("status") in ("downloading", "verifying"):
            job["status"] = "cancelling"
            job["_cancel"].set()
    return _state_of(model_id)


def remove_model(model_id: str) -> None:
    """删除本地模型文件（进行中的下载需先取消）。"""
    with _LOCK:
        job = _JOBS.get(model_id)
        if job is not None and job.get("status") in _ACTIVE_STATES:
            raise RuntimeError("模型正在下载中，请先取消下载再删除")
        _JOBS.pop(model_id, None)
    shutil.rmtree(model_dir(model_id), ignore_errors=True)
    shutil.rmtree(_staging_dir(model_id), ignore_errors=True)


def wait_job(model_id: str, timeout: float = 10.0) -> None:
    """等待进行中的下载线程结束（测试用）。"""
    with _LOCK:
        job = _JOBS.get(model_id)
        t = job.get("_thread") if job else None
    if t is not None:
        t.join(timeout)
