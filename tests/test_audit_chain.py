"""T52 验收：留痕字段齐全、反查命中、只追加、跨场会排序。"""

from __future__ import annotations

from pathlib import Path

from ops_metric_recalc.audit_chain import AuditChain, RecalcTrace


def test_append_and_query_by_anchor(tmp_path: Path) -> None:
    chain = AuditChain(tmp_path / "audit")
    chain.append_recalc(RecalcTrace(
        meeting_id="TEST-M1", indicator_code="TEST-KPI-01", start_ms=10000,
        component_snapshot={"total_cost": 100}, caliber_version_before=1,
        caliber_version_after=2, evidence_quote="测试原话", evidence_start_ms=10000,
        confidence=0.9, origin="规则基线",
    ))
    chain.append_recalc(RecalcTrace(
        meeting_id="TEST-M1", indicator_code="TEST-KPI-02", start_ms=20000,
    ))
    hits = chain.query_by_anchor("TEST-M1", 10000)
    assert len(hits) == 1
    assert hits[0]["indicator_code"] == "TEST-KPI-01"
    assert hits[0]["component_snapshot"] == {"total_cost": 100}
    assert chain.query_by_anchor("TEST-M1", 99999) == []


def test_full_chain_from_recalc_to_receipt(tmp_path: Path) -> None:
    chain = AuditChain(tmp_path / "audit")
    chain.append_recalc(RecalcTrace(meeting_id="TEST-M", indicator_code="TEST-K", start_ms=10))
    chain.append_receipt({"meeting_id": "TEST-M", "start_ms": 10, "receipt_id": "R1"})
    full = chain.query_full_chain("TEST-M", 10)
    assert len(full["recalc"]) == 1 and len(full["receipts"]) == 1


def test_append_only(tmp_path: Path) -> None:
    chain = AuditChain(tmp_path / "audit")
    chain.append_recalc(RecalcTrace(meeting_id="TEST-M", indicator_code="TEST-K", start_ms=1))
    before = chain.recalc_path.read_text(encoding="utf-8")
    chain.append_recalc(RecalcTrace(meeting_id="TEST-M", indicator_code="TEST-K", start_ms=2))
    after = chain.recalc_path.read_text(encoding="utf-8")
    assert after.startswith(before)  # 只在末尾追加


def test_caliber_history_sorted_across_meetings(tmp_path: Path) -> None:
    chain = AuditChain(tmp_path / "audit")
    for ts in ("2026-01-03T00:00:00+00:00", "2026-01-01T00:00:00+00:00",
               "2026-01-02T00:00:00+00:00"):
        trace = RecalcTrace(meeting_id="TEST-M", indicator_code="TEST-K", start_ms=0, ts=ts)
        chain.append_recalc(trace)
    history = chain.caliber_history("TEST-K")
    stamps = [row["ts"] for row in history]
    assert stamps == sorted(stamps)
