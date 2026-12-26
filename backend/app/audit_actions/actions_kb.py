"""审计动作：知识库与文档。"""
from __future__ import annotations

KB_ACTIONS: list[dict] = [
    {"code": "list_kbs", "label": "查看知识库列表", "desc": "列出当前用户可见的知识库", "group": "知识库与文档"},
    {"code": "get_kb", "label": "查看知识库详情", "desc": "查看单个知识库的设置与统计", "group": "知识库与文档"},
    {"code": "create_kb", "label": "创建知识库", "desc": "新建个人或团队知识库", "group": "知识库与文档"},
    {"code": "update_kb", "label": "修改知识库设置", "desc": "修改切块 / 检索默认值 / 重排绑定等库级设置", "group": "知识库与文档"},
    {"code": "delete_kb", "label": "删除知识库", "desc": "删除知识库及其文档、切块", "group": "知识库与文档"},
    {"code": "get_config", "label": "读取检索配置", "desc": "读取切块 / 检索的可用配置项", "group": "知识库与文档"},
    {"code": "upload_doc", "label": "上传文档", "desc": "单文档上传并同步入库", "group": "知识库与文档"},
    {"code": "batch_upload", "label": "批量上传文档", "desc": "多文件批量上传（后台任务入库）", "group": "知识库与文档"},
    {"code": "batch_import", "label": "ZIP 批量导入", "desc": "ZIP 解压后批量导入文档（后台任务入库，可带跳过明细）", "group": "知识库与文档"},
    {"code": "delete_doc", "label": "删除文档", "desc": "删除单篇文档及其切块", "group": "知识库与文档"},
    {"code": "batch_delete_doc", "label": "批量删除文档", "desc": "批量删除多篇文档", "group": "知识库与文档"},
    {"code": "list_docs", "label": "查看文档列表", "desc": "列出知识库下的文档", "group": "知识库与文档"},
    {"code": "get_doc", "label": "查看文档详情", "desc": "查看单篇文档元数据", "group": "知识库与文档"},
    {"code": "list_chunks", "label": "查看切块列表", "desc": "查看文档的切块列表", "group": "知识库与文档"},
    {"code": "edit_chunk", "label": "编辑切块", "desc": "手动修改切块正文并重算向量", "group": "知识库与文档"},
    {"code": "reindex", "label": "重建文档索引", "desc": "对单篇文档重新解析、切块、向量化", "group": "知识库与文档"},
    {"code": "batch_reindex", "label": "批量重建索引", "desc": "批量重跑多篇文档的解析与向量化", "group": "知识库与文档"},
    {"code": "doc_text", "label": "查看解析文本", "desc": "读取文档解析后的纯文本", "group": "知识库与文档"},
    {"code": "source_doc", "label": "查看原文", "desc": "查看文档原文内容", "group": "知识库与文档"},
    {"code": "file_doc", "label": "查看源文件", "desc": "读取文档源文件", "group": "知识库与文档"},
    {"code": "download_doc", "label": "下载源文件", "desc": "下载文档源文件（受权限与下载开关控制）", "group": "知识库与文档"},
    {"code": "doc_update", "label": "更新文档内容", "desc": "保留 doc_id 原地替换文档内容并重建索引", "group": "知识库与文档"},
    {"code": "cancel_task", "label": "取消后台任务", "desc": "请求停止进行中的批量上传 / 重建任务", "group": "知识库与文档"},
]
