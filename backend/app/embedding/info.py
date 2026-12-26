"""Embedding 元信息探测、缓存与指纹校验。"""
from __future__ import annotations

from .common import EmbeddingInfo, _cfg_key, _g, _infos, _lock
from .transport import _detect_model_name, _parse_openai, _parse_texts, _post


def _probe(cfg: dict | None = None) -> EmbeddingInfo:
    # 探测文本用内置默认值；用户配置里若带 probe_text 则用之
    probe_text = cfg.get("embedding_probe_text") if cfg else None
    probe = [str(probe_text or "知识库向量化服务连通性探测")]
    model = _g(cfg, "embedding_model")
    payload: dict = {"input": probe}
    if model:
        payload["model"] = model
    style = "openai"
    body = _post(payload, cfg)
    parsed = _parse_openai(body, 1)
    if parsed is None:
        body2 = _post({"texts": probe}, cfg)
        parsed = _parse_texts(body2, 1)
        if parsed is None:
            raise RuntimeError(
                f"无法探测 embedding 服务，请检查地址 {_g(cfg, 'embedding_base_url')} 及格式"
            )
        style = "texts"
    dim = int(_g(cfg, "embedding_dimensions")) or len(parsed[0])
    model = model or _detect_model_name(cfg) or "default"
    info = EmbeddingInfo(
        model=model,
        dim=dim,
        url=str(_g(cfg, "embedding_base_url")).rstrip("/"),
        style=style,
    )
    return info


def ensure_info(cfg: dict | None = None) -> EmbeddingInfo:
    """探测并缓存 embedding 元信息（按配置指纹，线程安全）。"""
    key = _cfg_key(cfg)
    info = _infos.get(key)
    if info is not None:
        return info
    with _lock:
        info = _infos.get(key)
        if info is not None:
            return info
        info = _probe(cfg)
        _infos[key] = info
        return info


def current_info(cfg: dict | None = None) -> EmbeddingInfo | None:
    return _infos.get(_cfg_key(cfg))


def reset_info(cfg: dict | None = None) -> None:
    """清空探测缓存。cfg=None 清空全部；否则只清对应配置。"""
    with _lock:
        if cfg is None:
            _infos.clear()
        else:
            _infos.pop(_cfg_key(cfg), None)


def check_fingerprint(saved_fingerprint: str, cfg: dict | None = None) -> bool:
    """校验知识库记录的指纹与（用户）当前配置是否一致。"""
    info = ensure_info(cfg)
    return saved_fingerprint == info.fingerprint
