"""LLM 探测与接口注册表（向量化 / 问答）模型。"""
from __future__ import annotations

from pydantic import BaseModel, Field


class LLMModelsIn(BaseModel):
    base_url: str = ""
    api_key: str | None = None


class LLMTestIn(BaseModel):
    base_url: str = ""
    api_key: str | None = None
    model: str = ""


class ProfileIn(BaseModel):
    """接口增改通用模型：两类接口的字段都可选，由服务层按类型校验必填项。"""
    name: str | None = Field(default=None, min_length=1, max_length=64)
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    dimensions: int | None = None
    batch_size: int | None = None
    timeout: float | None = None
    max_retries: int | None = None
    probe_text: str | None = None
    enabled: bool | None = None
    is_default: bool | None = None
    # OCR 接口：engine=local 走本地模型（model_id 指向内置清单）；engine=vision 走远程视觉接口
    engine: str | None = None
    model_id: str | None = None
    options: dict | None = None


class ProfileTestIn(BaseModel):
    """测试/拉模型：可指定已存接口 id，也可直接传未保存的表单值。"""
    profile_id: int | None = None
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    engine: str | None = None
    model_id: str | None = None
    options: dict | None = None
