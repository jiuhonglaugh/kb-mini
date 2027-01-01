"""Settings 单例：全部通过环境变量 / .env 覆盖，代码里只给默认值。"""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .paths import ENV_FILE


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ---- 应用 / 认证 ----
    app_name: str = "KB Mini"
    jwt_secret: str = Field(default="CHANGE_ME_USE_A_RANDOM_32_BYTE_SECRET")
    jwt_expire_hours: int = 24

    # ---- Embedding：兼容有 / 无认证两种模式 ----
    # OpenAI 兼容的 Embedding 接口地址（如 http://<host>:8000/v1）；留空表示尚未配置，需在安装向导或「模型接口」页填写
    embedding_base_url: str = ""
    embedding_api_key: str = ""  # 留空 => 请求不带 Authorization 头
    embedding_model: str = ""  # 留空 => 启动时从 /models 自动探测
    embedding_dimensions: int = 0  # 0 => 启动时用探测文本取向量长度自动确定
    embedding_batch_size: int = 32
    embedding_timeout: float = 30.0
    embedding_max_retries: int = 3

    # ---- 文档切块 ----
    chunk_size: int = 500  # 目标字数（中文按字符粗略计）
    chunk_overlap: int = 80
    chunker: str = "auto"  # 切块器 id；auto=按文档格式自动选择，也可指定内置/自定义插件
    chunker_plugins: list = []  # 用户自定义切块插件规则（分隔符/正则）

    # ---- 检索 ----
    default_top_k: int = 5
    default_threshold: float = 0.0  # 余弦相似度阈值，低于则判为未命中
    enable_hybrid: bool = True  # 是否叠加 BM25 关键词检索
    hybrid_alpha: float = 0.5  # 融合权重：1=纯向量，0=纯关键词
    # 召回质量参考线（未重排轨）：未经过重排序时，命中结果分数（向量+BM25 融合分）
    # 低于此值视为"低分召回"，用于 Dashboard 召回质量分析。
    recall_low_score: float = 0.45
    # ---- 问题改写（按 API Token 三档开关：off / fallback / always，也可单次请求 rewrite 参数覆盖）----
    # 单次改写调用问答 LLM 的超时（秒）；实际取 min(该值, 问答接口 timeout)
    query_rewrite_timeout: float = 15.0
    # 一次改写最多生成几条检索查询（不含原始问题）
    query_rewrite_max_variants: int = 3
    # 低分兜底阈值：首次召回无命中或最高分低于该值才触发改写；0 表示沿用 recall_low_score
    query_rewrite_low_score: float = 0.0

    # ---- 图片块（docx 内嵌图片 → 独立图片块）----
    # 检索命中图片子块后，返回前还原整图文字的上限（字符）。整图文字不超过该值时整段返回；
    # 超过时保留命中的子块原文并说明还有多少内容（避免一张长图把返回撑爆）。
    img_return_max_chars: int = 2000
    # MCP retrieve 附带图片块原图时的大小控制：长边超过该值等比缩放后转 JPEG 再发（0 = 不缩放不压缩）。
    # 截图里的文字在 1600 长边下仍清晰可读，同时把 base64 上下文占用压下来。
    mcp_image_max_side: int = 1600
    # 缩放/压缩后 JPEG 的质量（60~95）
    mcp_image_jpeg_quality: int = 85

    # ---- 重排序（可选精排层）----
    # 总开关；只有配置了可用的 rerank 接口才真正生效（无接口时行为与未开启一致）。
    rerank_enabled: bool = True
    # 候选池：candidate_k = clamp(top_k * multiplier, min_candidates, max_candidates)
    rerank_candidate_multiplier: int = 3
    rerank_min_candidates: int = 10
    rerank_max_candidates: int = 50
    # 精排后过滤线（基于归一化精排分），0 表示不过滤
    rerank_min_score: float = 0.0
    # 单次调用超时（秒）；接口记录里的 timeout 优先
    rerank_timeout: float = 15.0
    # 额外重试次数（仅 429 / 5xx / 网络错误），总尝试次数 = 1 + rerank_max_retries
    rerank_max_retries: int = 1
    # 单条候选送接口前的最大字符数（超长截断）
    rerank_max_doc_chars: int = 1200
    # 召回质量参考线（重排轨）：仅当本次请求实际完成重排时，与归一化精排分比较
    rerank_low_score: float = 0.45

    # ---- 用户反馈闭环与调参建议 ----
    # 调参建议与按库反馈汇总的默认统计窗口（天）；接口可传 days 覆盖，统一钳制 7~90
    feedback_window_days: int = 30
    # 单库反馈样本少于该值时不出反馈类调参建议，只提示「样本不足」
    tuning_min_samples: int = 3
    # 有帮助率参考线：低于该值时给出 T8「整体有帮助率偏低」汇总提示（0~1）
    tuning_low_helpful_rate: float = 0.6

    # ---- 问答（可选层）----
    qa_enabled: bool = True
    qa_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    qa_api_key: str = ""
    qa_model: str = "qwen-plus"
    qa_timeout: float = 60.0

    # ---- MCP ----
    # Streamable HTTP 挂载路径（前面由你的反向代理处理 TLS）
    mcp_path: str = "/mcp"
    # DNS rebinding 白名单：局域网客户端用 IP 访问 /mcp 时必须放行其 Host。
    # 逗号分隔，支持 "host" / "host:port" / "host:*"，也支持 CIDR 网段（如 192.168.1.0/24
    # 或 192.168.1.0/24:8010）；CIDR 由 mcp_server 扩展 Host 校验支持，不能用 * 当 IP 段通配。
    mcp_allowed_hosts: str = ""
    # 关闭 DNS rebinding 保护 => 允许任意 Host 访问 /mcp（适合内网全开放场景）。
    # 默认 False 保持保护；设 MCP_DISABLE_DNS_REBINDING=true 后放行所有 IP。
    mcp_disable_dns_rebinding: bool = False
    # REST 路径用 API Token 调用时，是否也按 token 的文档权限强制过滤。
    # 默认 True（安全）；设 RESTRICT_API_TOKEN_REST=false 可关闭，关闭后 token 等同用户全量权限。
    # 注意：MCP 路径始终强制按 token 权限过滤，不受此项影响。
    restrict_api_token_rest: bool = True
    # 是否允许 API Token 通过 REST 接口调用（网页 JWT 不受影响）。
    # 默认 False：token 仅可用于 MCP 接口，任何带 kbk_ token 的 REST 请求都会被拒绝（403）。
    # 若确需脚本用 token 调 REST，设 ALLOW_API_TOKEN_REST=true 放开。
    allow_api_token_rest: bool = False

    # ---- 审计来源 IP ----
    # 是否信任反向代理透传的真实 IP 头（X-Forwarded-For / X-Real-IP）。
    # 默认 False：直接监听 0.0.0.0 时一律记录 TCP 直连对端 IP，客户端自带的代理头
    # 不会影响审计日志与登录失败限流，避免来源 IP 被伪造。
    # 仅当本服务确实部署在 Nginx/Caddy 等反代之后时：设 TRUST_PROXY_HEADERS=true，
    # 同时在 TRUSTED_PROXIES 填上反代地址（IP 或 CIDR，逗号分隔），只有直连对端命中
    # 白名单才采纳代理头，且 XFF 从右向左取第一个非可信地址；两项缺一不可。
    trust_proxy_headers: bool = False
    # 可信反向代理地址白名单：IP 或 CIDR，逗号分隔，如 "127.0.0.1,172.18.0.0/16"。
    # 留空 = 不信任任何来源的代理头（即使 TRUST_PROXY_HEADERS=true）。
    trusted_proxies: str = ""

    # ---- 服务监听端口 ----
    # 8000 已被本机向量化服务占用，后端改用 8010
    server_port: int = 8010

    # ---- 安全加固 ----
    # CORS 来源白名单（逗号分隔，精确匹配；默认空 = 不注册 CORS 中间件，同源部署无需跨域）。
    # 若确实需要跨域，显式列来源，例如 CORS_ALLOWED_ORIGINS=https://kb-mini.example.com:6060
    cors_allowed_origins: str = ""
    # 是否开放 /docs、/redoc、/openapi.json；默认 False 避免公网暴露完整 API 蓝图
    enable_api_docs: bool = False
    # 会话 Cookie Secure 属性：auto（按请求是否 HTTPS 或 X-Forwarded-Proto 自动决定，默认）、true、false
    cookie_secure: str = "auto"
    # HSTS max-age（秒）；仅 HTTPS 请求下发，设 0 关闭
    hsts_max_age: int = 31536000
    # 是否允许被飞牛桌面客户端等 iframe 嵌入；默认 False 保持 X-Frame-Options: DENY，
    # 飞牛 fpk 部署时设为 true（ALLOW_IFRAME_EMBED=1），否则桌面窗口会被浏览器拒绝渲染。
    allow_iframe_embed: bool = False

    @property
    def embedding_headers(self) -> dict[str, str]:
        """按是否配置 key 决定是否带认证头——这是兼容两种模式的核心。

        注意：不要在这里设 Content-Type，交给 httpx 的 json= 参数自己设，
        否则会与默认头拼成重复的 Content-Type 导致某些服务端解析失败。
        """
        headers: dict[str, str] = {}
        key = self.embedding_api_key.strip()
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
