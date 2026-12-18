"""T10 · 归因四分类 + 理由码 + 判定顺序。"""

from ops_metric_recalc.caliber.attribute import ATTRIBUTIONS, attribute
from ops_metric_recalc.caliber.recalc import load_calibers
from ops_metric_recalc.cli import DEFAULT_CALIBERS
from ops_metric_recalc.indicator_table import IndicatorFact

CALIBERS = load_calibers(DEFAULT_CALIBERS).specs


def _fact(**kw) -> IndicatorFact:
    base = dict(
        indicator_code="BED_OCC", period="2026-10", value=80.1, unit="%",
        caliber_code="ALL", caliber_version=2, source_ref="http:ops",
        components={"used_bed_days_all": 801.0, "used_bed_days_hosp": 785.0, "bed_days": 1000.0},
    )
    base.update(kw)
    return IndicatorFact(**base)


def test_four_attributions_declared() -> None:
    assert set(ATTRIBUTIONS) == {"一致", "口径差", "数据差", "不可判定"}


def test_consistent() -> None:
    r = attribute(indicator_code="BED_OCC", spoken_value=78.5, spoken_caliber="HOSP",
                  system_value=78.5, system_caliber="HOSP", fact=_fact(caliber_code="HOSP", value=78.5),
                  calibers=CALIBERS)
    assert r.attribution == "一致" and r.reason_code == "MATCH"


def test_caliber_mismatch() -> None:
    r = attribute(indicator_code="BED_OCC", spoken_value=78.5, spoken_caliber="HOSP",
                  system_value=80.1, system_caliber="ALL", fact=_fact(), calibers=CALIBERS)
    assert r.attribution == "口径差" and r.reason_code == "CALIBER_MISMATCH"
    assert r.detail  # 带具体 caliber_code


def test_data_mismatch() -> None:
    # 系统值与其自身成分对不上
    fact = _fact(caliber_code="ALL", value=90.0)
    r = attribute(indicator_code="BED_OCC", spoken_value=78.5, spoken_caliber="HOSP",
                  system_value=90.0, system_caliber="ALL", fact=fact, calibers=CALIBERS)
    assert r.attribution == "数据差"


def test_unknown_caliber_is_undecidable() -> None:
    r = attribute(indicator_code="BED_OCC", spoken_value=78.5, spoken_caliber="UNKNOWN",
                  system_value=78.5, system_caliber="HOSP", fact=_fact(), calibers=CALIBERS)
    assert r.attribution == "不可判定" and r.reason_code == "CALIBER_UNKNOWN"


def test_no_authoritative_record() -> None:
    r = attribute(indicator_code="BED_OCC", spoken_value=78.5, spoken_caliber="HOSP",
                  system_value=None, system_caliber="", fact=None, calibers=CALIBERS)
    assert r.attribution == "不可判定" and r.reason_code == "NO_AUTHORITATIVE_RECORD"
