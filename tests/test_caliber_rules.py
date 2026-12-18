"""T4 · R1–R7 可执行规则表。"""

import pytest

from ops_metric_recalc.caliber.rules import (
    Decidability, MODEL_ASSISTED_TASKS, RULES, UNDECIDABLE_CASES,
    experience_rules, has_basis, rule_by_code,
)


def test_seven_rules_registered() -> None:
    assert [r.code for r in RULES] == [f"R{i}" for i in range(1, 8)]


def test_every_rule_has_basis_and_operator() -> None:
    for rule in RULES:
        assert rule.operator, f"{rule.code} 缺判定算子"
        assert rule.basis_file and rule.basis_doc, f"{rule.code} 缺依据"


def test_r7_is_experience_and_in_pending_list() -> None:
    r7 = rule_by_code("R7")
    assert r7.decidability is Decidability.EXPERIENCE
    assert not has_basis(r7)
    assert [r.code for r in experience_rules()] == ["R7"]
    assert "待确认" in r7.note


def test_hard_rules_have_official_basis() -> None:
    for rule in RULES:
        if rule.code == "R7":
            continue
        assert has_basis(rule)
        assert rule.decidability is Decidability.DETERMINISTIC


def test_unknown_rule_raises() -> None:
    with pytest.raises(KeyError):
        rule_by_code("R99")


def test_model_assisted_and_undecidable_enumerated() -> None:
    assert len(MODEL_ASSISTED_TASKS) >= 4
    assert len(UNDECIDABLE_CASES) >= 3
    assert any("前瞻性" in c for c in UNDECIDABLE_CASES)
