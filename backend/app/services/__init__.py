"""业务服务层（按域拆分的包）：`from . import services` 的用法保持不变，各子模块也可单独导入。"""
from __future__ import annotations

# common（公共工具）
from .common import (
    _SUFFIX_TYPE, _TYPE_ALIAS, _cfg, _embed_cfg, _embed_error, _kb_embed_cfg, _kb_out,
    _kb_rerank_override, _target_kb_rows, file_type_of, infer_kb_id, method_supports, normalize_type,
    validate_upload,
)

# chunk_methods（切块方法）
from .chunk_methods import (
    BUILTIN_METHOD_IDS, _BUILTIN_CSV, _BUILTIN_GENERAL, _BUILTIN_JSON, _BUILTIN_LOG,
    _BUILTIN_MD, _BUILTIN_METHODS, _builtin_out, _chunk_method_out, delete_chunk_method,
    delete_chunk_method_group, get_chunk_method, list_chunk_method_groups, list_chunk_methods,
    save_chunk_method, save_chunk_method_group, set_default_chunk_method,
)

# parse_methods（解析方法）
from .parse_methods import (
    _BUILTIN_PARSE_CSV, _BUILTIN_PARSE_DOCX, _BUILTIN_PARSE_GBK, _BUILTIN_PARSE_JSON,
    _BUILTIN_PARSE_METHODS, _BUILTIN_PARSE_PDF, _BUILTIN_PARSE_TEXT, _BUILTIN_PARSE_XLSX,
    _builtin_parse_out, _parse_method_out, delete_parse_method, delete_parse_method_group,
    get_parse_method, list_parse_method_groups, list_parse_methods, save_parse_method,
    save_parse_method_group, set_default_parse_method,
)

# kbs（知识库）
from .kbs import (
    _KB_SELECT, _validate_kb_rerank, _validate_kb_rerank_params, check_all_kb_fingerprints,
    check_kb_fingerprint, create_kb, delete_kb, get_kb, list_kbs, update_kb,
)

# documents（文档与索引）
from .documents import (
    _index_document, _reindex_worker, _resolve_and_run_parse, add_document, affected_documents, delete_document,
    doc_image, edit_chunk, eval_case_doc_refs, find_document_by_name, find_name_conflicts, get_chunks, get_chunks_paged,
    get_document,
    list_document_ids, list_documents, list_documents_paged, reindex_document,
    reindex_document_async, replace_document_content,
)

# retrieval（检索与召回）
from .retrieval import (
    _SNAPSHOT_FIELDS, _SNAPSHOT_MAX_CONTENT, _SNAPSHOT_MAX_ITEMS, _recall_snapshot,
    _record_interaction, recall_metrics, retrieve,
)

# qa（问答与历史）
from .qa import (
    _save_qa, ask, delete_qa, get_qa, list_qa_history, list_tests, list_tests_paged,
)

# ingest（批量入库）
from .ingest import (
    batch_ingest, batch_reindex, delete_test, get_test,
)

# 兼容旧代码把 services 当模块命名空间用的写法（如 services.embedding / services.llm）
from .. import (auth, chunkers, chunking, embedding, feedback_service, llm, permissions, profiles,  # noqa: F401
                rerank as rerank_lib, sandbox_config, settings_store, tasks, token_scope, vectorstore)

__all__ = [
    "BUILTIN_METHOD_IDS",
    "_BUILTIN_CSV",
    "_BUILTIN_GENERAL",
    "_BUILTIN_JSON",
    "_BUILTIN_LOG",
    "_BUILTIN_MD",
    "_BUILTIN_METHODS",
    "_BUILTIN_PARSE_CSV",
    "_BUILTIN_PARSE_DOCX",
    "_BUILTIN_PARSE_GBK",
    "_BUILTIN_PARSE_JSON",
    "_BUILTIN_PARSE_METHODS",
    "_BUILTIN_PARSE_PDF",
    "_BUILTIN_PARSE_TEXT",
    "_BUILTIN_PARSE_XLSX",
    "_KB_SELECT",
    "_SNAPSHOT_FIELDS",
    "_SNAPSHOT_MAX_CONTENT",
    "_SNAPSHOT_MAX_ITEMS",
    "_SUFFIX_TYPE",
    "_TYPE_ALIAS",
    "_builtin_out",
    "_builtin_parse_out",
    "_cfg",
    "_chunk_method_out",
    "_embed_cfg",
    "_embed_error",
    "_index_document",
    "affected_documents",
    "_kb_embed_cfg",
    "_kb_out",
    "_kb_rerank_override",
    "_parse_method_out",
    "_recall_snapshot",
    "_record_interaction",
    "_reindex_worker",
    "_resolve_and_run_parse",
    "_save_qa",
    "_target_kb_rows",
    "_validate_kb_rerank",
    "_validate_kb_rerank_params",
    "add_document",
    "ask",
    "batch_ingest",
    "batch_reindex",
    "check_all_kb_fingerprints",
    "check_kb_fingerprint",
    "create_kb",
    "delete_chunk_method",
    "delete_chunk_method_group",
    "delete_document",
    "delete_kb",
    "delete_parse_method",
    "delete_parse_method_group",
    "delete_qa",
    "delete_test",
    "edit_chunk",
    "eval_case_doc_refs",
    "file_type_of",
    "validate_upload",
    "find_document_by_name",
    "find_name_conflicts",
    "get_chunk_method",
    "doc_image",
    "get_chunks",
    "get_chunks_paged",
    "get_document",
    "get_kb",
    "get_parse_method",
    "get_qa",
    "get_test",
    "list_chunk_method_groups",
    "list_chunk_methods",
    "list_document_ids",
    "list_documents",
    "list_documents_paged",
    "list_kbs",
    "list_parse_method_groups",
    "list_parse_methods",
    "list_qa_history",
    "list_tests",
    "list_tests_paged",
    "method_scopes",
    "method_supports",
    "normalize_type",
    "recall_metrics",
    "reindex_document",
    "reindex_document_async",
    "replace_document_content",
    "retrieve",
    "save_chunk_method",
    "save_chunk_method_group",
    "save_parse_method",
    "save_parse_method_group",
    "set_default_chunk_method",
    "set_default_parse_method",
    "update_kb",
]


def method_scopes(user_id: int) -> list[dict]:
    """切块 / 解析方法可选的共享范围：个人方法 + 我加入的各团队（带 can_edit）。"""
    from . import method_scope

    return method_scope.scope_summary(user_id)["items"]
