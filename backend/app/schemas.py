"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class DelegationPayload(BaseModel):
    """馆员办理委托审核 / 接续委托。"""
    编目条目: int
    古籍编号: str
    鉴定领域: str
    审核专家: str
    办理人: str
    办理人角色: str = "馆员"
    接续自回执: str | None = None
    请求标识: str | None = None


class OpinionPayload(BaseModel):
    """专家鉴定办理端按回执提交实际鉴定意见。"""
    专家: str
    办理人角色: str = "专家"
    鉴定意见: str
    原鉴定依据: str | None = None
    请求标识: str | None = None


class WithdrawalPayload(BaseModel):
    """馆员撤回委托。"""
    办理人: str
    办理人角色: str = "馆员"
    撤回原因: str | None = None
