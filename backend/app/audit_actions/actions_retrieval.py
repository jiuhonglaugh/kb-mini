"""审计动作：检索与问答、其他（MCP 工具动作等）。"""
from __future__ import annotations

RETRIEVAL_ACTIONS: list[dict] = [
    {"code": "retrieve", "label": "检索", "desc": "检索片段（写入召回质量指标）", "group": "检索与问答"},
    {"code": "ask", "label": "问答", "desc": "检索并调用模型生成带引用的回答（写入召回质量指标）", "group": "检索与问答"},
    {"code": "delete_qa", "label": "删除问答历史", "desc": "删除一条问答历史记录", "group": "检索与问答"},
    {"code": "delete_test", "label": "删除检索测试记录", "desc": "删除一条检索测试记录", "group": "检索与问答"},
]

OTHER_ACTIONS: list[dict] = [
    {"code": "list_kb", "label": "MCP 查看知识库列表", "desc": "MCP 工具 list_knowledge_bases 列出可见知识库", "group": "其他"},
    {"code": "get_chunks", "label": "MCP 查看文档切块", "desc": "MCP 工具 get_chunks 获取文档全部切块", "group": "其他"},
    {"code": "rerank_fallback", "label": "重排回退", "desc": "重排接口调用失败或超时，回退为未重排结果", "group": "检索与问答"},
]
