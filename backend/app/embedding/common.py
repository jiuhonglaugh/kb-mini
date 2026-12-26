"""Embedding 元信息、配置取值与探测缓存（线程安全共享状态）。"""
from __future__ import annotations

import threading
from dataclasses import dataclass

from ..config import settings


@dataclass(frozen=True)
class EmbeddingInfo:
    model: str
    dim: int
    url: str
    style: str  # "openai" | "texts"

    @property
    def fingerprint(self) -> str:
        # style 是服务端固有属性，不纳入指纹；模型/端点/维度任一变化即失配
        return f"{self.url}|{self.model}|{self.dim}"


def _g(cfg: dict | None, key: str):
    """从用户配置取值，缺省回退全局 settings。"""
    if cfg is not None and key in cfg:
        return cfg[key]
    return getattr(settings, key)


def _cfg_key(cfg: dict | None) -> str:
    return (
        f"{str(_g(cfg, 'embedding_base_url')).rstrip('/')}||"
        f"{_g(cfg, 'embedding_model')}||{_g(cfg, 'embedding_dimensions')}"
    )


def _headers(cfg: dict | None) -> dict[str, str]:
    key = str(_g(cfg, "embedding_api_key") or "").strip()
    return {"Authorization": f"Bearer {key}"} if key else {}


def normalize_model_name(name: str) -> str:
    """模型名归一化（仅用于向量空间指纹比较）。

    忽略大小写、首尾空白与组织前缀（如 `BAAI/bge-small-zh-v1.5` 与
    `bge-small-zh-v1.5` 指向同一模型权重），避免仅因配置写法不同误判为换模型。
    维度仍单独严格比较，不会放宽不同维度向量的兼容性。
    """
    return str(name or "").strip().lower().rsplit("/", 1)[-1]


def model_matches(saved: str, current: str) -> bool:
    """判断两个模型名是否属于同一向量空间（按归一化主体名比较）。"""
    return normalize_model_name(saved) == normalize_model_name(current)


def fingerprint_matches(saved_fp: str, info: EmbeddingInfo) -> bool:
    """校验文档上的 `model|dim` 指纹与当前探测信息是否兼容。"""
    model, _, dim = str(saved_fp or "").partition("|")
    if not model or not dim:
        return False
    try:
        return model_matches(model, info.model) and int(dim) == int(info.dim)
    except ValueError:
        return False


# 按配置指纹缓存的探测信息
_infos: dict[str, EmbeddingInfo] = {}
_lock = threading.Lock()
