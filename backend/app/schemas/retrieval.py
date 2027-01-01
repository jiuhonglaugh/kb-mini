"""召回与问答模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class RetrieveIn(BaseModel):
    kb_id: int | None = None  # 空 = 检索全部知识库
    query: str = Field(min_length=1)
    top_k: int | None = None
    threshold: float | None = None
    hybrid: bool | None = None
    save: bool = True  # 是否保存为测试记录
    doc_query: str = ""  # 按文件名过滤文档（跨库/单库均可）
    kb_ids: list[int] | None = None  # 指定知识库 id 列表（空=全部）
    doc_ids: list[int] | None = None  # 指定文档 id 列表（空/None=不限）
    embed_profile_id: int | None = None  # 测试时指定向量化接口（覆盖 KB 绑定）
    rerank: bool | None = None  # 重排序：None=按设置自动；False=不重排；True=强制（无接口报 400）
    rerank_profile_id: int | None = None  # 显式指定重排序接口（须本人可用）
    # 问题改写覆盖：None=沿用 API Token 设置；True/"always" 总是改写；False/"off" 关闭；"fallback" 低分兜底
    rewrite: bool | str | None = None


class RetrievedItem(BaseModel):
    chunk_id: int
    doc_id: int
    filename: str
    kb_name: str = ""
    chunk_index: int
    content: str
    score: float  # 最终排序分：未重排=粗排分；已重排=归一化精排分
    char_start: int = -1
    char_end: int = -1
    page: int = 0
    heading_path: str = ""
    recall_score: float = 0.0  # 粗排分（向量 / 向量+BM25 融合分）
    rerank_score: float | None = None  # 重排序接口原始分（未重排为 null）
    recall_rank: int | None = None  # 粗排候选池中的名次（重排前）
    rerank_rank: int | None = None  # 重排后名次（未重排为 null）
    matched_query: str = ""  # 问题改写启用时：召回该片段的改写查询（空=原始问题召回）
    img_key: str = ""  # 图片块归组键（图片资源名）；空=普通文本块。同图多段共用，返回时已还原整图文字


class RetrieveOut(BaseModel):
    query: str
    hit: bool
    items: list[RetrievedItem]
    model_fingerprint: str
    # 空字符串 = 正常结果（含正常无命中）；no_permission = 当前 Token 未授权任何文档。
    # 供 MCP 客户端/agent 区分「无权」与「库里没匹配」，避免误判为接口故障。
    reason: str = ""
    message: str = ""
    rerank: dict = Field(default_factory=dict)  # 重排元信息：enabled/applied/profile_id/model/candidates/elapsed_ms/fallback_reason
    # 问题改写元信息：enabled/applied/mode/source/token_name/model/elapsed_ms/fallback_reason/variants
    rewrite: dict = Field(default_factory=dict)
    rewritten_queries: list[str] = Field(default_factory=list)  # 本次实际生效的改写查询
    # 外部渠道（MCP/REST）本次检索的交互 id，模型回答后把它回传给 submit_feedback 工具；web 渠道为 null
    interaction_id: int | None = None


class AskIn(BaseModel):
    kb_id: int | None = None  # 空 = 全部知识库
    query: str = Field(min_length=1)
    top_k: int | None = None
    threshold: float | None = None
    doc_query: str = ""  # 按文件名过滤文档
    kb_ids: list[int] | None = None  # 指定知识库 id 列表（空=全部）
    doc_ids: list[int] | None = None  # 指定文档 id 列表（空/None=不限）
    embed_profile_id: int | None = None  # 测试时指定向量化接口（默认取知识库绑定）
    qa_profile_id: int | None = None  # 测试时指定问答接口（默认取默认问答接口）
    rerank: bool | None = None  # 重排序：None=按设置自动；False=不重排；True=强制（无接口报 400）
    rerank_profile_id: int | None = None
    rewrite: bool | str | None = None  # 问题改写覆盖：同 RetrieveIn.rewrite


class AskOut(BaseModel):
    answer: str
    sources: list[RetrievedItem]
    hit: bool
    rerank: dict = Field(default_factory=dict)
    rewrite: dict = Field(default_factory=dict)
    rewritten_queries: list[str] = Field(default_factory=list)
    qa_id: int | None = None            # 网页问答历史 id（仅 web 渠道），用于提交 👍/👎 反馈
    interaction_id: int | None = None   # 外部渠道检索交互 id（rest），供模型自动回传反馈


class TestRecordOut(BaseModel):
    id: int
    query: str
    top_k: int
    threshold: float
    hybrid: bool
    created_at: str
    results_preview: str


class OkOut(BaseModel):
    ok: bool = True
    message: str = ""
