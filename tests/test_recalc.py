"""T20 · 复算引擎：成分取数 → 公式求值 → 缺成分即拒算。"""

from ops_metric_recalc.caliber.recalc import (
    CaliberSpec, RecalcResult, recalculate,
)
from ops_metric_recalc.indicator_table import IndicatorFact


def _fact(components: dict) -> IndicatorFact:
    return IndicatorFact(
        indicator_code="BED_OCC", period="2026-10", value=0, unit="%",
        caliber_code="HOSP", caliber_version=3, source_ref="test", components=components,
    )


def _spec(**kw) -> CaliberSpec:
    base = dict(
        indicator_code="BED_OCC", caliber_code="HOSP", caliber_version=3,
        formula="used_bed_days_hosp / bed_days * 100",
        components=("used_bed_days_hosp", "bed_days"), unit="%",
    )
    base.update(kw)
    return CaliberSpec(**base)


def test_components_complete() -> None:
    r = recalculate(_spec(), _fact({"used_bed_days_hosp": 785.0, "bed_days": 1000.0}))
    assert r.ok and r.value == 78.5
    assert r.snapshot == {"used_bed_days_hosp": 785.0, "bed_days": 1000.0}


def test_missing_component_rejects() -> None:
    r = recalculate(_spec(), _fact({"used_bed_days_hosp": 785.0}))
    assert not r.ok
    assert r.reason_code == "COMPONENT_MISSING"
    assert r.value is None  # 不猜、不取默认


def test_unknown_formula_rejects() -> None:
    r = recalculate(_spec(formula="a & b", components=("a", "b")),
                    _fact({"a": 1.0, "b": 2.0}))
    assert not r.ok and r.reason_code == "FORMULA_NOT_EVALUABLE"


def test_caliber_version_recorded() -> None:
    r = recalculate(_spec(), _fact({"used_bed_days_hosp": 785.0, "bed_days": 1000.0}))
    assert r.used_caliber == ("BED_OCC", "HOSP", 3)


def test_recalc_result_ok_property() -> None:
    assert RecalcResult(value=0.0).ok  # 0 也是有效值，不是 None
    assert not RecalcResult().ok
