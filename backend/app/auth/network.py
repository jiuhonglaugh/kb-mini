"""客户端 IP 解析：供 ASGI 中间件 / MCP 工具层 / 认证依赖统一复用。

安全约定（防代理头伪造）：
- 默认**不信任**任何代理头，审计与登录限流一律使用 TCP 直连对端地址；
- 仅当 `TRUST_PROXY_HEADERS=true` **且**直连对端命中 `TRUSTED_PROXIES`（IP / CIDR 白名单）
  时才采纳 `X-Forwarded-For` / `X-Real-IP`，且只从右向左取第一个「非可信代理」地址，
  客户端自带的左侧伪造段一律丢弃；头里出现非法 IP 时整条链作废，回退直连地址。
- 未配置 `TRUSTED_PROXIES` 时即使打开了开关也不采纳代理头（fail-closed）。
"""
from __future__ import annotations

import ipaddress
from functools import lru_cache

from fastapi import Request

from ..config import settings

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network


def parse_ip(value) -> IPAddress | None:
    """把 `1.2.3.4` / `1.2.3.4:5678` / `[::1]:8010` / `::ffff:1.2.3.4` 解析为 IP 对象。

    非法值返回 None；IPv4-mapped IPv6 归一化为 IPv4，便于和 IPv4 白名单比较。
    """
    if isinstance(value, bytes):
        value = value.decode("latin-1", "ignore")
    s = str(value or "").strip()
    if not s:
        return None
    if s.startswith("["):  # [::1]:8010
        end = s.find("]")
        if end == -1:
            return None
        s = s[1:end]
    elif s.count(":") == 1 and "." in s:  # 1.2.3.4:5678（纯 IPv4 带端口）
        s = s.split(":", 1)[0]
    try:
        ip = ipaddress.ip_address(s)
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip


@lru_cache(maxsize=32)
def _parse_networks(raw: str) -> tuple[IPNetwork, ...]:
    nets: list[IPNetwork] = []
    for part in str(raw or "").replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            nets.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            continue  # 非法条目忽略，不放大信任面
    return tuple(nets)


def trusted_proxy_networks() -> tuple[IPNetwork, ...]:
    """当前配置的可信反代网段（来自 settings.trusted_proxies）。"""
    return _parse_networks(str(getattr(settings, "trusted_proxies", "") or ""))


def _in_networks(ip: IPAddress | None, nets: tuple[IPNetwork, ...]) -> bool:
    if ip is None:
        return False
    for net in nets:
        if ip.version == net.version and ip in net:
            return True
    return False


def is_trusted_proxy_peer(direct_host: str) -> bool:
    """直连对端是否属于已配置的可信反向代理（同时要求总开关打开）。"""
    if not getattr(settings, "trust_proxy_headers", False):
        return False
    nets = trusted_proxy_networks()
    if not nets:
        return False  # 没配白名单 => 一律不信任代理头（fail-closed）
    return _in_networks(parse_ip(direct_host), nets)


def _normalize_direct(direct_host: str) -> str:
    ip = parse_ip(direct_host)
    return str(ip) if ip is not None else str(direct_host or "").strip()


def resolve_ip(headers, direct_host: str = "") -> str:
    """解析请求的真实客户端 IP。

    headers: 大小写不敏感的映射（Starlette Headers 或 dict），可能含 X-Forwarded-For / X-Real-IP。
    direct_host: TCP 直连对端地址（ASGI scope["client"][0]）。

    - 关闭代理头信任（默认）：直接返回直连对端地址，请求头一概不采纳。
    - 打开且直连对端命中 TRUSTED_PROXIES：从右向左遍历 X-Forwarded-For，跳过可信反代，
      取第一个非可信地址作为客户端；无可用 XFF 时再看 X-Real-IP（须为合法 IP）。
    - 打开但直连对端不在白名单：视为客户端直连，忽略所有代理头。
    """
    direct = _normalize_direct(direct_host)
    if not is_trusted_proxy_peer(direct_host):
        return direct

    def hget(name: str) -> str:
        if not headers:
            return ""
        v = headers.get(name)  # Starlette Headers：大小写不敏感
        if v is None:  # 普通 dict：大小写不敏感兜底（ASGI 层转成的小写 str dict）
            target = name.lower()
            for k, val in headers.items():
                kk = k.decode("latin-1", "ignore") if isinstance(k, bytes) else str(k)
                if kk.lower() == target:
                    v = val
                    break
        if isinstance(v, bytes):
            v = v.decode("latin-1", "ignore")
        return (v or "").strip()

    nets = trusted_proxy_networks()
    fwd = hget("X-Forwarded-For")
    if fwd:
        chain: list[IPAddress] = []
        for raw in fwd.split(","):
            ip = parse_ip(raw)
            if ip is None:
                chain = []  # 任意一段非法 => 整条 XFF 作废，不采信
                break
            chain.append(ip)
        for ip in reversed(chain):
            if not _in_networks(ip, nets):
                return str(ip)  # 最右侧第一个非可信地址 = 反代亲眼看到的客户端
        # XFF 里全是可信反代地址：无法定位更外层客户端，回退直连对端

    real = parse_ip(hget("X-Real-IP"))
    if real is not None:
        return str(real)
    return direct


def client_ip(request: Request) -> str:
    return resolve_ip(request.headers, request.client.host if request.client else "")
