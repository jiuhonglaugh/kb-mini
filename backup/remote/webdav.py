"""WebDAV 适配器（群晖/威联通/坚果云等 NAS 常见协议）。

用 httpx 发标准 WebDAV 方法：MKCOL 建目录、PUT 上传、PROPFIND 列举、DELETE 删除、GET 下载。
认证：默认 Basic；若服务器用 Digest 挑战（WWW-Authenticate: Digest），自动切换到 Digest 重试，
兼容仅允许 Digest 的 NAS。认证/权限错误会抛错，不再静默吞掉（否则 401 会误报成功）。
"""
from __future__ import annotations

import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import httpx

from ..config import RemoteCfg
from .base import RemoteBase


class WebDAVRemote(RemoteBase):
    DAV_NS = "{DAV:}"

    def __init__(self, cfg: RemoteCfg):
        super().__init__(cfg)
        self.base = cfg.url.rstrip("/")
        self.username = cfg.username
        self.password = cfg.password
        # 把 URL 拆成「站点根 + 路径段」，便于从站点根开始逐段补齐父目录。
        # 例：http://host:5005/back_up/kb-mini → origin=http://host:5005, segments=[back_up, kb-mini]
        _split = urllib.parse.urlsplit(self.base)
        self._origin = f"{_split.scheme}://{_split.netloc}"
        self._base_segments = [urllib.parse.unquote(p) for p in _split.path.split("/") if p]
        # Basic 认证（httpx 的 auth=(user, pass) 即 Basic）
        self._basic_auth = (cfg.username, cfg.password) if cfg.username else None
        self._digest_auth = (httpx.DigestAuth(cfg.username, cfg.password)
                            if cfg.username else None)
        self._use_digest = False
        self.client = self._new_client()

    def _new_client(self) -> httpx.Client:
        auth = self._digest_auth if self._use_digest else self._basic_auth
        return httpx.Client(timeout=60, auth=auth, follow_redirects=True)

    def _url(self, key: str) -> str:
        parts = [urllib.parse.quote(p, safe="") for p in key.split("/") if p]
        return self.base + "/" + "/".join(parts)

    def _full_url(self, segments: list[str]) -> str:
        """从站点根拼接完整 URL，用于创建基础路径里的各级父目录。"""
        return self._origin + "/" + "/".join(
            urllib.parse.quote(p, safe="") for p in segments
        )

    @staticmethod
    def _hint(code: int, action: str, challenge: str = "") -> str:
        """把状态码翻译成能直接定位原因的短句，避免把响应体 XML 贴给前端。"""
        reason = {
            401: "认证失败：请检查用户名/密码；若 NAS 仅允许 Digest 或需应用专用密码，请改用对应凭据；路径可能需含 /webdav 前缀",
            403: "无写入权限：账号对备份目录没有写权限，或上级目录不存在且无建目录权限（请在 NAS 上确认该共享文件夹对账号可读写）",
            404: "路径不存在，请检查 URL 是否填对（群晖 WebDAV 通常为 http://IP:5005/webdav/共享文件夹）",
            405: "服务器不允许该方法",
            409: "父目录不存在或路径冲突，请检查目录结构",
            423: "资源被锁定，请稍后重试",
            507: "服务器存储空间不足",
        }.get(code, "")
        msg = f"WebDAV {action}失败({code})" + (f"：{reason}" if reason else "")
        if code == 401 and challenge:
            msg += f" [服务器挑战: {challenge[:80]}]"
        return msg

    def _request(self, method: str, url: str, **kw) -> httpx.Response:
        """发请求；Basic 遇 401 且服务器挑战 Digest 时自动切换 Digest 重试一次。"""
        r = self.client.request(method, url, **kw)
        if (r.status_code == 401 and not self._use_digest
                and self._digest_auth is not None):
            challenge = r.headers.get("WWW-Authenticate", "")
            if "digest" in challenge.lower():
                self._use_digest = True
                self.client.close()
                self.client = self._new_client()
                r = self.client.request(method, url, **kw)
        return r

    def _ensure_dirs(self, kind: str) -> None:
        # 从 WebDAV 站点根开始逐段建目录：先补齐配置 URL 里的基础路径
        # （如 back_up/kb-mini），再建 kind（如 sqlite/files）。这样即使父目录
        # 不存在，也能逐级 MKCOL 创建，不再因 409 失败。
        # 先 PROPFIND 探测，已存在则跳过 MKCOL —— 兼容对已存在目录返回 403/405
        # 的 NAS（群晖/威联通等实现不一致）。
        segments: list[str] = []
        for p in self._base_segments + [x for x in kind.split("/") if x]:
            segments.append(p)
            url = self._full_url(segments)
            probe = self._request("PROPFIND", url, headers={"Depth": "0"})
            if probe.status_code in (200, 207):  # 目录已存在
                continue
            r = self._request("MKCOL", url)
            if r.status_code in (200, 201, 204, 405):
                continue
            raise RuntimeError(self._hint(r.status_code, f"创建目录[{'/'.join(segments)}]",
                                          r.headers.get("WWW-Authenticate", "")))

    def upload(self, local_path: Path, kind: str, filename: str) -> None:
        # 惰性建目录：平时直接 PUT，不做任何额外的 PROPFIND/MKCOL 探测，
        # 保持与"未加自动建目录功能"时一致的请求量，避免对共享文件夹根的
        # 密集探测触发部分 NAS（如群晖）的 WebDAV 状态异常（需重启服务恢复）。
        # 父目录不存在时各家返回不一致：RFC 标准是 409，不少 NAS/Nextcloud 返回 404，
        # 群晖/部分实现直接返回 403（与"确实没权限"同码，无法只看状态码区分）。
        # 因此 404/409/403 都先尝试逐级补齐目录（已存在会自动跳过），再重试一次 PUT；
        # 目录建不出来时，把建目录那一步的准确原因带出来，而不是笼统报"没有权限"。
        url = self._url(f"{kind}/{filename}")
        data = local_path.read_bytes()
        r = self._request("PUT", url, content=data)
        mk_err: RuntimeError | None = None
        if r.status_code in (403, 404, 409):
            try:
                self._ensure_dirs(kind)
            except RuntimeError as e:
                mk_err = e
            if mk_err is None:
                r = self._request("PUT", url, content=data)
            elif r.status_code in (404, 409):
                raise mk_err
        if r.status_code not in (200, 201, 204):
            msg = self._hint(r.status_code, "上传", r.headers.get("WWW-Authenticate", ""))
            if r.status_code == 403 and mk_err is not None:
                msg += f"（自动创建目录 {kind}/ 也失败：{mk_err}）"
            raise RuntimeError(msg)

    def list_objects(self, kind: str) -> list[dict]:
        r = self._request("PROPFIND", self._url(kind), headers={"Depth": "1"})
        # 认证/权限/服务端错误必须抛错，否则测试连接会把 401 误报成成功
        if r.status_code == 404:
            return []  # 目录尚不存在属正常（首次备份前列举），视为空
        if r.status_code == 403:
            # 有些 NAS（如群晖）对「尚不存在的子目录」返回 403 而不是 404：
            # 再探一下配置的基础路径，基础路径能访问就说明只是 kind 子目录还没建 → 按空处理；
            # 基础路径也 403/401 才是真的没权限，走下面的报错。
            probe = self._request("PROPFIND", self.base, headers={"Depth": "0"})
            if probe.status_code in (200, 207):
                return []
        if r.status_code not in (200, 207):
            raise RuntimeError(self._hint(r.status_code, "列举",
                                          r.headers.get("WWW-Authenticate", "")))
        out = []
        try:
            root = ET.fromstring(r.text)
        except ET.ParseError:
            return []
        base_url = self._url(kind).rstrip("/")
        for resp in root.findall(f"{self.DAV_NS}response"):
            href = resp.findtext(f"{self.DAV_NS}href", "")
            if not href:
                continue
            name = urllib.parse.unquote(href.rstrip("/").rsplit("/", 1)[-1])
            if not name or name.rstrip("/") == kind.rstrip("/"):
                continue
            # 跳过集合目录
            is_dir = resp.find(f".//{self.DAV_NS}collection") is not None
            if is_dir:
                continue
            mtime = None
            lm = resp.findtext(f".//{self.DAV_NS}getlastmodified", "")
            if lm:
                try:
                    from email.utils import parsedate_to_datetime
                    mtime = parsedate_to_datetime(lm)
                except Exception:
                    pass
            out.append({"key": f"{kind}/{name}", "name": name, "mtime": mtime})
        return out

    def delete(self, key: str) -> None:
        r = self._request("DELETE", self._url(key))
        if r.status_code not in (200, 202, 204, 404):
            raise RuntimeError(self._hint(r.status_code, "删除",
                                          r.headers.get("WWW-Authenticate", "")))

    def download(self, key: str, local_path: Path) -> None:
        r = self._request("GET", self._url(key))
        if r.status_code // 100 != 2:
            raise RuntimeError(self._hint(r.status_code, "下载",
                                          r.headers.get("WWW-Authenticate", "")))
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(r.content)

    def close(self) -> None:
        self.client.close()
