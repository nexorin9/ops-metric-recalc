"""UI 测试的构造数据：统一带 TEST- 前缀，绝不冒充院内真实数据。

反拟真纪律（CLAUDE.md）：测试里出现的会议号、指标码、数值都必须是明显的人工构造值，
不让截图读者误以为是一份真实经营分析清单。
"""

from __future__ import annotations

from ops_metric_recalc.ui.discrepancy_entry import DiscrepancyEntry


def make_entry(
    index: int = 1,
    *,
    attribution: str = "口径差",
    signed: bool = True,
    checked: bool = False,
    status: str = "待复核",
    with_anchor: bool = True,
) -> DiscrepancyEntry:
    """造一条测试差异条目。"""
    return DiscrepancyEntry(
        item_id=f"TEST-ITEM-{index:03d}",
        indicator_code=f"TEST-KPI-{index:03d}",
        indicator_name=f"测试指标{index:02d}",
        meeting_value=float(index) * 10,
        system_value=float(index) * 11,
        recalc_value=float(index) * 10,
        difference=-float(index),
        attribution=attribution,
        caliber_code="R1",
        evidence_start_ms=60_000 + index * 1000 if with_anchor else None,
        evidence_quote=f"测试原话第{index}句" if with_anchor else "",
        confidence=0.9,
        origin="测试构造",
        status=status,
        speaker=f"测试说话人{index % 2}",
        segment_text=f"（测试片段开头）测试原话第{index}句（测试片段结尾）" if with_anchor else "",
        text_range=None,
        signed=signed,
        checked=checked,
    )


def make_entries(count: int, **kwargs) -> list[DiscrepancyEntry]:
    return [make_entry(i + 1, **kwargs) for i in range(count)]
