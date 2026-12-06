"""编目扩展领域服务。"""
from __future__ import annotations
from typing import Any

from app.services.base import BaseModuleService
from app.services.review_delegation import ReviewDelegationService
from app.store import store


class CatalogService(BaseModuleService):
    MODULE = "catalog"
    ENTITY = "编目条目"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["古籍编号", "分类号", "主题词", "摘要", "编目员", "编目日期", "审核人"]
    REQUIRED_FIELDS = ["古籍编号", "分类号", "主题词"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交编目条目": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def __init__(self) -> None:
        self.review_service = ReviewDelegationService()

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        # 编目员只能依据最终确认意见继续提交编目条目。
        if action == "提交编目条目":
            opinion, gate_message = self.review_service.gate_catalog_submit(entry_id)
            if opinion is None:
                return None, gate_message
            result_entry, message = super()._run_action(entry_id, action)
            if result_entry is not None:
                # 固化最终确认意见快照：重新指派专家也无法改登记原专家意见。
                result_entry["审核人"] = opinion["审核专家"]
                result_entry["审核依据"] = {
                    "回执编号": opinion["回执编号"],
                    "意见编号": opinion["意见编号"],
                    "审核专家": opinion["审核专家"],
                    "鉴定领域": opinion["鉴定领域"],
                    "古籍编号": opinion["古籍编号"],
                    "审核轮次": opinion["审核轮次"],
                    "鉴定意见": opinion["鉴定意见"],
                    "原鉴定依据": opinion["原鉴定依据"],
                    "确认时间": opinion["提交时间"],
                }
                message = (
                    f"编目条目已依据最终确认意见 {opinion['意见编号']}"
                    f"（{opinion['审核专家']}）提交确认"
                )
            return result_entry, message
        return super()._run_action(entry_id, action)
