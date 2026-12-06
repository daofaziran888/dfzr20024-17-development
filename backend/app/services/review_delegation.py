"""委托审核领域服务。

业务规则（编目扩展的审核范围与交接能力）：
1. 馆员（编目员）按「古籍编号 + 鉴定领域」办理委托审核，取得审核委托回执；
   委托范围必须同时包含古籍和鉴定领域，缺一不办。
2. 馆员为鉴定人员限定审核权限：专家只能凭有效委托、在回执的古籍与鉴定领域内
   提交意见，不能凭版本年代委托去审另一册书或另一册的主题分类。
3. 协调员未受委托，只能查看状态，任何越权提交都返回实际办理结果（拒绝并留痕）。
4. 同一编目条目同一轮审核只允许一个最终确认意见；重复提交原审核请求返回原回执。
5. 撤回委托与专家提交意见冲突时：办理端已受理的原意见保留且可追溯，但撤回后
   新意见不生效；馆员须办理接续委托，由接续专家完成本轮最终确认。
6. 已确认意见与原鉴定依据不可篡改；重新指派专家不得把甲的意见改登记成乙的意见。
7. 编目员只能依据最终确认意见继续提交编目条目。

写操作统一返回 (ok, entry, message)：拒绝时 ok=False，若已有回执则一并返回
回执当前实际状态，并在审计轨迹留痕。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

MODULE = "review_delegation"

# 角色权限：协调员只读；馆员/编目员办理委托与撤回；专家在委托范围内提交意见。
ROLE_LIBRARIAN = "馆员"
ROLE_COORDINATOR = "协调员"
ROLE_EXPERT = "专家"

# 委托回执状态
ST_ACTIVE = "有效委托"
ST_WITHDRAWN = "已撤回"
ST_FINALIZED = "已完成"

# 意见状态
OP_NONE = ""
OP_ACCEPTED = "已受理"
OP_FINAL = "最终确认"

# 写操作结果：(是否成功, 回执或 None, 办理说明)
Result = tuple[bool, dict[str, Any] | None, str]


class ReviewDelegationService(BaseModuleService):
    """委托审核不走通用登记/动作接口，全部经由专用方法办理，回执即业务凭证。"""

    MODULE = MODULE
    ENTITY = "审核委托"
    LIST_FIELDS = [
        "回执编号", "编目条目", "古籍编号", "鉴定领域", "审核专家", "办理人",
        "审核轮次", "委托状态", "接续自回执", "原意见状态", "最终意见编号",
        "委托日期", "撤回日期", "冲突标记",
    ]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = [ST_ACTIVE, ST_WITHDRAWN, ST_FINALIZED]
    ACTION_RULES: dict[str, str] = {}

    # ------------------------------------------------------------------ 查询
    def list_delegations(
        self,
        *,
        catalog_id: int | None = None,
        book_no: str | None = None,
        domain: str | None = None,
        expert: str | None = None,
        status_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = list(store.rows(self.MODULE))
        if catalog_id is not None:
            rows = [r for r in rows if r.get("编目条目") == catalog_id]
        if book_no:
            rows = [r for r in rows if book_no.casefold() in str(r.get("古籍编号", "")).casefold()]
        if domain:
            rows = [r for r in rows if domain.casefold() in str(r.get("鉴定领域", "")).casefold()]
        if expert:
            rows = [r for r in rows if expert.casefold() in str(r.get("审核专家", "")).casefold()]
        if status_filter:
            rows = [r for r in rows if r.get("委托状态") == status_filter]
        rows.sort(key=lambda r: int(r.get("id", 0)))
        return rows

    def get_receipt(self, receipt_no: str) -> dict[str, Any] | None:
        return next(
            (r for r in store.rows(self.MODULE) if r.get("回执编号") == receipt_no),
            None,
        )

    def round_view(self, catalog_id: int) -> dict[str, Any]:
        """汇总同一编目条目各轮审核的接续责任与意见链，供编目员核对。"""
        rows = [r for r in store.rows(self.MODULE) if r.get("编目条目") == catalog_id]
        rounds: dict[int, dict[str, Any]] = {}
        for row in rows:
            round_no = int(row["审核轮次"])
            bucket = rounds.setdefault(round_no, {
                "审核轮次": round_no,
                "委托链": [],
                "最终确认意见": None,
                "待接续": False,
            })
            bucket["委托链"].append({
                "回执编号": row["回执编号"],
                "审核专家": row["审核专家"],
                "鉴定领域": row["鉴定领域"],
                "委托状态": row["委托状态"],
                "原意见状态": row.get("原意见状态", OP_NONE),
                "接续自回执": row.get("接续自回执", ""),
                "冲突标记": row.get("冲突标记", False),
            })
            if row.get("最终意见编号"):
                bucket["最终确认意见"] = {
                    "意见编号": row["最终意见编号"],
                    "审核专家": row["审核专家"],
                    "回执编号": row["回执编号"],
                }
        # 待接续仅在该轮存在撤回冲突、且本轮尚无任何最终确认意见时成立。
        for bucket in rounds.values():
            has_conflict = any(item["冲突标记"] for item in bucket["委托链"])
            bucket["待接续"] = has_conflict and bucket["最终确认意见"] is None
        return {
            "编目条目": catalog_id,
            "轮次": [rounds[key] for key in sorted(rounds)],
        }

    def final_opinion_for(self, catalog_id: int) -> dict[str, Any] | None:
        """返回该编目条目当前已最终确认的审核意见（编目提交的唯一依据）。"""
        for row in store.rows(self.MODULE):
            if row.get("编目条目") == catalog_id and row.get("最终意见编号"):
                final_opinion = next(
                    (item for item in row.get("意见链", [])
                     if item.get("意见编号") == row["最终意见编号"]),
                    None,
                )
                if final_opinion:
                    return {
                        **final_opinion,
                        "回执编号": row["回执编号"],
                        "古籍编号": row["古籍编号"],
                        "鉴定领域": row["鉴定领域"],
                        "审核轮次": row["审核轮次"],
                    }
        return None

    # ------------------------------------------------------------------ 办理委托
    def create_delegation(self, values: dict[str, Any]) -> Result:
        with store.edit(self.MODULE):
            return self._create_delegation(values)

    def _create_delegation(self, values: dict[str, Any]) -> Result:
        role = _text(values.get("办理人角色"))
        operator = _text(values.get("办理人"))
        catalog_id = values.get("编目条目")
        book_no = _text(values.get("古籍编号"))
        domain = _text(values.get("鉴定领域"))
        expert = _text(values.get("审核专家"))
        request_key = _text(values.get("请求标识"))
        continue_from = _text(values.get("接续自回执"))

        # 协调员未受委托，只能查看状态：越权办理返回实际办理结果。
        if role == ROLE_COORDINATOR:
            self._audit(
                None, "委托申请被拒绝", operator, role,
                f"协调员无委托办理权限，古籍 {book_no} 鉴定领域 {domain} 的委托未受理",
            )
            return False, None, "协调员只能查看审核状态，无权办理委托审核"
        if role != ROLE_LIBRARIAN:
            return False, None, f"角色「{role or '未声明'}」无权办理委托审核，办理人角色须为馆员"

        # 幂等：重复提交原审核请求，返回原审核回执。
        if request_key:
            existed = self._find_by_request_key(request_key)
            if existed is not None:
                return True, existed, f"重复委托请求，返回原审核回执 {existed['回执编号']}"

        # 委托范围必须同时包含古籍和鉴定领域。
        missing: list[str] = []
        if not catalog_id:
            missing.append("编目条目")
        if not book_no:
            missing.append("古籍编号")
        if not domain:
            missing.append("鉴定领域")
        if not expert:
            missing.append("审核专家")
        if not operator:
            missing.append("办理人")
        if missing:
            return False, None, f"委托范围必须包含古籍和鉴定领域，缺少必填项：{'、'.join(missing)}"

        try:
            catalog_id = int(catalog_id)
        except (TypeError, ValueError):
            return False, None, f"编目条目「{catalog_id}」不是有效编号"

        catalog = store.find("catalog", catalog_id)
        if catalog is None:
            return False, None, f"编目条目 {catalog_id} 不存在或已归档，无法办理委托审核"
        if str(catalog.get("古籍编号", "")).strip() != book_no:
            return False, None, (
                f"古籍编号 {book_no} 与编目条目 {catalog_id} 登记的"
                f"《{catalog.get('古籍编号', '')}》不一致，委托范围不予受理"
            )

        source = None
        if continue_from:
            source = self.get_receipt(continue_from)
            if source is None:
                return False, None, f"接续回执 {continue_from} 不存在"
            if source.get("编目条目") != catalog_id:
                return False, None, "接续委托必须与原委托属于同一编目条目、同一轮审核"
            if source.get("委托状态") != ST_WITHDRAWN:
                return False, None, f"回执 {continue_from} 未撤回，无需办理接续委托"
            if source.get("原意见状态") != OP_ACCEPTED:
                return False, None, (
                    f"回执 {continue_from} 不存在已受理原意见，"
                    "撤回后无冲突待接续，应直接办理新一轮委托"
                )

        # 同一古籍 + 鉴定领域在委托有效期间不得重复委托。
        active_same_scope = [
            r for r in store.rows(self.MODULE)
            if r.get("编目条目") == catalog_id
            and r.get("古籍编号") == book_no
            and r.get("鉴定领域") == domain
            and r.get("委托状态") == ST_ACTIVE
        ]
        if active_same_scope:
            other = active_same_scope[0]
            return False, None, (
                f"古籍 {book_no}「{domain}」已有有效委托 {other['回执编号']}"
                f"（专家 {other['审核专家']}），同一轮审核不得重复委托"
            )

        if source is not None:
            round_no = int(source["审核轮次"])
        else:
            round_no = self._next_round(catalog_id)

        rows = store.rows(self.MODULE)
        entry_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
        receipt_no = f"RD-{entry_id:04d}"
        entry = {
            "id": entry_id,
            "回执编号": receipt_no,
            "编目条目": catalog_id,
            "古籍编号": book_no,
            "鉴定领域": domain,
            "审核专家": expert,
            "办理人": operator,
            "审核轮次": round_no,
            "委托状态": ST_ACTIVE,
            "接续自回执": continue_from,
            "委托日期": _now(),
            "撤回日期": "",
            "撤回人": "",
            "冲突标记": False,
            "冲突说明": "",
            "原意见状态": OP_NONE,
            "最终意见编号": "",
            "意见链": [],
            "审计轨迹": [],
            "请求标识": request_key,
            "status": ST_ACTIVE,
            "pending": True,
            "abnormal": False,
        }
        self._audit(
            entry,
            "接续委托已受理" if source is not None else "委托已受理",
            operator, role,
            (
                f"接续撤回回执 {continue_from}，本轮（第{round_no}轮）接续责任转交 {expert}"
                if source is not None
                else f"限定 {expert} 仅可审核古籍 {book_no} 的「{domain}」，第{round_no}轮"
            ),
        )
        rows.append(entry)
        return True, entry, f"委托审核已受理，回执编号 {receipt_no}"

    # ------------------------------------------------------------------ 专家提交意见
    def submit_opinion(self, receipt_no: str, values: dict[str, Any]) -> Result:
        with store.edit(self.MODULE):
            return self._submit_opinion(receipt_no, values, final=False)

    def confirm_opinion(self, receipt_no: str, values: dict[str, Any]) -> Result:
        with store.edit(self.MODULE):
            return self._submit_opinion(receipt_no, values, final=True)

    def _submit_opinion(self, receipt_no: str, values: dict[str, Any], *, final: bool) -> Result:
        role = _text(values.get("办理人角色"))
        operator = _text(values.get("专家"))
        opinion_text = _text(values.get("鉴定意见"))
        basis = _text(values.get("原鉴定依据"))
        request_key = _text(values.get("请求标识"))
        entry = self.get_receipt(receipt_no)

        if entry is None:
            return False, None, f"审核委托回执 {receipt_no} 不存在，办理端无法受理"

        # 协调员越权提交：返回实际办理结果并留痕。
        if role == ROLE_COORDINATOR:
            self._audit(entry, "意见提交被拒绝", operator or "未署名", role,
                        f"协调员未受委托，回执 {receipt_no} 的提交未受理")
            return False, entry, f"协调员未受委托，只能查看回执 {receipt_no} 状态，提交已被拒绝"
        if role != ROLE_EXPERT:
            self._audit(entry, "意见提交被拒绝", operator or "未署名", role or "未声明角色",
                        f"非鉴定人员提交，回执 {receipt_no} 未受理")
            return False, entry, f"角色「{role or '未声明'}」无权提交专家鉴定意见"

        # 幂等：同一审核请求重复提交，返回原审核回执与原意见。
        if request_key:
            dup = self._find_opinion_by_request_key(entry, request_key)
            if dup is not None:
                return True, entry, f"重复审核请求，返回原审核回执 {receipt_no}（意见 {dup['意见编号']}）"

        if not operator:
            return False, entry, "提交意见须署名专家"
        if operator != entry["审核专家"]:
            self._audit(entry, "意见提交被拒绝", operator, role,
                        f"专家 {operator} 不在回执限定的审核人员内")
            return False, entry, (
                f"回执 {receipt_no} 限定审核专家为 {entry['审核专家']}，"
                f"{operator} 无权在该委托下提交意见"
            )

        if entry["委托状态"] == ST_WITHDRAWN:
            self._audit(entry, "意见提交被拒绝", operator, role,
                        "委托已撤回，撤回后的新意见不生效")
            return False, entry, (
                f"回执 {receipt_no} 已撤回，撤回后的新意见不能直接生效；"
                f"原受理意见保留可追溯（{entry.get('原意见状态', OP_NONE) or '无'}），"
                "须由馆员办理接续委托后在新回执下提交"
            )
        if entry["委托状态"] == ST_FINALIZED:
            self._audit(entry, "意见提交被拒绝", operator, role,
                        "本轮审核已有最终确认意见")
            return False, entry, (
                f"回执 {receipt_no} 已完成，本轮审核最终确认意见为 "
                f"{entry['最终意见编号']}，同一轮审核只允许一个最终确认意见"
            )

        if not opinion_text:
            return False, entry, "鉴定意见不能为空"
        if final and not basis:
            return False, entry, "最终确认须附原鉴定依据，确保审核意见可追溯"

        if final:
            if entry.get("原意见状态") != OP_ACCEPTED:
                return False, entry, "须先由办理端受理鉴定意见，才能最终确认"
            # 同一编目条目同一轮审核只允许一个最终确认意见。
            blocked = [
                r for r in store.rows(self.MODULE)
                if r.get("编目条目") == entry["编目条目"]
                and r.get("审核轮次") == entry["审核轮次"]
                and r.get("最终意见编号")
            ]
            if blocked:
                other = blocked[0]
                self._audit(entry, "最终确认被拒绝", operator, role,
                            f"本轮最终意见已由回执 {other['回执编号']} 登记")
                return False, entry, (
                    f"第 {entry['审核轮次']} 轮审核已有最终确认意见 "
                    f"{other['最终意见编号']}（{other['审核专家']}），"
                    "同一轮审核只允许一个最终确认意见"
                )

        rows = store.rows(self.MODULE)
        target = next(r for r in rows if r["回执编号"] == receipt_no)
        seq = len(target["意见链"]) + 1
        opinion_id = f"{receipt_no}-OP{seq}"
        opinion = {
            "意见编号": opinion_id,
            "审核专家": operator,
            "鉴定领域": target["鉴定领域"],
            "古籍编号": target["古籍编号"],
            "鉴定意见": opinion_text,
            "原鉴定依据": basis,
            "意见状态": OP_FINAL if final else OP_ACCEPTED,
            "提交时间": _now(),
            "请求标识": request_key,
        }
        target["意见链"].append(opinion)
        if final:
            target["最终意见编号"] = opinion_id
            target["委托状态"] = ST_FINALIZED
            target["status"] = ST_FINALIZED
            target["pending"] = False
            self._audit(target, "意见最终确认", operator, role,
                        f"意见 {opinion_id} 成为第 {target['审核轮次']} 轮最终确认意见")
            return True, target, f"鉴定意见已最终确认（{opinion_id}），编目员可据此提交编目条目"

        target["原意见状态"] = OP_ACCEPTED
        self._audit(target, "意见已受理待确认", operator, role,
                    f"办理端已受理原意见 {opinion_id}，尚未最终确认")
        return True, target, f"鉴定意见已由办理端受理（{opinion_id}），待最终确认"

    # ------------------------------------------------------------------ 馆员撤回
    def withdraw_delegation(self, receipt_no: str, values: dict[str, Any]) -> Result:
        with store.edit(self.MODULE):
            return self._withdraw_delegation(receipt_no, values)

    def _withdraw_delegation(self, receipt_no: str, values: dict[str, Any]) -> Result:
        role = _text(values.get("办理人角色"))
        operator = _text(values.get("办理人"))
        reason = _text(values.get("撤回原因"))
        entry = self.get_receipt(receipt_no)
        if entry is None:
            return False, None, f"审核委托回执 {receipt_no} 不存在，无法撤回"
        if role == ROLE_COORDINATOR:
            self._audit(entry, "撤回被拒绝", operator or "未署名", role,
                        "协调员无撤回权限")
            return False, entry, f"协调员只能查看回执 {receipt_no} 状态，无权撤回委托"
        if role != ROLE_LIBRARIAN:
            return False, entry, f"角色「{role or '未声明'}」无权撤回委托审核"
        if not operator:
            return False, entry, "撤回须署名办理人"

        if entry["委托状态"] == ST_FINALIZED:
            self._audit(entry, "撤回被拒绝", operator, role,
                        "最终确认意见已登记，委托不可撤回")
            return False, entry, (
                f"回执 {receipt_no} 已有最终确认意见 {entry['最终意见编号']}，"
                "已确认审核意见不可撤回，须按新一轮审核重新委托"
            )
        if entry["委托状态"] == ST_WITHDRAWN:
            return False, entry, f"回执 {receipt_no} 已撤回，请勿重复操作"

        rows = store.rows(self.MODULE)
        target = next(r for r in rows if r["回执编号"] == receipt_no)
        target["委托状态"] = ST_WITHDRAWN
        target["status"] = ST_WITHDRAWN
        target["撤回日期"] = _now()
        target["撤回人"] = operator
        # 冲突：办理端已受理原意见但尚未最终确认。
        if target.get("原意见状态") == OP_ACCEPTED:
            target["冲突标记"] = True
            target["abnormal"] = True
            target["冲突说明"] = (
                "撤回委托与专家提交意见冲突：原意见已受理但未最终确认，"
                "原意见保留可追溯且不生效，须办理接续委托完成本轮审核"
            )
            self._audit(target, "撤回与受理意见冲突", operator, role,
                        target["冲突说明"] + (f"；撤回原因：{reason}" if reason else ""))
            message = (
                f"回执 {receipt_no} 已撤回，与专家已受理意见发生冲突："
                f"原意见（{target['意见链'][-1]['意见编号']}，{target['审核专家']}）保留可追溯但不生效，"
                "本轮审核接续责任须通过接续委托重新指派"
            )
        else:
            self._audit(target, "委托已撤回", operator, role,
                        f"撤回原因：{reason or '未填写'}")
            message = f"回执 {receipt_no} 已撤回，本轮尚未受理专家意见"
        return True, target, message

    # ------------------------------------------------------------------ 编目提交闸门
    def gate_catalog_submit(self, catalog_id: int) -> tuple[dict[str, Any] | None, str]:
        """编目员提交编目条目前，核验是否存在可依据的最终确认意见。"""
        opinion = self.final_opinion_for(catalog_id)
        if opinion is None:
            round_info = self.round_view(catalog_id)
            pending = [r for rnd in round_info["轮次"] if rnd["待接续"] for r in rnd["委托链"]]
            if pending:
                receipt = pending[0]["回执编号"]
                return None, (
                    f"编目条目 {catalog_id} 存在撤回冲突（回执 {receipt}），"
                    "撤回后的新意见未生效，须先办理接续委托并取得最终确认意见"
                )
            return None, (
                f"编目条目 {catalog_id} 尚无最终确认的专家审核意见，"
                "须先办理委托审核并取得最终确认意见，才能提交编目条目"
            )
        return opinion, ""

    # ------------------------------------------------------------------ 通用接口拦截
    def create_entry(self, values: dict[str, Any]):  # type: ignore[override]
        # 与通用资源路由的 (entry, missing) 契约对齐，由路由拼成统一提示。
        return None, ["委托审核须通过 /api/review-delegation 专用接口办理，通用登记不受理"]

    def run_action(self, entry_id: int, action: str):  # type: ignore[override]
        return None, "委托审核不支持通用动作接口，请在委托审核工作台按回执办理"

    # ------------------------------------------------------------------ 内部工具
    def _next_round(self, catalog_id: int) -> int:
        # 轮次按编目条目计：同一条目同轮可并行多个鉴定领域委托，
        # 但一轮只允许一个最终确认意见；存在有效/在途委托时沿用当前轮次。
        rows = [
            r for r in store.rows(self.MODULE)
            if r.get("编目条目") == catalog_id and r.get("委托状态") != ST_WITHDRAWN
        ]
        if rows:
            return max(int(r["审核轮次"]) for r in rows)
        all_rounds = [
            int(r["审核轮次"]) for r in store.rows(self.MODULE)
            if r.get("编目条目") == catalog_id
        ]
        return (max(all_rounds) + 1) if all_rounds else 1

    def _find_by_request_key(self, request_key: str) -> dict[str, Any] | None:
        return next(
            (r for r in store.rows(self.MODULE) if r.get("请求标识") == request_key),
            None,
        )

    @staticmethod
    def _find_opinion_by_request_key(entry: dict[str, Any], request_key: str) -> dict[str, Any] | None:
        return next(
            (op for op in entry.get("意见链", []) if op.get("请求标识") == request_key),
            None,
        )

    @staticmethod
    def _audit(entry: dict[str, Any] | None, event: str, operator: str, role: str, detail: str) -> None:
        if entry is None:
            return
        entry.setdefault("审计轨迹", []).append({
            "时间": _now(),
            "事件": event,
            "操作人": operator,
            "角色": role,
            "说明": detail,
        })


def _text(value: Any) -> str:
    """把 None 等空值归一化为空串，避免 str(None) 变成 'None'。"""
    return str(value).strip() if value is not None else ""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
