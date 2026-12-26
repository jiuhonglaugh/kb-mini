"""MCP 传输安全：主机白名单校验（含 CIDR）、SDK TransportSecurityMiddleware 补丁。"""
from __future__ import annotations

import ipaddress
import logging
from functools import lru_cache
from urllib.parse import urlsplit

from mcp.server.transport_security import TransportSecurityMiddleware

from .. import sys_config
from ..config import settings

logger = logging.getLogger(__name__)

# DNS rebinding 保护：FastMCP 在 host=127.0.0.1 时默认只放行 localhost，
# 局域网客户端（如 http://192.168.x.x:8010/mcp）会被判 421 Invalid Host header，
# 进而让新版客户端误报 "Version negotiation failed"。这里保留保护，但把客户端
# 实际使用的地址加入白名单。
#
# 白名单与保护开关的取值顺序：管理员在「安全」页保存的值（app_meta / sys_config）
# 优先；没保存过时回落到环境变量 MCP_ALLOWED_HOSTS / MCP_DISABLE_DNS_REBINDING。
# 改完即时生效、无需重启：SDK 中间件持有下面这个 TransportSecuritySettings 对象引用，
# 每次请求都重新读取字段，refresh_security() 替换字段即可（见该函数说明）。
# 白名单支持三类条目：主机名/精确 IP（可带 :端口 或 :* 通配）、IPv6 方括号写法、以及 CIDR
# 网段（如 192.168.1.0/24，可带 :端口）。CIDR 匹配由本模块替换的 SDK 校验方法实现。
BUILTIN_ALLOWED_HOSTS = ("127.0.0.1:*", "localhost:*", "[::1]:*")  # 始终放行，不可移除
MAX_EXTRA_HOSTS = 200
_HOST_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789.-_:[]")  # 冒号用于 IPv6 字面量


def _split_raw(raw) -> list[str]:
    """把「逗号 / 换行分隔的字符串」或数组切成原始项（只 trim + 小写，不校验）。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        parts = raw.replace("\r", "\n").replace(",", "\n").split("\n")
    elif isinstance(raw, (list, tuple, set)):
        parts = [str(x) for x in raw]
    else:
        return []
    return [p.strip().lower() for p in parts if p.strip()]


def _dedupe(items) -> list[str]:
    out: list[str] = []
    for it in items:
        if it not in out:
            out.append(it)
    return out


_CIDR_HINT = "应形如 192.168.1.0/24（IPv4）或 fd00::/8（IPv6）"


def _canonical_cidr(item: str) -> str:
    """校验并规整一条 CIDR 白名单项（可带端口），返回规范写法；不合法抛 ValueError。

    支持写法：
    - `192.168.1.0/24`         整个网段，任意端口
    - `192.168.1.0/24:8010`    网段，仅该端口
    - `fd00::/8`               IPv6 网段，任意端口
    - `[fd00::]/8:8010`        IPv6 网段 + 指定端口（带端口时必须用方括号）
    主机位不为 0 的写法（如 `192.168.1.5/24`）按所在网络规整为 `192.168.1.0/24`。
    """
    s = item.strip().lower()
    if "://" in s:
        raise ValueError(f"「{item}」不要带 http:// 或 https:// 前缀，只填主机或网段，如 192.168.1.0/24")
    port = ""
    body = s
    if s.startswith("["):                          # [fd00::]/8 或 [fd00::]/8:8010
        end = s.find("]")
        if end < 0:
            raise ValueError(f"「{item}」的 IPv6 CIDR 写法不完整，{_CIDR_HINT}")
        rest = s[end + 1:]
        if not rest.startswith("/"):
            raise ValueError(f"「{item}」缺少掩码位数，{_CIDR_HINT}")
        prefix, sep, p = rest[1:].partition(":")
        if sep:
            port = p
            if not (port.isdigit() or port == "*"):
                raise ValueError(f"「{item}」的端口写法无效，应为数字或 *")
        body = f"{s[1:end]}/{prefix}"
    else:
        slash = s.find("/")
        colon = s.find(":", slash)                 # 掩码之后出现的冒号只能是端口
        if colon >= 0:
            head = s[:colon]
            if ":" in head:                        # IPv6 无方括号又带端口，无法区分
                raise ValueError(f"「{item}」格式无效；IPv6 CIDR 指定端口请用方括号：[fd00::]/8:8010")
            body, port = head, s[colon + 1:]
            if not (port.isdigit() or port == "*"):
                raise ValueError(f"「{item}」的端口写法无效，应为数字或 *")
    try:
        net = ipaddress.ip_network(body, strict=False)
    except ValueError:
        raise ValueError(f"「{item}」不是合法的 CIDR 网段，{_CIDR_HINT}")
    canon = str(net)
    if port and port != "*":
        if net.version == 6:
            addr, _, plen = canon.partition("/")
            canon = f"[{addr}]/{plen}"
        canon = f"{canon}:{port}"
    if len(canon) > 100:
        raise ValueError(f"「{item[:40]}…」过长（最多 100 个字符）")
    return canon


@lru_cache(maxsize=512)
def _cidr_net_port(pattern: str):
    """规范 CIDR 项 → (ip_network, port)；port 为空串表示任意端口；非法返回 None。"""
    if "/" not in pattern:
        return None
    s = pattern.strip().lower()
    port = ""
    body = s
    if s.startswith("["):
        end = s.find("]")
        if end < 0:
            return None
        rest = s[end + 1:]
        if not rest.startswith("/"):
            return None
        prefix, sep, p = rest[1:].partition(":")
        port = p if sep else ""
        body = f"{s[1:end]}/{prefix}"
    else:
        slash = s.find("/")
        colon = s.find(":", slash)
        if colon >= 0:
            body, port = s[:colon], s[colon + 1:]
    if port == "*":
        port = ""
    if port and not port.isdigit():
        return None
    try:
        return ipaddress.ip_network(body, strict=False), port
    except ValueError:
        return None


def _split_host_port(host: str) -> tuple[str, str]:
    """拆分 Host 头为 (主机, 端口)；主机去掉 IPv6 方括号，端口缺省为空串。"""
    h = (host or "").strip().lower()
    if not h:
        return "", ""
    if h.startswith("["):
        end = h.find("]")
        if end < 0:
            return "", ""
        rest = h[end + 1:]
        port = rest[1:] if rest.startswith(":") else ""
        return h[1:end], port
    if ":" in h:
        hostpart, _, port = h.partition(":")
        return hostpart, port
    return h, ""


def _ip_matches_cidr(ip, port: str, patterns) -> bool:
    for pat in patterns:
        if "/" not in pat:
            continue
        parsed = _cidr_net_port(pat)
        if not parsed:
            continue
        net, pport = parsed
        if ip.version == net.version and ip in net and (not pport or pport == port):
            return True
    return False


def _host_matches_cidr(host: str, patterns) -> bool:
    hostpart, port = _split_host_port(host)
    if not hostpart:
        return False
    try:
        ip = ipaddress.ip_address(hostpart.split("%", 1)[0])
    except ValueError:
        return False
    return _ip_matches_cidr(ip, port, patterns)


def _origin_matches_cidr(origin: str, patterns) -> bool:
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    hostpart = (parts.hostname or "").split("%", 1)[0]
    if not hostpart:
        return False
    try:
        ip = ipaddress.ip_address(hostpart)
        port = parts.port
    except ValueError:
        return False
    if port is None:
        port = 80 if parts.scheme == "http" else 443
    return _ip_matches_cidr(ip, str(port), patterns)


def _sdk_validate_host(self, host: str | None) -> bool:
    """替换 SDK 的 Host 校验：在「精确匹配 / host:* 通配」之外叠加 CIDR 网段匹配。"""
    if not host:
        logger.warning("Missing Host header in request")
        return False
    if host in self.settings.allowed_hosts:
        return True
    for allowed in self.settings.allowed_hosts:
        if allowed.endswith(":*") and host.startswith(allowed[:-2] + ":"):
            return True
    if _host_matches_cidr(host, self.settings.allowed_hosts):
        return True
    logger.warning(f"Invalid Host header: {host}")
    return False


def _sdk_validate_origin(self, origin: str | None) -> bool:
    """替换 SDK 的 Origin 校验：同样支持 CIDR（按 Origin 里的主机 IP 匹配）。"""
    if not origin:
        return True
    if origin in self.settings.allowed_origins:
        return True
    for allowed in self.settings.allowed_origins:
        if allowed.endswith(":*") and origin.startswith(allowed[:-2] + ":"):
            return True
    if _origin_matches_cidr(origin, self.settings.allowed_hosts):
        return True
    logger.warning(f"Invalid Origin header: {origin}")
    return False


# SDK（mcp 1.30.0）的 TransportSecurityMiddleware 只支持精确匹配与 host:* 端口通配，
# 无法表达 IP 段；这里在类级别替换它的两个校验方法（每次校验仍先按 SDK 原规则匹配，
# 再叠加 CIDR 网段匹配）。中间件实例在建立会话 / 收到请求时才创建，替换对新建实例全部生效。
TransportSecurityMiddleware._validate_host = _sdk_validate_host
TransportSecurityMiddleware._validate_origin = _sdk_validate_origin


def _check_host(item: str) -> None:
    """校验单条主机写法；不合法抛 ValueError（提示文案直接展示到界面）。"""
    s = item.strip().lower()
    if not s:
        return
    if "://" in s:
        raise ValueError(f"「{item}」不要带 http:// 或 https:// 前缀，只填主机，如 192.168.1.50:8010")
    if "/" in s:
        _canonical_cidr(s)
        return
    if "*" in s and not s.endswith(":*"):
        raise ValueError(f"「{item}」里的 * 只支持结尾的端口通配写法，如 192.168.1.50:*")
    if len(s) > 100:
        raise ValueError(f"「{item[:40]}…」过长（最多 100 个字符）")
    body = s[:-2] if s.endswith(":*") else s
    hostpart = body
    if body.startswith("["):                      # IPv6 字面量：[::1] 或 [::1]:8010
        end = body.find("]")
        if end < 0:
            raise ValueError(f"「{item}」的 IPv6 写法不完整，应形如 [::1]:8010")
        hostpart = body[:end + 1]
        rest = body[end + 1:]
        if rest and not (rest.startswith(":") and (rest[1:].isdigit() or rest[1:] == "*")):
            raise ValueError(f"「{item}」的端口写法无效，应形如 [::1]:8010 或 [::1]:*")
    else:
        if body.count(":") > 1:
            raise ValueError(f"「{item}」格式无效；IPv6 请用方括号包起来，如 [::1]:8010")
        if ":" in body:
            host, _, port = body.partition(":")
            if not host:
                raise ValueError(f"「{item}」缺少主机部分")
            if not (port.isdigit() or port == "*"):
                raise ValueError(f"「{item}」的端口写法无效，应为数字或 *")
            hostpart = host
    bad = set(hostpart.replace("*", "")) - _HOST_CHARS
    if bad:
        raise ValueError(f"「{item}」包含不支持的字符：{''.join(sorted(bad))}")


def _has_port(s: str) -> bool:
    """主机串里是否已带端口（含 :* 通配）。IPv6 要跳过方括号内的冒号。"""
    if s.startswith("["):
        end = s.find("]")
        return end >= 0 and bool(s[end + 1:])
    return ":" in s


def normalize_extra_hosts(raw) -> list[str]:
    """校验并规整「额外允许的主机」列表；不合法抛 ValueError。内置三项会被剔除（始终放行）。

    支持两类写法：
    - 主机：`192.168.1.50`（不写端口按任意端口放行，规整为 `192.168.1.50:*`）、
      `192.168.1.50:8010`、`kb.example.com`、`[fe80::1]:8010`；
    - IP 段（CIDR）：`192.168.1.0/24`（任意端口）或 `192.168.1.0/24:8010`（指定端口），
      IPv6 写 `fd00::/8` / `[fd00::]/8:8010`。
    """
    items = _split_raw(raw)
    if len(items) > MAX_EXTRA_HOSTS:
        raise ValueError(f"最多配置 {MAX_EXTRA_HOSTS} 条主机")
    out: list[str] = []
    for it in items:
        if "/" in it:
            s = _canonical_cidr(it)
            if s not in out:
                out.append(s)
            continue
        _check_host(it)
        s = it if _has_port(it) else it + ":*"
        if s in BUILTIN_ALLOWED_HOSTS or s in out:
            continue
        out.append(s)
    return out


def _env_extra_hosts() -> list[str]:
    """环境变量 MCP_ALLOWED_HOSTS 的默认值（宽松解析，避免脏值导致服务起不来）。"""
    out: list[str] = []
    for h in _split_raw(getattr(settings, "mcp_allowed_hosts", "")):
        if "/" in h:
            try:
                c = _canonical_cidr(h)
            except ValueError:
                continue
            if c not in out:
                out.append(c)
            continue
        if not _has_port(h):
            h += ":*"
        if h in BUILTIN_ALLOWED_HOSTS or h in out:
            continue
        out.append(h)
    return out


def extra_hosts() -> list[str]:
    """当前生效的「额外允许主机」：库里有覆盖用库里的，否则用环境变量默认值。"""
    stored = sys_config.get("mcp_allowed_hosts")
    if isinstance(stored, list):
        return _dedupe([str(h) for h in stored])
    return _env_extra_hosts()


def allowed_hosts_effective() -> list[str]:
    return list(BUILTIN_ALLOWED_HOSTS) + [h for h in extra_hosts() if h not in BUILTIN_ALLOWED_HOSTS]


def dns_rebinding_disabled() -> bool:
    """是否关闭 DNS rebinding 保护（默认启用保护；env MCP_DISABLE_DNS_REBINDING=true 关闭）。"""
    stored = sys_config.get("mcp_disable_dns_rebinding")
    if stored is None:
        return bool(getattr(settings, "mcp_disable_dns_rebinding", False))
    return bool(stored)


def _origins_for(hosts: list[str]) -> list[str]:
    """Origin 白名单：SDK 只在请求显式带 Origin 时校验；http/https 都放行，避免反代下被 403。

    CIDR 网段不展开成 Origin 字符串（`http://192.168.1.0/24` 不是合法 Origin）；
    Origin 带 IP 时由 `_origin_matches_cidr` 直接按网段匹配。
    """
    out: list[str] = []
    for h in hosts:
        if "/" in h:
            continue
        for scheme in ("http", "https"):
            o = f"{scheme}://{h}"
            if o not in out:
                out.append(o)
    return out
