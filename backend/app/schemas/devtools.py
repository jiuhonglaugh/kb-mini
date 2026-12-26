"""切块/解析预览与自定义方法模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class ChunkPreviewIn(BaseModel):
    text: str = ""
    chunk_size: int | None = None
    chunk_overlap: int | None = None
    chunker: str | None = None  # 指定切块器 id；空/auto=按格式或用户配置
    filename: str = ""  # 用于 auto 模式按后缀推断切块器
    remove_blank_lines: bool = False  # 切块前去除空行


class ChunkDevIn(BaseModel):
    """切块开发沙箱：运行用户编写的 split 代码，返回切块结果与 console。"""
    code: str = ""                       # 用户代码，需定义 split(text, chunk_size, overlap)
    text: str = ""                       # 待切块文本
    chunk_size: int = 500
    chunk_overlap: int = 0
    filename: str = ""                   # 仅用于展示


class ParseDevIn(BaseModel):
    """解析开发沙箱：运行用户编写的 parse 代码，把原始文件字节解析成文本。"""
    code: str = ""                       # 用户代码，需定义 parse(data: bytes, filename: str)
    filename: str = ""                   # 文件名（含后缀），传给 parse 供按格式分支
    file_b64: str = ""                   # 原始文件字节的 base64 编码


class ChunkMethodIn(BaseModel):
    """切块方法保存/提交：用户内按 id  upsert。"""
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=128)
    code: str = ""                       # 已提交代码（提交时写入）
    draft_code: str = ""                 # 已保存草稿
    types: list[str] = Field(default_factory=list)
    chunker_id: str = "text"
    enabled: bool = True
    commit: bool = False                 # True=本次为提交动作（写 code），否则只存草稿
    group_id: str = ""                   # 所属自定义分组；''=未分组
    sort_order: int = 0                  # 组内排序
    scope: str = "user"                  # user=个人方法；team=团队共享方法
    team_id: int = 0                     # scope=team 时所属团队


class ChunkMethodGroupIn(BaseModel):
    """自定义切块方法分组：用户内按 id upsert。"""
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=128)
    sort_order: int = 0


class ChunkMethodGroupOut(BaseModel):
    id: str
    name: str
    sort_order: int = 0


class ParseMethodIn(BaseModel):
    """解析方法保存/提交：用户内按 id upsert。"""
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=128)
    code: str = ""                       # 已提交代码（提交时写入）
    draft_code: str = ""                 # 已保存草稿
    types: list[str] = Field(default_factory=list)
    enabled: bool = True
    commit: bool = False                 # True=本次为提交动作（写 code），否则只存草稿
    group_id: str = ""                   # 所属自定义分组；''=未分组
    sort_order: int = 0
    scope: str = "user"                  # user=个人方法；team=团队共享方法
    team_id: int = 0                     # scope=team 时所属团队


class ParseMethodGroupIn(BaseModel):
    """自定义解析方法分组：用户内按 id upsert。"""
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=128)
    sort_order: int = 0


class ParseMethodGroupOut(BaseModel):
    id: str
    name: str
    sort_order: int = 0


class ChunkMethodOut(BaseModel):
    id: str
    name: str
    code: str = ""
    draft_code: str = ""
    types: list[str] = Field(default_factory=list)
    chunker_id: str = "text"
    enabled: bool = True
    is_builtin: bool = False
    updated_at: str = ""
