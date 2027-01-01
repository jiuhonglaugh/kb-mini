"""业务服务层 / 文档与索引：网页与 MCP 共用，所有查询强制带 user_id，杜绝越权。

模块划分：
- query   ：文档列表 / 分页 / 详情 / 切块读取（含 token 文档白名单过滤）
- indexing：解析与切块方法选择（自定义方法沙箱与回退）、向量化入库、受影响文档统计
- write   ：新增文档与覆盖更新内容（保留 doc_id、失败回滚）
- reindex ：同步重建、后台任务进度回填与异步提交
- ops     ：单切块编辑、评测用例引用检查、删除文档

对外仍通过 `from . import documents` / `services.documents.xxx` 统一引用，导出名与拆分前一致。
"""
from __future__ import annotations

from .query import (
    doc_image,
    get_chunks,
    get_chunks_paged,
    get_document,
    list_document_ids,
    list_documents,
    list_documents_paged,
)
from .indexing import _index_document, _resolve_and_run_parse, affected_documents
from .write import add_document, find_document_by_name, find_name_conflicts, replace_document_content
from .reindex import _reindex_worker, reindex_document, reindex_document_async
from .ops import delete_document, edit_chunk, eval_case_doc_refs

__all__ = [
    "list_document_ids", "list_documents", "list_documents_paged", "get_document",
    "get_chunks", "get_chunks_paged", "doc_image",
    "add_document", "replace_document_content", "find_document_by_name", "find_name_conflicts",
    "_resolve_and_run_parse", "_index_document", "affected_documents",
    "reindex_document", "_reindex_worker", "reindex_document_async",
    "edit_chunk", "eval_case_doc_refs", "delete_document",
]
