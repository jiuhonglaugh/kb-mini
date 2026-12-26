"""备份服务公共层：路径常量、CLI 调用桥接与错误翻译。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

# kb-app 根目录（本文件在 kb-app/backend/app/backup_service/）
PROJECT_DIR = Path(__file__).resolve().parents[3]
BACKUP_DIR = PROJECT_DIR / "backup"
# 备份配置路径：默认 backup/config.json，可用 BACKUP_CONFIG 覆盖（与 backup/config.py 一致）。
# Docker 部署时把它指到已持久化的 backups 目录（如 /app/backups/config.json），
# 这样无需为单个配置文件单建卷，且宿主机可直接查看/编辑。
CONFIG_PATH = Path(os.environ.get("BACKUP_CONFIG", str(BACKUP_DIR / "config.json")))
if not CONFIG_PATH.is_absolute():
    CONFIG_PATH = PROJECT_DIR / CONFIG_PATH
EXAMPLE_PATH = BACKUP_DIR / "config.example.json"
SCHED_PID_FILE = BACKUP_DIR / "scheduler.pid"
PYTHON = sys.executable

# 直接在进程内加载/校验配置，避免为一次校验启动 Python 子进程（约 2 秒开销）
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))
from backup.config import Config  # noqa: E402


def _extract_cli_json(out: str):
    """从 CLI 输出中提取末尾的 JSON 结果。

    CLI 会先打印进度日志（如「任务[手动备份]开始」），其中可能带 [] / {}，
    所以不能取第一个括号，而是从最后一行往前找能完整解析的 JSON 块。
    """
    text = (out or "").strip()
    if not text:
        return None
    lines = text.splitlines()
    for i in range(len(lines) - 1, -1, -1):
        s = lines[i].lstrip()
        if not s or s[0] not in "{[":
            continue
        try:
            return json.loads("\n".join(lines[i:]))
        except json.JSONDecodeError:
            continue
    # 兜底：JSON 与进度前缀在同一行（取最后一个 '{' / '[' 尝试解析）
    for ch in ("{", "["):
        idx = text.rfind(ch)
        if idx >= 0:
            try:
                return json.loads(text[idx:])
            except json.JSONDecodeError:
                continue
    return None


def _run_cli(args: list[str], timeout: int = 600) -> dict:
    cmd = [PYTHON, "-m", "backup.cli", "--config", str(CONFIG_PATH)] + args
    proc = subprocess.run(cmd, cwd=str(PROJECT_DIR), capture_output=True, text=True,
                          timeout=timeout, encoding="utf-8", errors="replace")
    out = proc.stdout.strip()
    data = _extract_cli_json(out)
    if proc.returncode != 0:
        detail = ""
        if isinstance(data, dict):
            detail = data.get("error", "")
        msg = detail or proc.stderr.strip() or out[-300:] or "备份工具执行失败"
        # 诊断：把子进程完整输出落盘（不暴露给前端），便于定位 web 进程内调用失败的原因
        try:
            diag = (f"cmd={cmd}\nreturncode={proc.returncode}\n"
                    f"--- stdout({len(proc.stdout or '')}) ---\n{proc.stdout}\n"
                    f"--- stderr({len(proc.stderr or '')}) ---\n{proc.stderr}\n")
            (BACKUP_DIR / "cli_error.log").open("a", encoding="utf-8").write(diag + "=" * 60 + "\n")
        except Exception:
            pass
        # 备份已生成 manifest 且状态为 failed（CLI 以非 0 退出）：返回结构化结果，
        # 让前端能显示失败原因（而不是抛 500 丢失 run_id / error / logs）。
        if isinstance(data, dict) and data.get("status") == "failed":
            return {"ok": False, "data": data, "error": detail or "备份失败", "log": out[:4000]}
        raise RuntimeError(msg)
    return {"ok": True, "data": data, "log": out[:4000]}


def _validate_config_file() -> None:
    cmd = [PYTHON, "-m", "backup.cli", "--config", str(CONFIG_PATH), "validate"]
    proc = subprocess.run(cmd, cwd=str(PROJECT_DIR), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise ValueError(proc.stderr.strip() or "配置校验失败")


def _friendly_err(e: Exception) -> str:
    """把底层异常翻译成一句能直接定位原因的人话，避免前端显示整段 traceback。"""
    s = str(e)
    # 远程驱动已给出精确人话（含"请检查"/"请稍后"），直接放行，避免二次翻译丢失原因
    if "请检查" in s or "请稍后" in s:
        lines = [l.strip() for l in s.splitlines() if l.strip()]
        return (lines[-1] if lines else s)[:180]
    low = s.lower()
    if "10061" in s or "积极拒绝" in s or "connection refused" in low or "econnrefused" in low:
        return "连接被拒绝：请检查地址与端口是否正确、服务是否已启动"
    if "getaddrinfo" in low or "nameresolution" in low or "域名" in s or "nodename nor servname" in low:
        return "域名无法解析：请检查地址是否正确"
    if "timeout" in low or "timed out" in low or "超时" in s:
        return "连接超时：请检查网络连通性与地址"
    if "authentication failed" in low or "permission denied" in low:
        return "认证失败：请检查 SSH 用户名、密码或私钥"
    if any(x in low for x in ("401", "403", "accessdenied", "signaturedoesnotmatch", "invalidaccesskey", "invalidsecretkey")) or "认证" in s:
        return "认证失败：请检查账号、密码 / 密钥是否正确"
    if "404" in s or "nosuchbucket" in low or "not found" in low:
        return "目标不存在：请检查 Bucket / 远程目录 / URL 是否正确"
    lines = [l.strip() for l in s.splitlines() if l.strip()]
    return (lines[-1] if lines else s)[:180]
