"""委托审核专用路由：办理委托、提交/确认意见、撤回与审核轮次追溯。

路径前缀使用 review-delegation（连字符），与通用资源模块 review_delegation 区分；
本路由先于通用资源路由注册，固定路径不会被 /api/{module} 抢占。
所有写操作均返回统一 ActionResult，越权与冲突时 ok=False 并附实际办理结果。
"""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas import (
    ActionResult,
    DelegationPayload,
    OpinionPayload,
    PageResult,
    WithdrawalPayload,
)
from app.services.review_delegation import ReviewDelegationService

router = APIRouter(prefix="/api/review-delegation", tags=["委托审核"])
service = ReviewDelegationService()


@router.get("", response_model=PageResult[dict])
def list_delegations(
    古籍编号: str | None = Query(default=None),
    鉴定领域: str | None = Query(default=None),
    审核专家: str | None = Query(default=None),
    编目条目: int | None = Query(default=None),
    status: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
):
    """委托台账：协调员等未受委托人员也只能查看状态。"""
    items = service.list_delegations(
        catalog_id=编目条目,
        book_no=古籍编号,
        domain=鉴定领域,
        expert=审核专家,
        status_filter=status,
    )
    total = len(items)
    start = (page - 1) * size
    return PageResult(items=items[start:start + size], total=total, page=page, size=size)


@router.post("", response_model=ActionResult)
def create_delegation(payload: DelegationPayload) -> ActionResult:
    """馆员选定编目条目与鉴定领域办理委托审核，取得审核委托回执。"""
    ok, entry, message = service.create_delegation(payload.model_dump())
    return ActionResult(ok=ok, message=message, entry=entry)


@router.get("/receipts/{receipt_no}", response_model=dict)
def get_receipt(receipt_no: str) -> dict:
    entry = service.get_receipt(receipt_no)
    return entry or {"回执编号": receipt_no, "found": False, "message": "回执不存在"}


@router.post("/receipts/{receipt_no}/opinions", response_model=ActionResult)
def submit_opinion(receipt_no: str, payload: OpinionPayload) -> ActionResult:
    """专家鉴定办理端按回执提交实际鉴定意见（办理端受理，尚未最终确认）。"""
    ok, entry, message = service.submit_opinion(receipt_no, payload.model_dump())
    return ActionResult(ok=ok, message=message, entry=entry)


@router.post("/receipts/{receipt_no}/confirm", response_model=ActionResult)
def confirm_opinion(receipt_no: str, payload: OpinionPayload) -> ActionResult:
    """专家在受理意见基础上登记最终确认意见（每轮仅一个）。"""
    ok, entry, message = service.confirm_opinion(receipt_no, payload.model_dump())
    return ActionResult(ok=ok, message=message, entry=entry)


@router.post("/receipts/{receipt_no}/withdraw", response_model=ActionResult)
def withdraw_delegation(receipt_no: str, payload: WithdrawalPayload) -> ActionResult:
    """馆员撤回委托；与已受理意见冲突时明确接续责任。"""
    ok, entry, message = service.withdraw_delegation(receipt_no, payload.model_dump())
    return ActionResult(ok=ok, message=message, entry=entry)


@router.get("/catalogs/{catalog_id}/rounds")
def round_view(catalog_id: int) -> dict:
    """同一编目条目各轮审核的委托链、意见链与接续责任。"""
    return service.round_view(catalog_id)
