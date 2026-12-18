"""T8 · 否定改口 / 期间修饰叠加专项判定。"""

from ops_metric_recalc.nlp.special_rules import judge_negation, judge_period


def test_negation_takes_corrected_value() -> None:
    r = judge_negation("本月床位使用率不是78，是77.6，按住院口径")
    assert r.usable is True
    assert r.value == 77.6
    assert r.reason_code == "NEGATION_CORRECTED"


def test_negation_without_correction_unusable() -> None:
    r = judge_negation("本月医保占比不是60%")
    assert r.usable is False
    assert r.reason_code == "NEGATION_NO_CORRECTION"


def test_really_pattern_takes_value() -> None:
    r = judge_negation("本月次均费用其实是1180元")
    assert r.usable is True and r.value == 1180.0


def test_period_compare_mode() -> None:
    r = judge_period("本月平均住院日同比降了0.3天，现在是6.5天")
    assert r.period == "本月"
    assert r.compare_mode == "同比"


def test_period_cutoff_month() -> None:
    r = judge_period("截至八月医保收入占比63.1%")
    assert "截至" in r.period or r.period == "截至X月"


def test_period_unlocatable() -> None:
    r = judge_period("这个指标比上次好多了")
    assert r.usable is False
    assert r.reason_code == "PERIOD_NOT_LOCATED"
