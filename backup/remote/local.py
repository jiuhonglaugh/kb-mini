"""本地目录适配器（第二块硬盘 / NAS 挂载点）。"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from ..config import RemoteCfg, PROJECT_DIR
from .base import RemoteBase


class LocalRemote(RemoteBase):
    def __init__(self, cfg: RemoteCfg):
        super().__init__(cfg)
        self.root = Path(cfg.path)
        if not self.root.is_absolute():
            self.root = PROJECT_DIR / self.root
        self.root.mkdir(parents=True, exist_ok=True)

    def upload(self, local_path: Path, kind: str, filename: str) -> None:
        d = self.root / kind
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy2(local_path, d / filename)

    def list_objects(self, kind: str) -> list[dict]:
        d = self.root / kind
        if not d.exists():
            return []
        out = []
        for p in d.iterdir():
            if p.is_file():
                out.append({
                    "key": str(p.relative_to(self.root)).replace("\\", "/"),
                    "name": p.name,
                    "mtime": datetime.fromtimestamp(p.stat().st_mtime),
                })
        return out

    def delete(self, key: str) -> None:
        p = self.root / key
        if p.exists():
            p.unlink()

    def download(self, key: str, local_path: Path) -> None:
        src = self.root / key
        local_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, local_path)
