"""检索评测集与 A/B 批量评测路由（个人空间，需登录；写操作排除只读用户）。"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from .. import auth, eval_service

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.get("/datasets")
def list_datasets(user=Depends(auth.current_user)):
    return eval_service.list_datasets(user)


@router.post("/datasets", status_code=201)
def create_dataset(payload: dict, user=Depends(auth.current_user)):
    return eval_service.create_dataset(payload, user)


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: int, user=Depends(auth.current_user)):
    return eval_service.get_dataset(dataset_id, user)


@router.put("/datasets/{dataset_id}")
def update_dataset(dataset_id: int, payload: dict, user=Depends(auth.current_user)):
    return eval_service.update_dataset(dataset_id, payload, user)


@router.delete("/datasets/{dataset_id}")
def delete_dataset(dataset_id: int, user=Depends(auth.current_user)):
    eval_service.delete_dataset(dataset_id, user)
    return {"ok": True, "message": "已删除"}


@router.post("/datasets/{dataset_id}/cases", status_code=201)
def add_case(dataset_id: int, payload: dict, user=Depends(auth.current_user)):
    return eval_service.add_case(dataset_id, payload, user)


@router.post("/datasets/{dataset_id}/cases/bulk", status_code=201)
def add_cases_bulk(dataset_id: int, payload: dict, user=Depends(auth.current_user)):
    return eval_service.add_cases_bulk(dataset_id, payload, user)


@router.put("/cases/{case_id}")
def update_case(case_id: int, payload: dict, user=Depends(auth.current_user)):
    return eval_service.update_case(case_id, payload, user)


@router.delete("/cases/{case_id}")
def delete_case(case_id: int, user=Depends(auth.current_user)):
    eval_service.delete_case(case_id, user)
    return {"ok": True, "message": "已删除"}


@router.post("/cases/from-feedback", status_code=201)
def create_case_from_feedback(payload: dict, user=Depends(auth.current_user)):
    """差评转评测用例：{qa_id, dataset_id, expected_kw?, expected_docs?, note?}。"""
    return eval_service.create_case_from_feedback(payload or {}, user)


@router.get("/stale-doc-refs")
def stale_doc_refs(user=Depends(auth.current_user)):
    """评测用例里「期望文档」已失效（文档被删除）的条目与同名重绑候选。"""
    return eval_service.stale_doc_refs(user)


@router.post("/rebind-doc-refs")
def rebind_doc_refs(payload: dict, user=Depends(auth.current_user)):
    """把失效的期望文档重绑到现存文档：{items:[{case_id, from_doc_id, to_doc_id}]}。"""
    return eval_service.rebind_doc_refs(payload or {}, user)


@router.post("/datasets/{dataset_id}/runs", status_code=201)
def run_eval(dataset_id: int, payload: dict | None = None, user=Depends(auth.current_user)):
    return eval_service.run_eval(dataset_id, payload or {}, user)


@router.get("/runs")
def list_runs(dataset_id: int | None = None, limit: int = 30, user=Depends(auth.current_user)):
    return eval_service.list_runs(user, dataset_id, limit)


@router.get("/runs/{run_id}")
def get_run(run_id: int, user=Depends(auth.current_user)):
    return eval_service.get_run(run_id, user)


@router.delete("/runs/{run_id}")
def delete_run(run_id: int, user=Depends(auth.current_user)):
    eval_service.delete_run(run_id, user)
    return {"ok": True, "message": "已删除"}
