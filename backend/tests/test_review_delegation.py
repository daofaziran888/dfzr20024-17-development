"""委托审核（编目扩展审核范围与交接能力）业务规则测试。

覆盖：
- 委托范围必须同时包含古籍和鉴定领域，办理后取得审核委托回执；
- 专家权限限定在回执的古籍与鉴定领域内，越权/越领域提交被拒绝并留痕；
- 协调员未受委托只能查看状态，越权提交返回实际办理结果；
- 同一编目条目同一轮审核只允许一个最终确认意见，重复请求返回原回执；
- 撤回委托与已受理意见冲突时的接续责任、意见保留与新意见失效；
- 重新指派专家不得把甲的意见改登记成乙的意见，已确认意见与原依据可追溯；
- 编目员只能依据最终确认意见提交编目条目。
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

API = "/api/review-delegation"


def uniq(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def make_delegation(catalog_id: int, book_no: str, domain: str, expert: str, **extra):
    payload = {
        "编目条目": catalog_id,
        "古籍编号": book_no,
        "鉴定领域": domain,
        "审核专家": expert,
        "办理人": "刘编辑",
        "办理人角色": "馆员",
    }
    payload.update(extra)
    return client.post(API, json=payload)


def new_catalog(book_no: str) -> int:
    resp = client.post("/api/catalog", json={"values": {
        "古籍编号": book_no,
        "分类号": uniq("CLS"),
        "主题词": "测试主题",
        "编目员": "刘编辑",
    }})
    assert resp.json()["ok"] is True
    return resp.json()["entry"]["id"]


class TestDelegationScope:
    """委托范围与权限限定。"""

    def test_delegation_requires_book_and_domain(self):
        catalog_id = new_catalog("BK-0001")
        resp = make_delegation(catalog_id, "BK-0001", "", "甲专家")
        data = resp.json()
        assert data["ok"] is False
        assert "鉴定领域" in data["message"]
        assert "委托范围必须包含古籍和鉴定领域" in data["message"]

    def test_delegation_book_must_match_catalog(self):
        catalog_id = new_catalog("BK-0001")
        resp = make_delegation(catalog_id, "BK-0002", "版本年代", "甲专家")
        assert resp.json()["ok"] is False
        assert "不一致" in resp.json()["message"]

    def test_delegation_returns_receipt(self):
        catalog_id = new_catalog("BK-0001")
        resp = make_delegation(catalog_id, "BK-0001", uniq("版本年代"), "甲专家")
        data = resp.json()
        assert data["ok"] is True
        assert data["entry"]["回执编号"].startswith("RD-")
        assert data["entry"]["委托状态"] == "有效委托"
        assert data["entry"]["审核轮次"] == 1

    def test_duplicate_request_returns_original_receipt(self):
        catalog_id = new_catalog("BK-0001")
        request_key = uniq("REQ")
        first = make_delegation(catalog_id, "BK-0001", uniq("纸张"), "甲专家",
                                请求标识=request_key)
        receipt_no = first.json()["entry"]["回执编号"]
        second = make_delegation(catalog_id, "BK-0001", "纸张", "甲专家",
                                 请求标识=request_key)
        data = second.json()
        assert data["ok"] is True
        assert data["entry"]["回执编号"] == receipt_no
        assert "原审核回执" in data["message"]

    def test_same_scope_active_delegation_rejected(self):
        catalog_id = new_catalog("BK-0001")
        domain = uniq("装帧")
        make_delegation(catalog_id, "BK-0001", domain, "甲专家")
        again = make_delegation(catalog_id, "BK-0001", domain, "乙专家")
        assert again.json()["ok"] is False
        assert "同一轮审核不得重复委托" in again.json()["message"]

    def test_version_delegation_cannot_cover_topic_classification(self):
        """同一专家不能凭版本年代委托审核另一册的主题分类。"""
        catalog_a = new_catalog("BK-0001")
        catalog_b = new_catalog("BK-0002")
        # 甲只拿到 BK-0001 版本年代委托
        resp = make_delegation(catalog_a, "BK-0001", "版本年代", "甲专家")
        receipt_a = resp.json()["entry"]["回执编号"]
        # BK-0002 主题分类委托给乙
        resp = make_delegation(catalog_b, "BK-0002", "主题分类", "乙专家")
        receipt_b = resp.json()["entry"]["回执编号"]
        # 甲不能在乙的回执上提交
        resp = client.post(f"{API}/receipts/{receipt_b}/opinions", json={
            "专家": "甲专家", "办理人角色": "专家", "鉴定意见": "跨领域越权意见"})
        assert resp.json()["ok"] is False
        assert "限定审核专家为 乙专家" in resp.json()["message"]
        # 甲在自己回执上的意见领域被锁定为版本年代、古籍锁定为 BK-0001
        receipt = client.get(f"{API}/receipts/{receipt_a}").json()
        assert receipt["古籍编号"] == "BK-0001"
        assert receipt["鉴定领域"] == "版本年代"

    def test_nonexpert_and_wrong_expert_rejected(self):
        catalog_id = new_catalog("BK-0001")
        receipt_no = make_delegation(catalog_id, "BK-0001", uniq("墨迹"),
                                     "甲专家").json()["entry"]["回执编号"]
        resp = client.post(f"{API}/receipts/{receipt_no}/opinions", json={
            "专家": "乙专家", "办理人角色": "专家", "鉴定意见": "乙越权"})
        assert resp.json()["ok"] is False
        assert "无权在该委托下提交意见" in resp.json()["message"]


class TestCoordinatorReadOnly:
    """未受委托的协调员只能查看状态。"""

    def test_coordinator_cannot_create_delegation(self):
        catalog_id = new_catalog("BK-0002")
        resp = make_delegation(catalog_id, "BK-0002", uniq("校勘"), "甲专家",
                               办理人="陈助理", 办理人角色="协调员")
        assert resp.json()["ok"] is False
        assert "只能查看审核状态" in resp.json()["message"]

    def test_coordinator_can_list_but_cannot_submit(self):
        catalog_id = new_catalog("BK-0002")
        receipt_no = make_delegation(catalog_id, "BK-0002", uniq("纸张年代"),
                                     "甲专家").json()["entry"]["回执编号"]
        listed = client.get(f"{API}?编目条目={catalog_id}")
        assert listed.status_code == 200
        assert listed.json()["total"] >= 1
        resp = client.post(f"{API}/receipts/{receipt_no}/opinions", json={
            "专家": "陈助理", "办理人角色": "协调员", "鉴定意见": "越权"})
        data = resp.json()
        assert data["ok"] is False
        assert "协调员未受委托" in data["message"]
        # 越权提交仍返回回执实际状态，并在审计轨迹留痕
        assert data["entry"]["回执编号"] == receipt_no
        assert any("拒绝" in event["事件"] for event in data["entry"]["审计轨迹"])

    def test_coordinator_cannot_withdraw(self):
        catalog_id = new_catalog("BK-0002")
        receipt_no = make_delegation(catalog_id, "BK-0002", uniq("避讳"),
                                     "甲专家").json()["entry"]["回执编号"]
        resp = client.post(f"{API}/receipts/{receipt_no}/withdraw", json={
            "办理人": "陈助理", "办理人角色": "协调员"})
        assert resp.json()["ok"] is False
        assert "无权撤回委托" in resp.json()["message"]


class TestConflictAndContinuation:
    """撤回委托与专家提交意见冲突的完整接续场景（按序执行）。"""

    def test_01_accepted_opinion_then_withdraw_conflicts(self):
        catalog_id = new_catalog("BK-0001")
        receipt_no = make_delegation(catalog_id, "BK-0001", "版本年代",
                                     "甲专家").json()["entry"]["回执编号"]
        # 甲在有效委托下提交版本年代审核，办理端受理但尚未最终确认
        resp = client.post(f"{API}/receipts/{receipt_no}/opinions", json={
            "专家": "甲专家", "鉴定意见": "原意见：南宋绍兴刻本",
            "请求标识": uniq("OP")})
        assert resp.json()["ok"] is True
        assert resp.json()["entry"]["原意见状态"] == "已受理"
        # 馆员撤回委托 -> 冲突
        resp = client.post(f"{API}/receipts/{receipt_no}/withdraw", json={
            "办理人": "刘编辑", "撤回原因": "改请乙专家复核"})
        data = resp.json()
        assert data["ok"] is True
        assert data["entry"]["冲突标记"] is True
        assert "冲突" in data["message"]
        self.__class__.catalog_id = catalog_id
        self.__class__.receipt_a = receipt_no

    def test_02_new_opinion_after_withdraw_not_effective(self):
        receipt_a = self.__class__.receipt_a
        before = client.get(f"{API}/receipts/{receipt_a}").json()
        resp = client.post(f"{API}/receipts/{receipt_a}/opinions", json={
            "专家": "甲专家", "鉴定意见": "撤回后的新意见"})
        data = resp.json()
        assert data["ok"] is False
        assert "撤回后的新意见不能直接生效" in data["message"]
        after = client.get(f"{API}/receipts/{receipt_a}").json()
        # 意见链没有增加，原意见仍保留且仍署名甲
        assert len(after["意见链"]) == len(before["意见链"]) == 1
        assert after["意见链"][0]["审核专家"] == "甲专家"
        assert after["意见链"][0]["鉴定意见"] == "原意见：南宋绍兴刻本"

    def test_03_catalog_blocked_while_conflict_open(self):
        resp = client.post(f"/api/catalog/{self.__class__.catalog_id}/actions",
                           json={"action": "提交编目条目"})
        assert resp.json()["ok"] is False
        assert "撤回冲突" in resp.json()["message"]

    def test_04_continuation_delegation_keeps_same_round(self):
        catalog_id = self.__class__.catalog_id
        receipt_a = self.__class__.receipt_a
        resp = make_delegation(catalog_id, "BK-0001", "版本年代", "乙专家",
                               接续自回执=receipt_a)
        data = resp.json()
        assert data["ok"] is True
        receipt_b = data["entry"]["回执编号"]
        assert data["entry"]["审核轮次"] == 1
        assert data["entry"]["接续自回执"] == receipt_a
        self.__class__.receipt_b = receipt_b

    def test_05_expert_a_cannot_write_on_continuation_to_b(self):
        resp = client.post(f"{API}/receipts/{self.__class__.receipt_b}/opinions", json={
            "专家": "甲专家", "鉴定意见": "甲蹭接续回执"})
        assert resp.json()["ok"] is False

    def test_06_b_confirms_and_catalog_can_submit(self):
        catalog_id = self.__class__.catalog_id
        receipt_b = self.__class__.receipt_b
        client.post(f"{API}/receipts/{receipt_b}/opinions", json={
            "专家": "乙专家", "鉴定意见": "乙独立鉴定：绍兴二年刻本可信"})
        resp = client.post(f"{API}/receipts/{receipt_b}/confirm", json={
            "专家": "乙专家", "鉴定意见": "乙独立鉴定：绍兴二年刻本可信",
            "原鉴定依据": "刻工题名、避讳字、纸纹纤维比对"})
        assert resp.json()["ok"] is True
        # 接续完成后该轮不再待接续
        rounds = client.get(f"{API}/catalogs/{catalog_id}/rounds").json()
        assert rounds["轮次"][0]["待接续"] is False
        assert rounds["轮次"][0]["最终确认意见"]["审核专家"] == "乙专家"
        # 编目员依据最终确认意见提交编目条目，快照固化乙的意见
        resp = client.post(f"/api/catalog/{catalog_id}/actions",
                           json={"action": "提交编目条目"})
        data = resp.json()
        assert data["ok"] is True
        assert data["entry"]["status"] == "已确认"
        basis = data["entry"]["审核依据"]
        assert basis["审核专家"] == "乙专家"
        assert basis["原鉴定依据"] == "刻工题名、避讳字、纸纹纤维比对"
        assert basis["回执编号"] == receipt_b

    def test_07_a_opinion_never_reassigned_to_b(self):
        """重新指派专家不能把甲的意见改登记成乙的意见。"""
        old = client.get(f"{API}/receipts/{self.__class__.receipt_a}").json()
        assert old["意见链"][0]["审核专家"] == "甲专家"
        assert old["意见链"][0]["意见状态"] == "已受理"
        assert old["意见链"][0]["鉴定意见"] == "原意见：南宋绍兴刻本"
        new = client.get(f"{API}/receipts/{self.__class__.receipt_b}").json()
        experts = {op["审核专家"] for op in new["意见链"]}
        assert experts == {"乙专家"}


class TestFinalOpinionRules:
    """同一轮唯一最终意见、幂等与撤回限制。"""

    def test_only_one_final_opinion_per_round(self):
        catalog_id = new_catalog("BK-0003")
        # 同一条目两个不同领域的委托，属同一轮
        r1 = make_delegation(catalog_id, "BK-0003", "版本年代", "甲专家")
        r2 = make_delegation(catalog_id, "BK-0003", "主题分类", "乙专家")
        receipt1, receipt2 = r1.json()["entry"]["回执编号"], r2.json()["entry"]["回执编号"]
        for receipt, expert, basis in [
            (receipt1, "甲专家", "版本依据"),
            (receipt2, "乙专家", "分类依据"),
        ]:
            client.post(f"{API}/receipts/{receipt}/opinions",
                        json={"专家": expert, "鉴定意见": f"{expert}意见"})
        first = client.post(f"{API}/receipts/{receipt1}/confirm", json={
            "专家": "甲专家", "鉴定意见": "甲意见", "原鉴定依据": "版本依据"})
        assert first.json()["ok"] is True
        second = client.post(f"{API}/receipts/{receipt2}/confirm", json={
            "专家": "乙专家", "鉴定意见": "乙意见", "原鉴定依据": "分类依据"})
        assert second.json()["ok"] is False
        assert "同一轮审核只允许一个最终确认意见" in second.json()["message"]

    def test_duplicate_opinion_request_returns_original_receipt(self):
        catalog_id = new_catalog("BK-0003")
        request_key = uniq("OPREQ")
        receipt_no = make_delegation(catalog_id, "BK-0003", uniq("题跋"),
                                     "甲专家").json()["entry"]["回执编号"]
        payload = {"专家": "甲专家", "鉴定意见": "同一审核请求", "请求标识": request_key}
        client.post(f"{API}/receipts/{receipt_no}/opinions", json=payload)
        again = client.post(f"{API}/receipts/{receipt_no}/opinions", json=payload)
        data = again.json()
        assert data["ok"] is True
        assert "原审核回执" in data["message"]
        assert len(data["entry"]["意见链"]) == 1

    def test_confirm_requires_basis_and_prior_acceptance(self):
        catalog_id = new_catalog("BK-0004")
        receipt_no = make_delegation(catalog_id, "BK-0004", uniq("纸张"),
                                     "甲专家").json()["entry"]["回执编号"]
        # 未先受理不能确认
        resp = client.post(f"{API}/receipts/{receipt_no}/confirm", json={
            "专家": "甲专家", "鉴定意见": "x", "原鉴定依据": "y"})
        assert resp.json()["ok"] is False
        client.post(f"{API}/receipts/{receipt_no}/opinions",
                    json={"专家": "甲专家", "鉴定意见": "x"})
        # 缺原鉴定依据不能确认
        resp = client.post(f"{API}/receipts/{receipt_no}/confirm", json={
            "专家": "甲专家", "鉴定意见": "x"})
        assert resp.json()["ok"] is False
        assert "原鉴定依据" in resp.json()["message"]

    def test_finalized_delegation_cannot_withdraw(self):
        catalog_id = new_catalog("BK-0004")
        receipt_no = make_delegation(catalog_id, "BK-0004", uniq("刊刻"),
                                     "甲专家").json()["entry"]["回执编号"]
        client.post(f"{API}/receipts/{receipt_no}/opinions",
                    json={"专家": "甲专家", "鉴定意见": "意见"})
        client.post(f"{API}/receipts/{receipt_no}/confirm", json={
            "专家": "甲专家", "鉴定意见": "意见", "原鉴定依据": "依据"})
        resp = client.post(f"{API}/receipts/{receipt_no}/withdraw",
                           json={"办理人": "刘编辑"})
        assert resp.json()["ok"] is False
        assert "不可撤回" in resp.json()["message"]

    def test_withdraw_without_opinion_is_clean(self):
        catalog_id = new_catalog("BK-0004")
        receipt_no = make_delegation(catalog_id, "BK-0004", uniq("墨色"),
                                     "甲专家").json()["entry"]["回执编号"]
        resp = client.post(f"{API}/receipts/{receipt_no}/withdraw",
                           json={"办理人": "刘编辑"})
        data = resp.json()
        assert data["ok"] is True
        assert data["entry"]["冲突标记"] is False


class TestCatalogGate:
    """编目提交闸门与通用接口限制。"""

    def test_catalog_submit_requires_final_opinion(self):
        catalog_id = new_catalog("BK-0002")
        resp = client.post(f"/api/catalog/{catalog_id}/actions",
                           json={"action": "提交编目条目"})
        assert resp.json()["ok"] is False
        assert "最终确认" in resp.json()["message"]

    def test_generic_resource_endpoint_rejects_delegation_create(self):
        resp = client.post("/api/review_delegation", json={"values": {"x": 1}})
        assert resp.json()["ok"] is False
        assert "专用接口" in resp.json()["message"]
