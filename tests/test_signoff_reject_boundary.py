"""T22 签认 · T23 拒判 · T24 边界用例集。"""

import pytest

from ops_metric_recalc.caliber.boundary import (
    BOUNDARY_CASES, case_by_id, tolerance_for_absolute_compare,
)
from ops_metric_recalc.caliber.recalc import CaliberSpec
from ops_metric_recalc.caliber.reject import (
    REJECT_REASONS, judge_reject, reason_distribution,
)
from ops_metric_recalc.caliber.signoff import (
    assert_version_monotonic, check_signoff, writable,
)


# ── T22 签认 ──────────────────────────────────────────────────────────
def _spec(confirmed_by: str, at: str = "2026-10-01") -> CaliberSpec:
    return CaliberSpec(
        indicator_code="BED_OCC", caliber_code="HOSP", caliber_version=3,
        formula="a / b * 100", components=("a", "b"), unit="%",
        confirmed_by=confirmed_by, confirmed_at=at, effective_period="2026-10",
    )


def test_dual_signoff_passes() -> None:
    spec = _spec("运营部统计员、财务科成本会计")
    assert writable(spec)
    assert check_signoff(spec).signed


def test_missing_signoff_blocks_writeback() -> None:
    spec = _spec("运营部统计员")
    status = check_signoff(spec)
    assert not status.signed
    assert "财务" in status.reason
    assert not writable(spec)


def test_version_monotonic() -> None:
    assert_version_monotonic(3, 4)
    with pytest.raises(ValueError, match="版本回退"):
        assert_version_monotonic(3, 3)


# ── T23 拒判 ──────────────────────────────────────────────────────────
def test_four_reject_reasons() -> None:
    assert set(REJECT_REASONS) == {
        "CALIBER_MISSING", "COMPONENT_UNAVAILABLE", "PERIOD_UNLOCATABLE", "FORWARD_LOOKING"
    }


def test_forward_looking_rejected() -> None:
    v = judge_reject("预计下季度床位使用率能到八成")
    assert v.rejected and v.reason_code == "FORWARD_LOOKING"


def test_caliber_missing_rejected() -> None:
    v = judge_reject("本月床位使用率78.5%", caliber_registered=False)
    assert v.rejected and v.reason_code == "CALIBER_MISSING"


def test_component_unavailable_rejected() -> None:
    v = judge_reject("本月床位使用率78.5%", components_available=False)
    assert v.rejected and v.reason_code == "COMPONENT_UNAVAILABLE"


def test_no_reject_for_clean_case() -> None:
    v = judge_reject("本月床位使用率78.5%")
    assert not v.rejected


def test_reason_distribution() -> None:
    verdicts = [
        judge_reject("预计明年达标"),
        judge_reject("本月指标", caliber_registered=False),
        judge_reject("本月指标"),
    ]
    dist = reason_distribution(verdicts)
    assert dist["FORWARD_LOOKING"] == 1 and dist["CALIBER_MISSING"] == 1


# ── T24 边界用例 ─────────────────────────────────────────────────────
def test_boundary_cases_at_least_12() -> None:
    assert len(BOUNDARY_CASES) >= 12
    assert all(c.expected_reason_code for c in BOUNDARY_CASES)


def test_negative_and_zero_use_absolute_compare() -> None:
    assert tolerance_for_absolute_compare(-1.201, -1.2)  # 差 0.001 在容差内
    assert not tolerance_for_absolute_compare(-1.2, -1.1)  # 差 0.1 超出容差
    assert tolerance_for_absolute_compare(0.0, 0.0)


def test_case_by_id_unknown_raises() -> None:
    with pytest.raises(KeyError):
        case_by_id("NOPE")
