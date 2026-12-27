"""审计动作：评测与调优。"""
from __future__ import annotations

TUNING_ACTIONS: list[dict] = [
    {"code": "eval_run", "label": "运行检索评测", "desc": "按评测集执行检索 / 混合 / 重排对比并记录指标", "group": "评测与调优"},
    {"code": "eval_rebind", "label": "重绑评测期望文档", "desc": "把失效的评测期望文档重绑到现存文档", "group": "评测与调优"},
    {"code": "qa_feedback", "label": "提交/撤回反馈", "desc": "对问答回答提交或撤回 👍/👎 反馈（网页或模型回传）", "group": "评测与调优"},
    {"code": "feedback_handle", "label": "处理/恢复差评", "desc": "标记差评已处理或恢复待处理", "group": "评测与调优"},
    {"code": "feedback_reclassify", "label": "改判反馈", "desc": "人工修正反馈的评价与原因（如把误判为库外的问题改回 not_found）", "group": "评测与调优"},
    {"code": "feedback_to_eval", "label": "差评转评测用例", "desc": "把差评问题转为评测集用例", "group": "评测与调优"},
    {"code": "tuning_apply", "label": "应用调参建议", "desc": "一键应用调参建议到知识库（仅重排三项）", "group": "评测与调优"},
    {"code": "tuning_revert", "label": "撤销调参应用", "desc": "把已应用的重排配置恢复为应用前快照", "group": "评测与调优"},
]
