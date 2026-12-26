"""远程适配器抽象基类。

所有适配器统一以「逻辑路径」组织对象：<kind>/<filename>，例如 files/20261220-110000-uploads.tar.gz。
子类只需实现 upload / list_objects / delete / close，保留策略由上层统一调用。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from ..config import RemoteCfg


class RemoteBase(ABC):
    def __init__(self, cfg: RemoteCfg):
        self.cfg = cfg
        self.name = cfg.name

    @abstractmethod
    def upload(self, local_path: Path, kind: str, filename: str) -> None:
        """上传本地文件到 <kind>/<filename>。"""

    @abstractmethod
    def list_objects(self, kind: str) -> list[dict]:
        """列出 <kind>/ 下对象，返回 [{"key":..., "name":..., "mtime":datetime?}]。"""

    @abstractmethod
    def delete(self, key: str) -> None:
        """删除指定 key。"""

    @abstractmethod
    def download(self, key: str, local_path: Path) -> None:
        """下载 key 到本地路径。"""

    def close(self) -> None:
        """释放资源，默认空实现。"""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False
