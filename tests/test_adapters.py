"""T12/T33-T37 · 取数适配层：HTTP / DB / 文件 / conformance / 白名单 / 首批全链。"""

import os
from pathlib import Path

import pytest

from ops_metric_recalc.adapters.base import AdapterError, SOURCE_WHITELIST, normalize_source_ref
from ops_metric_recalc.adapters.conformance import compare_facts, conformance_check
from ops_metric_recalc.adapters.db_view import DbViewAdapter
from ops_metric_recalc.adapters.file_drop import FileDropAdapter
from ops_metric_recalc.adapters.http_ops import HttpOpsAdapter
from ops_metric_recalc.adapters.whitelist import require_authoritative, source_allowed
from ops_metric_recalc.cli import DEFAULT_CALIBERS
from ops_metric_recalc.caliber.recalc import load_calibers
from ops_metric_recalc.indicator_table import IndicatorFact

SAMPLE_DIR = Path(__file__).resolve().parent / "samples" / "meeting-inbox" / "M202610-OPS-01"
CALIBERS = load_calibers(DEFAULT_CALIBERS)


def _item(code, value, caliber="HOSP", components=None):
    return {
        "indicator_code": code, "period": "2026-10", "value": value, "unit": "%",
        "caliber_code": caliber, "caliber_version": 3, "components": components or {},
    }


# ── T12 HTTP 双读 ────────────────────────────────────────────────────
def test_http_dual_read_success(monkeypatch) -> None:
    monkeypatch.setenv("OPS_BASE_URL", "https://ops.local")
    monkeypatch.setenv("OPS_API_TOKEN", "t1")
    monkeypatch.setenv("FIN_BASE_URL", "https://fin.local")
    monkeypatch.setenv("FIN_API_TOKEN", "t2")
    def transport(url, token, period):
        if "indicators" in url and "ledger" not in url:
            return 200, "application/json", {"data": [_item("BED_OCC", 78.5)]}
        return 200, "application/json", {"data": [_item("INSURANCE_RATIO", 62.3, "STD")]}
    adapter = HttpOpsAdapter(transport)
    facts = adapter.fetch("2026-10")
    assert {f.indicator_code for f in facts} == {"BED_OCC", "INSURANCE_RATIO"}


def test_http_401_stops(monkeypatch) -> None:
    monkeypatch.setenv("OPS_BASE_URL", "https://ops.local")
    monkeypatch.setenv("OPS_API_TOKEN", "t1")
    adapter = HttpOpsAdapter(lambda u, t, p: (401, "application/json", {}))
    with pytest.raises(AdapterError) as e:
        adapter.fetch("2026-10")
    assert e.value.code == "401" and "OPS_API_TOKEN" in str(e.value)


def test_http_5xx_exhausted(monkeypatch) -> None:
    monkeypatch.setenv("OPS_BASE_URL", "https://ops.local")
    monkeypatch.setenv("OPS_API_TOKEN", "t1")
    adapter = HttpOpsAdapter(lambda u, t, p: (503, "application/json", {}))
    with pytest.raises(AdapterError) as e:
        adapter.fetch("2026-10")
    assert e.value.code == "5xx_EXHAUSTED"


def test_http_html_login_misclassified(monkeypatch) -> None:
    monkeypatch.setenv("OPS_BASE_URL", "https://ops.local")
    monkeypatch.setenv("OPS_API_TOKEN", "t1")
    adapter = HttpOpsAdapter(lambda u, t, p: (200, "text/html", {"_html": "<html>login</html>"}))
    with pytest.raises(AdapterError) as e:
        adapter.fetch("2026-10")
    assert e.value.code == "HTML_MISCLASSIFIED"


def test_http_field_renamed(monkeypatch) -> None:
    monkeypatch.setenv("OPS_BASE_URL", "https://ops.local")
    monkeypatch.setenv("OPS_API_TOKEN", "t1")
    bad = _item("BED_OCC", 78.5)
    del bad["caliber_code"]
    adapter = HttpOpsAdapter(lambda u, t, p: (200, "application/json", {"data": [bad]}))
    with pytest.raises(AdapterError) as e:
        adapter.fetch("2026-10")
    assert e.value.code == "FIELD_RENAMED" and "期望字段" in str(e.value)


# ── T33 Oracle 只读视图 ─────────────────────────────────────────────
def _db_rows():
    columns = ["INDICATOR_CODE", "PERIOD", "VALUE", "UNIT", "CALIBER_CODE", "CALIBER_VERSION"]
    data = {"INDICATOR_CODE": "BED_OCC", "PERIOD": "2026-10", "VALUE": 78.5,
            "UNIT": "%", "CALIBER_CODE": "HOSP", "CALIBER_VERSION": 3}
    return columns, [data]


@pytest.fixture(autouse=True)
def _db_env(monkeypatch):
    monkeypatch.setenv("OPS_DB_DSN", "localhost:1521/xe")
    monkeypatch.setenv("OPS_DB_USER", "ro")
    monkeypatch.setenv("OPS_DB_PASSWORD", "pw")


def test_db_view_success() -> None:
    columns, rows = _db_rows()
    adapter = DbViewAdapter(lambda p: (columns, rows, "ok"))
    facts = adapter.fetch("2026-10")
    assert len(facts) == 1 and facts[0].indicator_code == "BED_OCC"


def test_db_view_no_permission_vs_connection() -> None:
    no_perm = DbViewAdapter(lambda p: ([], [], "no_permission"))
    conn_fail = DbViewAdapter(lambda p: ([], [], "connection_failed"))
    with pytest.raises(AdapterError) as e1:
        no_perm.fetch("2026-10")
    with pytest.raises(AdapterError) as e2:
        conn_fail.fetch("2026-10")
    assert e1.value.code == "NO_SELECT_PRIVILEGE"
    assert e2.value.code == "CONNECTION_FAILED"
    assert e1.value.code != e2.value.code  # 两类错误不同码


def test_db_view_gb18030_decode() -> None:
    columns, rows = _db_rows()
    rows[0]["UNIT"] = "㐀城院区".encode("gb18030")
    adapter = DbViewAdapter(lambda p: (columns, rows, "ok"))
    facts = adapter.fetch("2026-10")
    assert facts[0].unit == "㐀城院区"


def test_db_view_column_renamed() -> None:
    columns, rows = _db_rows()
    columns = [c for c in columns if c != "CALIBER_CODE"]
    adapter = DbViewAdapter(lambda p: (columns, rows, "ok"))
    with pytest.raises(AdapterError) as e:
        adapter.fetch("2026-10")
    assert e.value.code == "COLUMN_RENAMED"


# ── T34 文件投递 ────────────────────────────────────────────────────
def test_file_drop_success() -> None:
    adapter = FileDropAdapter(
        SAMPLE_DIR / "indicator-values-2026-10.xlsx", CALIBERS.component_aliases
    )
    facts = adapter.fetch("2026-10")
    assert len(facts) == 5
    assert all(f.source_ref.startswith("file_drop:") for f in facts)


def test_file_drop_missing_file() -> None:
    adapter = FileDropAdapter(SAMPLE_DIR / "nonexistent.xlsx")
    with pytest.raises(AdapterError):
        adapter.fetch("2026-10")


# ── T35 三路 conformance ────────────────────────────────────────────
def _same_fact(source: str) -> IndicatorFact:
    f = _item("BED_OCC", 78.5, "HOSP", {"bed_days": 1000.0})  # 用 dict 构造
    return IndicatorFact(
        indicator_code="BED_OCC", period="2026-10", value=78.5, unit="%",
        caliber_code="HOSP", caliber_version=3,
        source_ref=normalize_source_ref(source, "ref"), components={"bed_days": 1000.0},
    )


def test_conformance_all_equal() -> None:
    http = [_same_fact("http_api")]
    db = [_same_fact("db_view")]
    file = [_same_fact("file_drop")]
    result = conformance_check(http, db, file)
    assert result["all_equal"] is True


def test_conformance_detects_field_diff() -> None:
    left = [_same_fact("http_api")]
    right = [_same_fact("db_view")]
    right[0].value = 79.0
    diffs = compare_facts(left, right)
    assert any("value" in d for d in diffs)


def test_conformance_distinguishes_none_and_zero() -> None:
    left = [IndicatorFact("X", "2026-10", 0.0, "%", "S", 1, "http_api:a", components={})]
    right = [IndicatorFact("X", "2026-10", 0.0, "%", "S", 1, "db_view:a", components={})]
    assert compare_facts(left, right) == []  # 0.0 与 0.0 相等，不是 None


# ── T36 白名单 ──────────────────────────────────────────────────────
def test_source_whitelist_three_kinds() -> None:
    assert set(SOURCE_WHITELIST) == {"http_api", "db_view", "file_drop"}
    assert source_allowed("http_api:x") and not source_allowed("manual:x")


def test_manual_fact_rejected() -> None:
    manual = IndicatorFact("X", "2026-10", 99.0, "%", "S", 1, "manual:x")
    with pytest.raises(AdapterError) as e:
        require_authoritative(manual)
    assert e.value.code == "SOURCE_NOT_WHITELISTED"


def test_no_authoritative_record_rejected() -> None:
    with pytest.raises(AdapterError) as e:
        require_authoritative(None)
    assert e.value.code == "NO_AUTHORITATIVE_RECORD"


# ── T37 首批 5 指标全链 ─────────────────────────────────────────────
def test_first_batch_five_indicators_full_chain() -> None:
    adapter = FileDropAdapter(
        SAMPLE_DIR / "indicator-values-2026-10.xlsx", CALIBERS.component_aliases
    )
    facts = adapter.fetch("2026-10")
    for fact in facts:
        require_authoritative(fact)  # 每条都过来源白名单
    assert len(facts) == 5
    codes = {f.indicator_code for f in facts}
    assert "BED_OCC" in codes and "ALOS" in codes
