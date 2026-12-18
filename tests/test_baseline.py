"""T19 · 确定性基线抽取器（降级产出）。"""

from ops_metric_recalc.alias_table import AliasEntry
from ops_metric_recalc.nlp.baseline import extract_baseline
from ops_metric_recalc.transcript import TranscriptSegment


def _alias() -> list[AliasEntry]:
    return [
        AliasEntry("床位使用率", "BED_OCC", "床位使用率", "HOSP", "%"),
        AliasEntry("医保收入占比", "INSURANCE_RATIO", "医保收入占比", "STD", "%"),
    ]


def _seg(text: str) -> TranscriptSegment:
    return TranscriptSegment(start=0, end=10000, text=text)


def test_three_conditions_met_produces_quad() -> None:
    outcome = extract_baseline([_seg("本月床位使用率78.5%")], _alias())
    assert len(outcome.quads) == 1
    q = outcome.quads[0]
    assert q.indicator_code == "BED_OCC" and q.value == 78.5
    assert q.origin == "规则基线"


def test_missing_period_goes_to_pending() -> None:
    outcome = extract_baseline([_seg("床位使用率78.5%")], _alias())
    assert outcome.quads == []
    assert outcome.pending_queue[0]["reason_code"] == "BASELINE_INCOMPLETE"


def test_missing_number_goes_to_pending() -> None:
    outcome = extract_baseline([_seg("本月床位使用率稳步回升")], _alias())
    assert outcome.quads == []
    assert len(outcome.pending_queue) == 1


def test_negation_without_correction_not_extracted() -> None:
    outcome = extract_baseline([_seg("本月床位使用率不是78%")], _alias())
    assert outcome.quads == []
    assert any("否定" in p["reason"] for p in outcome.pending_queue)


def test_alias_not_matched_queued() -> None:
    outcome = extract_baseline([_seg("本月说了些别的指标")], _alias())
    assert outcome.quads == []
    assert outcome.pending_queue[0]["reason_code"] == "ALIAS_NOT_MATCHED"


def test_anchor_within_segment_window() -> None:
    outcome = extract_baseline([_seg("本月床位使用率78.5%")], _alias())
    q = outcome.quads[0]
    assert 0 <= q.evidence_start_ms <= q.evidence_end_ms <= 10000
