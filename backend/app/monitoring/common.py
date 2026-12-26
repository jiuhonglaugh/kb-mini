"""运维监控公共工具：UTC 时间/日期键、目录统计、权限条件拼接与耗时分位数。"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path


def _utc_now() -> datetime:
    """审计表时间由 SQLite datetime('now') 写入（UTC），这里统一用 UTC 无时区时间比较。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso_utc(text: str | None) -> str:
    """SQLite datetime('now') 存的 UTC 字符串 → 带 Z 的 ISO 字符串，供前端转本地时间显示。"""
    t = str(text or "").strip()
    if len(t) >= 19 and t[4] == "-" and t[10] in (" ", "T"):
        return t[:10] + "T" + t[11:19] + "Z"
    return t


def _dir_stats(path: Path) -> tuple[int, int]:
    """递归统计目录占用字节数与文件数；目录不存在或不可读时返回 (0, 0)。"""
    total, files = 0, 0
    try:
        for root, _dirs, names in os.walk(path):
            for n in names:
                try:
                    total += os.path.getsize(os.path.join(root, n))
                    files += 1
                except OSError:
                    continue
    except OSError:
        pass
    return total, files


def _day_keys(days: int) -> list[str]:
    """近 N 天的日期键（UTC，升序），与 SQLite datetime('now') 的日期口径一致。"""
    return [(_utc_now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(max(1, int(days)) - 1, -1, -1)]


def _cond_sql(cond: tuple[str, list] | None, prefix: str = " AND ") -> tuple[str, list]:
    """把「范围条件」(条件 SQL, 参数) 拼成带前缀的片段；空条件返回空串。"""
    if cond and cond[0]:
        return f"{prefix}({cond[0]})", list(cond[1] or [])
    return "", []


def _scope_in(col: str, kb_ids: list[int] | None) -> tuple[str, list]:
    """知识库范围条件：None=不限；空列表=恒假。"""
    if kb_ids is None:
        return "1=1", []
    if not kb_ids:
        return "0", []
    return f"{col} IN ({','.join('?' for _ in kb_ids)})", [int(x) for x in kb_ids]


def _stat(vals: list[int]) -> dict:
    """耗时统计：样本数、平均、中位、P95、最大（毫秒）。"""
    if not vals:
        return {"count": 0, "avg_ms": 0, "p50_ms": 0, "p95_ms": 0, "max_ms": 0}
    s = sorted(vals)
    n = len(s)

    def q(p: int) -> int:
        idx = min(n - 1, max(0, -(-p * n // 100) - 1))  # nearest-rank
        return s[idx]

    return {
        "count": n,
        "avg_ms": int(round(sum(s) / n)),
        "p50_ms": q(50),
        "p95_ms": q(95),
        "max_ms": s[-1],
    }


def _parse_sql_dt(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.strptime(str(text)[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None
