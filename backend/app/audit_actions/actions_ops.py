"""审计动作：备份与清理。"""
from __future__ import annotations

OPS_ACTIONS: list[dict] = [
    {"code": "backup_get_config", "label": "查看备份配置", "desc": "读取备份配置（数据源 / 任务 / 保留策略）", "group": "备份与清理"},
    {"code": "backup_save_config", "label": "修改备份配置", "desc": "保存整体备份配置", "group": "备份与清理"},
    {"code": "backup_run", "label": "立即备份", "desc": "立即对全部备份目标执行一次备份", "group": "备份与清理"},
    {"code": "backup_run_task", "label": "备份单个目标", "desc": "只对某个备份任务执行一次备份", "group": "备份与清理"},
    {"code": "backup_save_remote", "label": "保存备份任务", "desc": "新增或修改单个备份任务（远程目标）", "group": "备份与清理"},
    {"code": "backup_delete_remote", "label": "删除备份任务", "desc": "删除单个备份任务（远程目标）", "group": "备份与清理"},
    {"code": "backup_restore", "label": "从备份恢复", "desc": "按选择的数据范围从某份备份恢复", "group": "备份与清理"},
    {"code": "backup_scheduler_start", "label": "启用定时备份", "desc": "启用由统一调度器托管的定时备份", "group": "备份与清理"},
    {"code": "backup_scheduler_stop", "label": "停用定时备份", "desc": "停用定时备份（同时清理旧的独立守护进程）", "group": "备份与清理"},
    {"code": "cleanup_overview", "label": "查看清理概览", "desc": "查看各清理项规模与可清理数量", "group": "备份与清理"},
    {"code": "cleanup_config", "label": "修改清理配置", "desc": "修改自动清理的保留天数 / 时间 / 清理项", "group": "备份与清理"},
    {"code": "cleanup_run", "label": "执行数据清理", "desc": "按当前配置实际删除过期审计 / 历史 / 日志 / 旧备份（含定时触发）", "group": "备份与清理"},
]
