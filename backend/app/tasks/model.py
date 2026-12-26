"""后台任务数据模型与取消异常。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Task:
    id: str
    owner_id: int
    kind: str = "ingest"
    status: str = "pending"  # pending / running / done / failed / cancelled
    cancel_requested: bool = False  # 用户请求中止：worker 在检查点 cooperate 退出
    total_files: int = 0
    done_files: int = 0
    current_file: str = ""
    file_progress: float = 0.0  # 当前文件切块向量化进度 0-1
    # 每个文档各自的进度：{doc_id(int 或 str): 0..1}，用于批量任务逐文件进度条
    file_progresses: dict = field(default_factory=dict)
    message: str = ""
    results: list = field(default_factory=list)
    skipped: list = field(default_factory=list)  # 导入时被跳过的文件及原因
    created_at: str = ""
    updated_at: str = ""

    def snapshot(self) -> dict:
        # 总体进度：已完成文件 + 当前文件进度
        overall = 0.0
        if self.total_files:
            overall = (self.done_files + self.file_progress) / self.total_files
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "cancel_requested": self.cancel_requested,
            "total_files": self.total_files,
            "done_files": self.done_files,
            "current_file": self.current_file,
            "file_progress": round(self.file_progress, 3),
            "file_progresses": {str(k): round(float(v), 3) for k, v in self.file_progresses.items()},
            "overall": round(min(overall, 1.0), 3),
            "message": self.message,
            "results": self.results,
            "skipped": self.skipped,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class TaskCancelled(Exception):
    """任务被用户中止，worker 用此异常提前退出。"""
