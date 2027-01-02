"""OCR 本地模型仓库路由：模型清单、下载（带进度轮询）、取消、卸载。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .. import auth, ocr
from ..database import get_db
from ..schemas import OkOut

router = APIRouter(prefix="/api/ocr", tags=["ocr"])


@router.get("/gpu/check")
def check_gpu_env(refresh: bool = False, user=Depends(auth.current_user)):
    """后端自动体检本机 GPU 推理环境（只读探测）；refresh=1 跳过 30 秒缓存强制重查。"""
    return ocr.probe_gpu(force=refresh)


@router.get("/gpu/install")
def gpu_install_status(user=Depends(auth.current_user)):
    """自动安装 GPU 组件的进度 / 结果（前端轮询）。"""
    return ocr.gpu_install_status()


@router.post("/gpu/install")
def gpu_install_start(user=Depends(auth.current_user)):
    """后台把 onnxruntime-gpu（+按需 CUDA / cuDNN 运行库）自动装到数据目录 gpu_libs/。

    装完需重启服务生效（POST /api/ocr/gpu/restart）；失败时状态里带原因和输出尾部，
    界面据此提示用户按手动步骤安装。"""
    rt = ocr.local_runtime()
    if not rt.get("available"):
        raise HTTPException(status_code=409, detail=rt.get("reason") or "当前镜像不含本地 OCR 组件，无法安装 GPU 版")
    try:
        st = ocr.gpu_start_install()
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    auth.audit(user["id"], "web", "ocr_gpu_install", st.get("spec") or "")
    return st


@router.post("/gpu/install/cancel")
def gpu_install_cancel(user=Depends(auth.current_user)):
    """取消正在进行的自动安装：结束 pip 进程并清理半成品目录；状态变为 cancelled 后可重新开始。"""
    st = ocr.gpu_cancel_install()
    auth.audit(user["id"], "web", "ocr_gpu_cancel", st.get("state") or "")
    return st


@router.post("/gpu/uninstall")
def gpu_uninstall(user=Depends(auth.current_user)):
    """移除自动安装的 GPU 组件（正被占用时标记为重启后删除）。"""
    try:
        res = ocr.gpu_uninstall()
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    auth.audit(user["id"], "web", "ocr_gpu_uninstall", "removed" if res.get("removed") else "pending_restart")
    return res


@router.post("/gpu/restart")
def gpu_restart(user=Depends(auth.current_user)):
    """重启后端进程，让刚安装 / 刚移除的 GPU 组件生效（同解释器同命令行重新拉起）。"""
    ocr.restart_service()
    auth.audit(user["id"], "web", "ocr_gpu_restart", "")
    return {"ok": True, "message": "服务正在重启，稍等几秒会自动恢复"}


@router.get("/models")
def list_ocr_models(user=Depends(auth.current_user)):
    """支持的本地 OCR 模型清单 + 每个模型的安装/下载状态与进度。

    local_runtime 标出当前镜像能否跑本地 OCR 推理（精简版 slim 不含 rapidocr / onnxruntime，
    available=false、reason 给原因），前端据此禁用本地引擎选项。
    """
    return {"items": ocr.list_models(), "local_runtime": ocr.local_runtime()}


@router.post("/models/{model_id}/download")
def download_ocr_model(model_id: str, user=Depends(auth.current_user)):
    """开始下载模型（后台线程，前端轮询 /models 获取进度）。已安装/下载中直接返回当前状态。"""
    if ocr.get_model(model_id) is None:
        raise HTTPException(status_code=404, detail="不支持的 OCR 模型")
    rt = ocr.local_runtime()
    if not rt.get("available"):
        raise HTTPException(status_code=409, detail=rt.get("reason") or "当前镜像不含本地 OCR 组件")
    try:
        res = ocr.start_download(model_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="不支持的 OCR 模型")
    auth.audit(user["id"], "web", "ocr_model_download", model_id)
    return res


@router.post("/models/{model_id}/cancel")
def cancel_ocr_model(model_id: str, user=Depends(auth.current_user)):
    """取消正在进行的下载并清理临时文件。"""
    if ocr.get_model(model_id) is None:
        raise HTTPException(status_code=404, detail="不支持的 OCR 模型")
    res = ocr.cancel_download(model_id)
    auth.audit(user["id"], "web", "ocr_model_cancel", model_id)
    return res


@router.delete("/models/{model_id}", response_model=OkOut)
def delete_ocr_model(model_id: str, user=Depends(auth.current_user)):
    """删除本地已下载的模型文件；被 OCR 接口引用时拒绝。"""
    if ocr.get_model(model_id) is None:
        raise HTTPException(status_code=404, detail="不支持的 OCR 模型")
    with get_db() as conn:
        rows = conn.execute(
            "SELECT name FROM ocr_profiles WHERE engine='local' AND model_id=? ORDER BY id", (model_id,)
        ).fetchall()
    if rows:
        names = "、".join(r["name"] for r in rows)
        raise HTTPException(
            status_code=409,
            detail=f"该模型被 OCR 接口引用：{names}。请先把这些接口改选其他模型或删除后再卸载。",
        )
    try:
        ocr.remove_model(model_id)
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    auth.audit(user["id"], "web", "ocr_model_delete", model_id)
    return OkOut(message="已删除本地模型文件")
