"""S3 兼容适配器（AWS S3 / MinIO / 腾讯云 COS / 阿里云 OSS）。

用 httpx + 手写 AWS Signature V4，避免引入 boto3 重依赖。
主流 S3 兼容服务都支持 SigV4；COS/OSS 开启 SigV4 兼容即可。
path_style=True 时用 host/bucket/key，适合 MinIO 与自建。
"""
from __future__ import annotations

import hashlib
import hmac
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import httpx

from ..config import RemoteCfg
from .base import RemoteBase

ALGORITHM = "AWS4-HMAC-SHA256"


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret: str, date: str, region: str, service: str) -> bytes:
    k = _hmac(("AWS4" + secret).encode("utf-8"), date)
    k = _hmac(k, region)
    k = _hmac(k, service)
    return _hmac(k, "aws4_request")


class S3Remote(RemoteBase):
    def __init__(self, cfg: RemoteCfg):
        super().__init__(cfg)
        self.endpoint = cfg.endpoint.rstrip("/")
        self.bucket = cfg.bucket
        self.region = cfg.region
        self.ak = cfg.access_key
        self.sk = cfg.secret_key
        self.prefix = cfg.prefix.strip("/")
        self.path_style = cfg.path_style
        self.client = httpx.Client(timeout=60)

    def _base(self) -> str:
        if self.path_style:
            return f"{self.endpoint}/{self.bucket}"
        return self.endpoint.replace("://", f"://{self.bucket}.", 1)

    def _key(self, kind: str, filename: str) -> str:
        parts = [p for p in (self.prefix, kind, filename) if p]
        return "/".join(parts)

    def _request(self, method: str, key: str, *, body: bytes | None = None,
                 params: dict | None = None, headers: dict | None = None) -> httpx.Response:
        parsed = urllib.parse.urlparse(self.endpoint)
        host = parsed.netloc
        if not self.path_style:
            host = f"{self.bucket}.{host}"

        if self.path_style:
            # 路径含 bucket：/bucket/key
            canonical_uri = "/" + "/".join(urllib.parse.quote(p, safe="")
                                           for p in [self.bucket] + ([key] if key else []))
            path = "/" + "/".join(urllib.parse.quote(p, safe="")
                                  for p in [self.bucket] + ([key] if key else []))
        else:
            canonical_uri = "/" + "/".join(urllib.parse.quote(p, safe="")
                                           for p in (key.split("/") if key else []))
            path = canonical_uri
        url = f"{parsed.scheme}://{host}{path}"

        canonical_query = urllib.parse.urlencode(sorted((params or {}).items()))
        if canonical_query:
            url += "?" + canonical_query

        now = datetime.now(timezone.utc)
        amzdate = now.strftime("%Y%m%dT%H%M%SZ")
        datestamp = now.strftime("%Y%m%d")

        payload_hash = hashlib.sha256(body or b"").hexdigest()
        h = {
            "host": host,
            "x-amz-content-sha256": payload_hash,
            "x-amz-date": amzdate,
        }
        if headers:
            h.update({k.lower(): v for k, v in headers.items()})

        signed_headers = ";".join(sorted(h))
        canonical_headers = "".join(f"{k}:{h[k].strip()}\n" for k in sorted(h))
        canonical_request = "\n".join([
            method, canonical_uri, canonical_query,
            canonical_headers, signed_headers, payload_hash,
        ])
        scope = f"{datestamp}/{self.region}/s3/aws4_request"
        string_to_sign = "\n".join([
            ALGORITHM, amzdate, scope,
            hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
        ])
        sig = _signing_key(self.sk, datestamp, self.region, "s3")
        signature = hmac.new(sig, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
        h["Authorization"] = (
            f"{ALGORITHM} Credential={self.ak}/{scope}, "
            f"SignedHeaders={signed_headers}, Signature={signature}"
        )
        return self.client.request(method, url, headers=h, content=body)

    def upload(self, local_path: Path, kind: str, filename: str) -> None:
        key = self._key(kind, filename)
        data = local_path.read_bytes()
        r = self._request("PUT", key, body=data, headers={"Content-Type": "application/octet-stream"})
        if r.status_code // 100 != 2:
            raise RuntimeError(f"S3 上传失败 {r.status_code}: {r.text[:200]}")

    def list_objects(self, kind: str) -> list[dict]:
        prefix = "/".join(p for p in (self.prefix, kind) if p) + "/"
        params = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
        r = self._request("GET", "", params=params)
        if r.status_code // 100 != 2:
            raise RuntimeError(f"S3 列举失败 {r.status_code}: {r.text[:200]}")
        out = []
        import xml.etree.ElementTree as ET
        root = ET.fromstring(r.text)
        ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
        for obj in root.findall(".//s3:Contents", ns):
            key = obj.findtext("s3:Key", "", ns)
            lm = obj.findtext("s3:LastModified", "", ns)
            mtime = None
            if lm:
                try:
                    mtime = datetime.fromisoformat(lm.replace("Z", "+00:00"))
                except ValueError:
                    pass
            out.append({"key": key, "name": key.rsplit("/", 1)[-1], "mtime": mtime})
        return out

    def delete(self, key: str) -> None:
        r = self._request("DELETE", key)
        if r.status_code // 100 != 2 and r.status_code != 404:
            raise RuntimeError(f"S3 删除失败 {r.status_code}: {r.text[:200]}")

    def download(self, key: str, local_path: Path) -> None:
        r = self._request("GET", key)
        if r.status_code // 100 != 2:
            raise RuntimeError(f"S3 下载失败 {r.status_code}: {r.text[:200]}")
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(r.content)

    def close(self) -> None:
        self.client.close()
