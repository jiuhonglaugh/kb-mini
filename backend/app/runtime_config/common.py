"""系统运行参数：规格定义、共享常量与历史记录读写。"""
from __future__ import annotations

import json

from .. import sys_config  # noqa: F401 - 供同包模块通过 common 复用
from ..config import settings  # noqa: F401
from ..database import get_db

HISTORY_KEY = "sys_config_history"
HISTORY_LIMIT = 50

# 只存在于环境变量、修改必须重启（界面只读展示 + 生效值导出用）
ENV_ONLY = [
    {"env": "KB_DATA_DIR", "label": "数据根目录", "note": "上传文件、数据库都放在它下面"},
    {"env": "KB_UPLOAD_DIR", "label": "上传目录", "note": "文档原文件的落盘位置"},
    {"env": "KB_DB_PATH", "label": "数据库文件", "note": "SQLite 路径（WAL 模式）"},
    {"env": "JWT_SECRET", "label": "JWT 签名密钥", "note": "修改后所有已登录会话失效"},
    {"env": "SERVER_PORT", "label": "监听端口", "note": "后端 HTTP 端口，改完需重启进程"},
    {"env": "KB_SERVE_FRONTEND", "label": "是否托管前端", "note": "关闭后只提供 API"},
    {"env": "KB_FRONTEND_DIST", "label": "前端构建产物目录", "note": "指向 dist 目录"},
    {"env": "KB_ENV_FILE", "label": ".env 文件路径", "note": "决定读取哪个 .env"},
    {"env": "MCP_PATH", "label": "MCP 挂载路径", "note": "默认 /mcp，改后客户端需同步改地址"},
]
_SECRET_FIELDS = ("jwt_secret", "embedding_api_key", "qa_api_key")


def _s(group, typ, label, desc, env, **kw):
    d = {"group": group, "type": typ, "label": label, "desc": desc, "env": env,
         "min": None, "max": None, "step": None, "unit": "", "security": False,
         "apply": "settings", "options": None}
    d.update(kw)
    return d


# 每一项：分组 / 类型 / 中文名 / 说明 / 对应环境变量 / 取值范围 / 是否安全策略（界面二次确认）
SPEC: dict[str, dict] = {
    # ---- 检索（四项默认值：管理员定组织默认，用户可在「系统设置」里个人覆盖）----
    "default_top_k": _s("检索", "int", "默认 Top-K",
                        "检索默认返回的条数；用户在「系统设置」里改过则以个人值为准",
                        "DEFAULT_TOP_K", min=1, max=50, unit="条"),
    "default_threshold": _s("检索", "float", "默认相似度阈值",
                            "低于此值的命中被丢弃（0 表示不过滤）；用户可在个人设置里覆盖",
                            "DEFAULT_THRESHOLD", min=0, max=1, step=0.05),
    "enable_hybrid": _s("检索", "bool", "默认启用混合检索",
                        "向量检索叠加 BM25 关键词检索；用户可在个人设置里关闭",
                        "ENABLE_HYBRID"),
    "hybrid_alpha": _s("检索", "float", "混合检索融合权重 α",
                       "向量分与关键词 BM25 分的加权：1 = 纯向量，0 = 纯关键词；仅「启用混合检索」时生效",
                       "HYBRID_ALPHA", min=0, max=1, step=0.05),
    "recall_low_score": _s("检索", "float", "低分参考线（未重排轨）",
                           "未重排时命中分数低于此值视为「低分召回」，用于概览/审计的低分统计",
                           "RECALL_LOW_SCORE", min=0, max=1, step=0.05),
    # ---- 重排 ----
    "rerank_enabled": _s("重排", "bool", "默认启用重排序",
                          "全局默认开关；只有配置了可用重排接口才真正生效，用户可在个人设置里覆盖",
                          "RERANK_ENABLED"),
    "rerank_low_score": _s("重排", "float", "低分参考线（重排轨）",
                           "实际完成重排后，归一化精排分低于此值视为低分",
                           "RERANK_LOW_SCORE", min=0, max=1, step=0.05),
    "rerank_candidate_multiplier": _s("重排", "int", "候选池倍率",
                                      "粗排候选数 = clamp(Top-K × 倍率, 下限, 上限)；知识库可单独覆盖",
                                      "RERANK_CANDIDATE_MULTIPLIER", min=1, max=10, unit="倍"),
    "rerank_min_candidates": _s("重排", "int", "候选池下限",
                                "至少送入重排的候选条数", "RERANK_MIN_CANDIDATES", min=1, max=200, unit="条"),
    "rerank_max_candidates": _s("重排", "int", "候选池上限",
                                "最多送入重排的候选条数（防止大库拖慢精排）",
                                "RERANK_MAX_CANDIDATES", min=1, max=400, unit="条"),
    "rerank_min_score": _s("重排", "float", "精排过滤线",
                           "重排后归一化分低于此值的结果丢弃；0 表示不过滤；知识库可单独覆盖",
                           "RERANK_MIN_SCORE", min=0, max=1, step=0.05),
    "rerank_timeout": _s("重排", "float", "重排调用超时",
                         "单次重排请求超时（秒），接口记录里填了 timeout 时以接口为准",
                         "RERANK_TIMEOUT", min=1, max=120, unit="秒"),
    "rerank_max_retries": _s("重排", "int", "重排失败重试次数",
                             "仅对 429 / 5xx / 网络错误重试；总尝试次数 = 1 + 本值",
                             "RERANK_MAX_RETRIES", min=0, max=5, unit="次"),
    "rerank_max_doc_chars": _s("重排", "int", "候选截断长度",
                               "每条候选送重排接口前的最大字符数，超长截断以控制耗时与费用",
                               "RERANK_MAX_DOC_CHARS", min=100, max=8000, unit="字"),
    # ---- 反馈与调优 ----
    "feedback_window_days": _s("反馈与调优", "int", "反馈统计窗口",
                               "调参建议与按库反馈汇总的默认统计天数（接口可单独传 days 覆盖）",
                               "FEEDBACK_WINDOW_DAYS", min=7, max=90, unit="天"),
    "tuning_min_samples": _s("反馈与调优", "int", "最少反馈样本数",
                             "单库反馈样本少于此值只提示「样本不足」，不出调参建议",
                             "TUNING_MIN_SAMPLES", min=1, max=100, unit="条"),
    "tuning_low_helpful_rate": _s("反馈与调优", "float", "有帮助率参考线",
                                  "低于此值时给出「整体有帮助率偏低」的汇总提示",
                                  "TUNING_LOW_HELPFUL_RATE", min=0, max=1, step=0.05),
    # ---- 嵌入 ----
    "embedding_batch_size": _s("嵌入", "int", "向量化批大小",
                               "Vectorize 时每批送接口的文本条数；接口有批量上限时调小",
                               "EMBEDDING_BATCH_SIZE", min=1, max=512, unit="条"),
    "embedding_timeout": _s("嵌入", "float", "向量化超时",
                            "单次向量化请求超时（秒）", "EMBEDDING_TIMEOUT", min=1, max=300, unit="秒"),
    "embedding_max_retries": _s("嵌入", "int", "向量化重试次数",
                                "向量化失败后的重试次数", "EMBEDDING_MAX_RETRIES", min=0, max=10, unit="次"),
    # ---- 安全 ----
    "allow_api_token_rest": _s("安全", "bool", "允许 API Token 调 REST",
                               "默认关：Token 只能调 MCP；打开后脚本可用 Token 调 /api/* 接口",
                               "ALLOW_API_TOKEN_REST", security=True),
    "restrict_api_token_rest": _s("安全", "bool", "Token 调 REST 时按文档权限过滤",
                                  "打开（推荐）：REST 路径也按 Token 的文档白名单过滤；关闭后 Token 等同用户全量权限",
                                  "RESTRICT_API_TOKEN_REST", security=True),
    "jwt_expire_hours": _s("安全", "int", "登录态有效期",
                           "JWT 登录令牌有效小时数，已签发的令牌不受影响（到期前仍可用）",
                           "JWT_EXPIRE_HOURS", min=1, max=720, unit="小时", security=True),
    "trust_proxy_headers": _s("安全", "bool", "信任反代透传的真实 IP",
                              "默认关：审计与登录限流一律用 TCP 直连地址，客户端自带的 X-Forwarded-For / "
                              "X-Real-IP 不生效。仅当服务部署在反向代理之后才打开，并须同时在 .env 配置 "
                              "TRUSTED_PROXIES（反代 IP/CIDR 白名单），直连对端在白名单内才会采纳代理头",
                              "TRUST_PROXY_HEADERS", security=True),
    "mcp_allowed_hosts": _s("安全", "host_list", "MCP 额外允许的主机",
                            "局域网其它机器访问 /mcp 时需放行的 Host（逗号分隔，如 192.168.1.50:8010，"
                            "也支持 CIDR 网段如 192.168.1.0/24）；不写端口自动补 :*；"
                            "与「安全 → MCP 访问控制」是同一份配置",
                            "MCP_ALLOWED_HOSTS", apply="mcp", security=True),
    "mcp_disable_dns_rebinding": _s("安全", "bool", "关闭 MCP DNS rebinding 保护",
                                    "打开即放行任意 Host（/mcp 仍有 Token 鉴权）；与「安全 → MCP 访问控制」同一开关",
                                    "MCP_DISABLE_DNS_REBINDING", apply="mcp", security=True),
}

GROUPS = ["检索", "重排", "反馈与调优", "嵌入", "安全"]
_MCP_KEYS = ("mcp_allowed_hosts", "mcp_disable_dns_rebinding")

_BASE: dict | None = None  # .env / 环境变量给的初始默认值（load() 时抓快照）


def _jsonable(v):
    if isinstance(v, (list, dict, str, int, float, bool)) or v is None:
        return v
    return str(v)


def _mask(v) -> str:
    s = str(v or "")
    if not s:
        return ""
    if len(s) <= 6:
        return "*" * len(s)
    return s[:3] + "*" * (len(s) - 6) + s[-3:]


def _history_raw() -> list[dict]:
    try:
        with get_db() as conn:
            row = conn.execute("SELECT value FROM app_meta WHERE key=?", (HISTORY_KEY,)).fetchone()
    except Exception:  # noqa: BLE001
        return []
    if row is None:
        return []
    try:
        data = json.loads(row["value"])
    except (TypeError, ValueError):
        return []
    return data if isinstance(data, list) else []


def history(limit: int = 20) -> list[dict]:
    return list(reversed(_history_raw()))[:limit]


def _push_history(entry: dict) -> None:
    items = _history_raw()
    items.append(entry)
    items = items[-HISTORY_LIMIT:]
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?,?)",
            (HISTORY_KEY, json.dumps(items, ensure_ascii=False)),
        )
