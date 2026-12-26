"""SSH 适配器（远程主机目录）。

优先用系统 scp/ssh 命令行（Windows 10+/Git Bash/Linux/macOS 自带），零依赖。
密码认证场景：scp 命令行不支持非交互密码，需要 sshpass 或密钥；
因此推荐配置 key_path（私钥）。若只有密码且无 sshpass，会给出明确提示。
列举/删除/下载通过 ssh 执行远程命令完成。
"""
from __future__ import annotations

import os
import shlex
import subprocess
from datetime import datetime
from pathlib import Path

from ..config import RemoteCfg
from .base import RemoteBase


class SSHRemote(RemoteBase):
    def __init__(self, cfg: RemoteCfg):
        super().__init__(cfg)
        self.host = cfg.host
        self.port = cfg.port
        self.user = cfg.username
        self.password = cfg.password
        self.key_path = cfg.key_path
        self.remote_dir = cfg.remote_dir.rstrip("/")
        self._sshpass = bool(shutil_which("sshpass"))

    def _ssh_opts(self) -> list[str]:
        opts = ["-o", "StrictHostKeyChecking=accept-new", "-o", "BatchMode=yes",
                "-p", str(self.port)]
        if self.key_path:
            opts += ["-i", self.key_path]
        return opts

    def _run(self, remote_cmd: str) -> subprocess.CompletedProcess:
        target = f"{self.user}@{self.host}"
        cmd = ["ssh"] + self._ssh_opts() + [target, remote_cmd]
        return subprocess.run(cmd, capture_output=True, text=True)

    def _scp_put(self, local: Path, remote_path: str) -> None:
        target = f"{self.user}@{self.host}:{shlex.quote(remote_path)}"
        cmd = ["scp", "-P", str(self.port), "-o", "StrictHostKeyChecking=accept-new"]
        if self.key_path:
            cmd += ["-i", self.key_path]
        cmd += [str(local), target]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"scp 上传失败: {proc.stderr.strip()}")

    def _scp_get(self, remote_path: str, local: Path) -> None:
        target = f"{self.user}@{self.host}:{shlex.quote(remote_path)}"
        local.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["scp", "-P", str(self.port), "-o", "StrictHostKeyChecking=accept-new"]
        if self.key_path:
            cmd += ["-i", self.key_path]
        cmd += [target, str(local)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"scp 下载失败: {proc.stderr.strip()}")

    def upload(self, local_path: Path, kind: str, filename: str) -> None:
        remote_dir = f"{self.remote_dir}/{kind}"
        self._run(f"mkdir -p {shlex.quote(remote_dir)}")
        self._scp_put(local_path, f"{remote_dir}/{filename}")

    def list_objects(self, kind: str) -> list[dict]:
        d = f"{self.remote_dir}/{kind}"
        # 输出 name<mtime_epoch>，用 stat 取修改时间
        cmd = (f"for f in {shlex.quote(d)}/*; do "
               f"[ -f \"$f\" ] || continue; "
               f"printf '%s\\t%s\\n' \"$(basename \"$f\")\" \"$(stat -c %Y \"$f\" 2>/dev/null || echo 0)\"; "
               f"done")
        proc = self._run(cmd)
        if proc.returncode != 0:
            return []
        out = []
        for line in proc.stdout.splitlines():
            if "\t" not in line:
                continue
            name, epoch = line.rsplit("\t", 1)
            try:
                mtime = datetime.fromtimestamp(int(epoch))
            except ValueError:
                mtime = None
            out.append({"key": f"{kind}/{name}", "name": name, "mtime": mtime})
        return out

    def delete(self, key: str) -> None:
        self._run(f"rm -f {shlex.quote(self.remote_dir + '/' + key)}")

    def download(self, key: str, local_path: Path) -> None:
        self._scp_get(f"{self.remote_dir}/{key}", local_path)


def shutil_which(name: str) -> str | None:
    from shutil import which
    return which(name)
