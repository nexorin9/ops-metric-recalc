"""T7 · 语义抽取器 + 越界锚点拒收。"""

import pytest

from ops_metric_recalc.nlp.gateway import GatewayConfig, ModelGateway
from ops_metric_recalc.nlp.schema import QUAD_SCHEMA
from ops_metric_recalc.nlp.semantic import ExtractionOutcome, anchor_valid, semantic_extract
from ops_metric_recalc.transcript import TranscriptSegment


def _gw_with(items_response: dict) -> ModelGateway:
    def transport(payload):
        import json
        return {
            "choices": [{"message": {"content": json.dumps(items_response, ensure_ascii=False)}}],
            "usage": {},
        }
    return ModelGateway(GatewayConfig(base_url="http://x", api_key="k", model="m"), transport=transport)


def _seg() -> TranscriptSegment:
    return TranscriptSegment(start=10000, end=20000, text="本月床位使用率78.5%，按住院口径")


def test_anchor_valid_accepts_in_window_quote() -> None:
    item = {"evidence_start_ms": 12000, "evidence_end_ms": 15000, "evidence_quote": "床位使用率78.5%"}
    ok, reason = anchor_valid(item, _seg())
    assert ok and reason == ""


def test_anchor_rejects_out_of_window_timestamp() -> None:
    item = {"evidence_start_ms": 99999, "evidence_end_ms": 100000, "evidence_quote": "床位使用率"}
    ok, reason = anchor_valid(item, _seg())
    assert not ok and "越出" in reason


def test_anchor_rejects_non_substring_quote() -> None:
    item = {"evidence_start_ms": 12000, "evidence_end_ms": 15000, "evidence_quote": "这句不在原文里"}
    ok, reason = anchor_valid(item, _seg())
    assert not ok and "子串" in reason


def test_out_of_bounds_item_dropped_not_rewritten() -> None:
    # 结构完整、仅时间戳越界：schema 放行后由语义层拒收
    bad = {
        "indicator_code": "BED_OCC", "value": 78.5, "unit": "%", "period": "本月",
        "caliber_code": "HOSP", "evidence_quote": "床位使用率",
        "evidence_start_ms": 50000, "evidence_end_ms": 60000, "confidence": 0.9,
    }
    gw = _gw_with({"items": [bad]})
    outcome = semantic_extract(gw, [_seg()], meeting_id="M1")
    assert outcome.quads == []
    assert outcome.failed_count == 1
    assert "越出" in outcome.rejected[0]["reason"]


def test_valid_item_extracted_with_pending_status() -> None:
    good = {
        "indicator_code": "BED_OCC", "value": 78.5, "unit": "%", "period": "本月",
        "caliber_code": "HOSP", "evidence_quote": "床位使用率78.5%",
        "evidence_start_ms": 12000, "evidence_end_ms": 15000, "confidence": 0.92,
    }
    gw = _gw_with({"items": [good]})
    outcome = semantic_extract(gw, [_seg()])
    assert len(outcome.quads) == 1
    q = outcome.quads[0]
    assert q.value == 78.5
    assert q.status == "待复核"
    assert q.evidence_start_ms == 12000  # 未被改写


def test_single_bad_item_does_not_abort_batch() -> None:
    good = {
        "indicator_code": "ALOS", "value": 6.8, "unit": "天", "period": "本月",
        "evidence_quote": "床位使用率78.5%", "evidence_start_ms": 12000,
        "evidence_end_ms": 15000, "confidence": 0.9,
    }
    bad = {
        "indicator_code": "BED_OCC", "value": 78.5, "unit": "%", "period": "本月",
        "caliber_code": "HOSP", "evidence_quote": "床位使用率",
        "evidence_start_ms": 99999, "evidence_end_ms": 100000, "confidence": 0.9,
    }
    gw = _gw_with({"items": [bad, good]})
    outcome = semantic_extract(gw, [_seg()])
    assert len(outcome.quads) == 1
    assert outcome.failed_count == 1
    assert outcome.extraction_failed is False  # 有成功条目就不算整批失败


def test_call_failure_marks_extraction_failed() -> None:
    def boom(payload):
        raise RuntimeError("端点不可达")
    gw = ModelGateway(GatewayConfig(base_url="http://x", api_key="k", model="m"), transport=boom)
    outcome = semantic_extract(gw, [_seg()])
    assert outcome.extraction_failed is True
    assert outcome.failed_count == 1
