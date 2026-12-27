"""知识库、切块编辑与批量重建模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class KBCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    embed_profile_id: int | None = None  # 建库选定向量化接口；空=用默认接口
    rerank_profile_id: int | None = None  # 建库绑定重排序接口；空=走默认解析链
    rerank_candidate_multiplier: int | None = None  # 库级候选池倍率覆盖；空=全局默认
    rerank_min_score: float | None = None  # 库级精排过滤线覆盖；空=全局默认
    chunk_size: int | None = None
    chunk_overlap: int | None = None
    chunk_method_id: str = ""  # 旧版：统一默认切块方法 id（兼容保留）
    chunk_method_map: dict[str, str] = Field(default_factory=dict)  # 按文件类型绑定方法 {"txt":"m1"}；空=系统默认
    parse_method_map: dict[str, str] = Field(default_factory=dict)  # 按文件类型绑定解析方法 {"pdf":"p_pdf"}；空=内置解析
    team_id: int | None = None  # 团队库归属；None=个人库
    visibility: str = "team"  # team / restricted / private
    default_access: str = "read"  # none / snippet / read / edit
    default_allow_download: bool = False


class KBOut(BaseModel):
    id: int
    name: str
    description: str
    embed_model: str
    embed_dim: int
    embed_url: str
    embed_profile_id: int | None = None
    embed_profile_name: str = ""
    rerank_profile_id: int | None = None
    rerank_profile_name: str = ""
    rerank_candidate_multiplier: int | None = None
    rerank_min_score: float | None = None
    index_status: str = "ready"
    needs_reindex: bool = False
    chunk_size: int
    chunk_overlap: int
    chunk_method_id: str = ""
    chunk_method_map: dict[str, str] = Field(default_factory=dict)
    parse_method_map: dict[str, str] = Field(default_factory=dict)
    created_at: str
    doc_count: int = 0
    chunk_count: int = 0
    team_id: int | None = None
    team_name: str = ""
    owner_id: int | None = None
    visibility: str = "team"
    default_access: str = "read"
    default_allow_download: bool = False


class KBUpdateIn(BaseModel):
    """修改知识库：名称/描述/切块参数/向量化接口（均为可选，未提供的不改）。"""
    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = None
    chunk_size: int | None = None
    chunk_overlap: int | None = None
    chunk_method_id: str | None = None  # 旧版统一默认；None=不改，空串=改回系统默认
    chunk_method_map: dict[str, str] | None = None  # 按类型绑定；None=不改，{}=清空回系统默认
    parse_method_map: dict[str, str] | None = None  # 按类型绑定解析方法；None=不改，{}=清空回内置
    embed_profile_id: int | None = None
    rerank_profile_id: int | None = None  # None=不改，0=清空绑定
    rerank_candidate_multiplier: int | None = None  # None=不改，0=清空覆盖回全局
    rerank_min_score: float | None = None  # None=不改，-1=清空覆盖回全局
    force_rebind: bool = False  # 换接口且指纹不一致时，用户强制确认
    visibility: str | None = None  # 团队库可见性：team / restricted / private
    default_access: str | None = None  # 团队库默认访问档位：none / snippet / read / edit
    default_allow_download: bool | None = None


class ChunkEditIn(BaseModel):
    """手动编辑一个切块内容（会重新向量化该块）。"""
    content: str


class ReindexIn(BaseModel):
    """单文档重建：可选是否去除空行、指定切块方法（按文件类型）。"""
    remove_blank_lines: bool = False
    chunk_method_id: str | None = None  # 旧式：对所有类型生效；None=用知识库配置；"__system__"=强制系统
    chunk_method_map: dict[str, str] | None = None  # 按文件类型指定 {"txt":"m1"}；优先于 chunk_method_id
    parse_method_map: dict[str, str] | None = None  # 按文件类型指定解析方法 {"pdf":"p_pdf"}；None=用知识库配置；{}=强制内置


class NameConflictsIn(BaseModel):
    """上传前同名检测：待上传文件名列表。"""
    names: list[str] = Field(default_factory=list)


class BatchIdsIn(BaseModel):
    """批量操作：文档 id 列表，可选是否去除空行与切块方法（按文件类型）。"""
    ids: list[int]
    remove_blank_lines: bool = False
    chunk_method_id: str | None = None
    chunk_method_map: dict[str, str] | None = None  # 按文件类型指定；多类型文件分组重建用
    parse_method_map: dict[str, str] | None = None  # 按文件类型指定解析方法；多类型文件分组重建用
