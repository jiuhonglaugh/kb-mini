"""重排序接口轻量熔断（进程内，不持久化）。"""
from __future__ import annotations

import threading
import time


class RerankError(Exception):
    """重排序调用失败（文案已友好化，可直接作为降级原因展示）。"""


_BREAKER_THRESHOLD = 3
_BREAKER_COOLDOWN = 60.0
_breaker: dict[int, dict] = {}
_breaker_lock = threading.Lock()


def circuit_open(profile_id: int) -> bool:
    """该接口是否处于熔断冷却期。"""
    pid = int(profile_id or 0)
    if pid <= 0:
        return False
    now = time.time()
    with _breaker_lock:
        st = _breaker.get(pid)
        if not st:
            return False
        until = float(st.get("until") or 0)
        if until and now < until:
            return True
        if until and now >= until:
            # 冷却结束，放行并清零计数重新观察
            _breaker.pop(pid, None)
        return False


def note_success(profile_id: int) -> None:
    with _breaker_lock:
        _breaker.pop(int(profile_id or 0), None)


def note_failure(profile_id: int) -> None:
    pid = int(profile_id or 0)
    if pid <= 0:
        return
    with _breaker_lock:
        st = _breaker.setdefault(pid, {"fails": 0, "until": 0.0})
        st["fails"] = int(st.get("fails") or 0) + 1
        if st["fails"] >= _BREAKER_THRESHOLD:
            st["until"] = time.time() + _BREAKER_COOLDOWN


def reset_breaker() -> None:
    """清空熔断状态（测试用）。"""
    with _breaker_lock:
        _breaker.clear()
