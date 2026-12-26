"""远程适配器工厂。"""
from __future__ import annotations

from ..config import RemoteCfg
from .base import RemoteBase
from .local import LocalRemote
from .s3 import S3Remote
from .ssh import SSHRemote
from .webdav import WebDAVRemote


def create_remote(cfg: RemoteCfg) -> RemoteBase:
    mapping = {
        "local": LocalRemote,
        "s3": S3Remote,
        "ssh": SSHRemote,
        "webdav": WebDAVRemote,
    }
    if cfg.type not in mapping:
        raise ValueError(f"未知远程类型: {cfg.type}")
    return mapping[cfg.type](cfg)


__all__ = ["RemoteBase", "create_remote", "LocalRemote", "S3Remote", "SSHRemote", "WebDAVRemote"]
