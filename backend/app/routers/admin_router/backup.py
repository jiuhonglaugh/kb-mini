"""备份与恢复、统一调度器（仅管理员，全局）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from ... import auth, backup_service, scheduler
from .common import _admin

router = APIRouter()


# ---------- 备份与恢复（仅管理员，全局）----------
@router.get("/backup/config")
def backup_get_config(admin=Depends(_admin)):
    auth.audit(admin["id"], "web", "backup_get_config")
    return backup_service.get_config()


@router.put("/backup/config")
def backup_save_config(payload: dict, admin=Depends(_admin)):
    try:
        result = backup_service.save_config(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auth.audit(admin["id"], "web", "backup_save_config")
    return result


@router.post("/backup/validate")
def backup_validate(admin=Depends(_admin)):
    try:
        return backup_service.validate()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/backup/run")
def backup_run(admin=Depends(_admin)):
    auth.audit(admin["id"], "web", "backup_run", "manual")
    try:
        return backup_service.run_once()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/backup/run-task")
def backup_run_task(payload: dict, admin=Depends(_admin)):
    index = int(payload.get("index", -1))
    if index < 0:
        raise HTTPException(status_code=400, detail="缺少有效的目标索引")
    auth.audit(admin["id"], "web", "backup_run_task", str(index))
    try:
        return backup_service.run_task(index)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/backup/list")
def backup_list(admin=Depends(_admin)):
    try:
        return backup_service.list_runs()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/backup/records")
def backup_records(admin=Depends(_admin)):
    try:
        return backup_service.list_records()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/backup/inspect")
def backup_inspect(run_id: str, admin=Depends(_admin)):
    """只读预览某个备份的内容树（知识库→文档 / 文件目录），供恢复页右侧展示。"""
    if not run_id:
        raise HTTPException(status_code=400, detail="缺少 run_id")
    try:
        return backup_service.inspect(run_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/backup/remote/save")
def backup_save_remote(payload: dict, admin=Depends(_admin)):
    try:
        index = int(payload.get("index", -1))
        remote = payload.get("remote")
        if not isinstance(remote, dict):
            raise ValueError("缺少 remote 配置")
        result = backup_service.save_remote(index, remote)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    auth.audit(admin["id"], "web", "backup_save_remote", str(remote.get("name", "")))
    return result


@router.post("/backup/remote/delete")
def backup_delete_remote(payload: dict, admin=Depends(_admin)):
    try:
        index = int(payload.get("index", -1))
        result = backup_service.delete_remote(index)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    auth.audit(admin["id"], "web", "backup_delete_remote", str(index))
    return result


@router.post("/backup/test-remote")
def backup_test_remote(payload: dict, admin=Depends(_admin)):
    remote = payload.get("remote")
    name = payload.get("name")
    if not remote and not name:
        raise HTTPException(status_code=400, detail="缺少 remote 或 name")
    try:
        # 编辑弹窗里传 remote（表单草稿，未落盘）；列表里传 name（已保存配置）
        if isinstance(remote, dict) and remote:
            return backup_service.test_remote_draft(remote, probe=bool(payload.get("probe")))
        return backup_service.test_remote(name, probe=bool(payload.get("probe")))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/backup/restore")
def backup_restore(payload: dict, admin=Depends(_admin)):
    auth.audit(admin["id"], "web", "backup_restore", str(payload.get("run_id", "")))
    try:
        return backup_service.restore(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/backup/scheduler")
def backup_scheduler_status(admin=Depends(_admin)):
    return backup_service.scheduler_status()


@router.post("/backup/scheduler/start")
def backup_scheduler_start(admin=Depends(_admin)):
    auth.audit(admin["id"], "web", "backup_scheduler_start")
    return backup_service.start_scheduler()


@router.post("/backup/scheduler/stop")
def backup_scheduler_stop(admin=Depends(_admin)):
    auth.audit(admin["id"], "web", "backup_scheduler_stop")
    return backup_service.stop_scheduler()


@router.get("/scheduler")
def scheduler_status(admin=Depends(_admin)):
    """统一调度器状态：定时清理 / 定时备份 / 近期待执行与历史作业。"""
    return scheduler.status()
