"""T11/T27-T32 · 写回状态机：客户端、白名单、并发、幂等、回执、前置、回滚、督办。"""

import json
from pathlib import Path

import pytest

from ops_metric_recalc.caliber.recalc import CaliberSpec
from ops_metric_recalc.writeback.client import (
    PAYLOAD_WHITELIST, WritebackError, WritebackRequest, WritebackResponse,
    WritebackClient, validate_payload,
)
from ops_metric_recalc.writeback.conflict import handle_412, resubmit_version
from ops_metric_recalc.writeback.idempotency import IdempotencyStore, idempotency_key
from ops_metric_recalc.writeback.oa import OAClient, OAResponse, OATask
from ops_metric_recalc.writeback.precheck import precheck
from ops_metric_recalc.writeback.receipts import Receipt, ReceiptLedger
from ops_metric_recalc.writeback.rollback import prepare_rollback, rollback_payload


def _spec() -> CaliberSpec:
    return CaliberSpec(
        indicator_code="BED_OCC", caliber_code="HOSP", caliber_version=3,
        formula="a/b*100", components=("a", "b"), unit="%",
        confirmed_by="运营部统计员、财务科成本会计", confirmed_at="2026-10-01",
        effective_period="2026-10",
    )


# ── T11 写回客户端 + 白名单 ──────────────────────────────────────────
def test_payload_whitelist_rejects_personnel_field() -> None:
    assert validate_payload({"indicator_code": "X", "performance": 90})
    assert validate_payload({"kpi": 5})
    assert validate_payload({"indicator_code": "X", "formula": "a/b"}) == []


def test_writeback_whitelist_rejection_zero_network() -> None:
    calls = []
    def transport(url, payload, headers):
        calls.append(url)
        return WritebackResponse(200)
    client = WritebackClient(transport)
    req = WritebackRequest("BED_OCC", {"performance": 90}, 3, "key")
    with pytest.raises(WritebackError, match="R5"):
        client.writeback(req, base_url="http://ops")
    assert calls == []  # 零网络调用


def test_writeback_success_has_headers() -> None:
    seen = {}
    def transport(url, payload, headers):
        seen.update(headers)
        return WritebackResponse(200, receipt="R-1", server_version=4)
    client = WritebackClient(transport)
    req = WritebackRequest("BED_OCC", {"indicator_code": "BED_OCC", "formula": "a/b"}, 3, "K1")
    resp = client.writeback(req, base_url="http://ops")  # token 从环境变量，替身不校验
    assert resp.receipt == "R-1"
    assert seen["If-Match"] == "3" and seen["Idempotency-Key"] == "K1"


def test_writeback_401_raises_credential_hint(monkeypatch) -> None:
    monkeypatch.setenv("OPS_API_TOKEN", "tok")
    client = WritebackClient(lambda u, p, h: WritebackResponse(401))
    req = WritebackRequest("X", {"indicator_code": "X"}, 1, "k")
    with pytest.raises(WritebackError, match="OPS_API_TOKEN"):
        client.writeback(req, base_url="http://ops")


# ── T27 乐观并发 ─────────────────────────────────────────────────────
def test_412_shows_both_sides_no_overwrite() -> None:
    view = handle_412(3, 4, "HOSP", "ALL", 78.5, 80.1)
    assert view.differs and view.server_version == 4 and view.my_version == 3
    assert resubmit_version("mine", 4, 3) == 5  # 以我的为准带新版本号
    assert resubmit_version("server", 4, 3) == 4


# ── T28 幂等 ─────────────────────────────────────────────────────────
def test_idempotency_key_deterministic() -> None:
    k1 = idempotency_key("M1", "BED_OCC", 78.5, "2026-10", "HOSP")
    k2 = idempotency_key("M1", "BED_OCC", 78.5, "2026-10", "HOSP")
    assert k1 == k2 and len(k1) == 64


def test_same_key_only_one_receipt() -> None:
    store = IdempotencyStore()
    key = idempotency_key("M1", "BED_OCC", 78.5, "2026-10", "HOSP")
    store.record(key, "R-1")
    record = store.record(key, "R-2")  # 同键重提
    assert record.first_receipt == "R-1"
    store.close()


# ── T29 回执 ─────────────────────────────────────────────────────────
def test_receipt_ledger_append_and_query(tmp_path: Path) -> None:
    ledger = ReceiptLedger(tmp_path / "r.jsonl")
    receipt = Receipt("writeback_success", "M1", "BED_OCC", 3, 4, 12000, "本月78.5%",
                      "运营部统计员", "2026-10-01", "R-1", "K1")
    ledger.append(receipt)
    assert len(ledger.all()) == 1
    assert len(ledger.query_by_anchor("M1", 12000)) == 1
    assert len(ledger.query_by_indicator("BED_OCC")) == 1


# ── T30 前置四校验 ───────────────────────────────────────────────────
def test_precheck_all_pass() -> None:
    r = precheck(human_checked=True, caliber_code="HOSP", spec=_spec(), anchor_valid=True)
    assert r.passed and r.missing == ()


def test_precheck_each_missing() -> None:
    r = precheck(human_checked=False, caliber_code="", spec=None, anchor_valid=False)
    assert set(r.missing) == {"human_check", "caliber_code", "version", "anchor"}
    assert all(r.messages)


# ── T31 回滚 ─────────────────────────────────────────────────────────
def test_rollback_version_monotonic() -> None:
    req = prepare_rollback("BED_OCC", 5, 3, {"formula": "old", "caliber_code": "HOSP"})
    assert req.next_version == 6
    payload = rollback_payload(req, "运营部统计员")
    assert payload["caliber_version"] == 6 and payload["formula"] == "old"


def test_rollback_forward_rejected() -> None:
    with pytest.raises(ValueError, match="不是回滚"):
        prepare_rollback("X", 3, 5, {})


# ── T32 督办 ─────────────────────────────────────────────────────────
def test_oa_transfer_success() -> None:
    seen = {}
    def transport(url, payload, headers):
        seen.update(payload)
        return OAResponse(200, task_id="OA-1")
    client = OAClient(transport)
    task = OATask("BED_OCC", 1.6, "口径差", "运营部", "00:12", "2026-11-01")
    resp = client.transfer(task, base_url="http://oa")
    assert resp.task_id == "OA-1"
    assert "K1" in seen or "idempotency" not in str(seen).lower()
    assert "患者" not in json.dumps(seen, ensure_ascii=False)


def test_oa_5xx_shows_not_created() -> None:
    client = OAClient(lambda u, p, h: OAResponse(503))
    task = OATask("X", 1.0, "数据差", "科室", "00:01", "2026-11-01")
    resp = client.transfer(task, base_url="http://oa")
    assert resp.task_id == "" and "未创建" in resp.error
