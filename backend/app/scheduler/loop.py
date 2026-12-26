"""统一调度器：调度节拍循环与到点判定。"""
from __future__ import annotations

import time
from datetime import datetime

from . import common as C
from .common import Job
from .backup import _run_on_start_backups, _tick_backup
from .queue import submit


def _loop(gen: int) -> None:
    # 启动时立即跑一次 run_on_start 的备份目标（与原独立守护进程语义一致）
    try:
        _run_on_start_backups()
    except Exception as e:  # noqa: BLE001
        print(f"[scheduler] 启动备份检查失败：{str(e)[:160]}")
    while True:
        with C._cv:
            if gen != C._gen or C._stop.is_set():
                return
        try:
            tick()
        except Exception as e:  # noqa: BLE001
            print(f"[scheduler] 调度检查异常：{str(e)[:160]}")
        # 等到下一个完整节拍（submit/登记的 notify 不应触发提前 tick）
        deadline = time.monotonic() + C.TICK_SECONDS
        with C._cv:
            while gen == C._gen and not C._stop.is_set():
                remain = deadline - time.monotonic()
                if remain <= 0:
                    break
                C._cv.wait(timeout=remain)
            if gen != C._gen or C._stop.is_set():
                return


def tick(now_dt: datetime | None = None) -> list[dict]:
    """执行一次到点判定：命中则提交作业，返回本次新提交作业的快照。"""
    now_dt = now_dt or datetime.now()
    created: list[Job] = []
    try:
        created += _tick_cleanup(now_dt)
    except Exception as e:  # noqa: BLE001
        print(f"[scheduler] 清理判定失败：{str(e)[:160]}")
    try:
        created += _tick_backup(now_dt)
    except Exception as e:  # noqa: BLE001
        print(f"[scheduler] 备份判定失败：{str(e)[:160]}")
    try:
        # 每日指标快照（容量趋势）：当天首次调度时写入一条，后续 tick 只做主键查询
        from .. import monitoring
        monitoring.ensure_snapshot(now_dt.strftime("%Y-%m-%d"))
    except Exception as e:  # noqa: BLE001
        print(f"[scheduler] 指标快照失败：{str(e)[:160]}")
    return [j.snapshot() for j in created]


def _tick_cleanup(now_dt: datetime) -> list[Job]:
    from .. import cleanup

    cfg = cleanup.get_config()
    if not cfg.get("enabled"):
        return []
    if now_dt.strftime("%H:%M") != str(cfg.get("run_time") or "03:00"):
        return []
    today = now_dt.strftime("%Y-%m-%d")
    if C._last_cleanup_date == today:
        return []
    C._last_cleanup_date = today
    job = submit("cleanup", lambda: cleanup.run(operator="scheduler", trigger="auto"),
                 title="每日自动清理", trigger="schedule")
    return [job]
