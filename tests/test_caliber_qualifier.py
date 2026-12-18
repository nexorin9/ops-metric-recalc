"""T17 · 口径限定语 → caliber_code 映射专项。"""

from ops_metric_recalc.nlp.caliber_qualifier import resolve_qualifier


def test_exact_match() -> None:
    r = resolve_qualifier(["住院口径"])
    assert r.decidable and r.caliber_code == "HOSP"


def test_synonym_match() -> None:
    r = resolve_qualifier(["住院部分"])
    assert r.decidable and r.caliber_code == "HOSP"


def test_unregistered_returns_undecidable_no_candidates() -> None:
    r = resolve_qualifier(["某个没登记的特殊口径"])
    assert not r.decidable
    assert r.caliber_code == ""
    assert r.reason_code == "CALIBER_UNREGISTERED"


def test_composite_qualified() -> None:
    r = resolve_qualifier(["按住院那部分算的", "不含自费"])
    assert r.decidable and r.caliber_code == "HOSP_NO_SELF_PAY"


def test_composite_unregistered_undecidable() -> None:
    r = resolve_qualifier(["全院口径", "财务确认口径"])
    assert not r.decidable and r.reason_code == "COMPOSITE_UNREGISTERED"


def test_conflict_with_extracted() -> None:
    r = resolve_qualifier(["财务确认口径"], extracted_caliber="HOSP")
    assert r.decidable and r.conflict
    assert r.reason_code == "CALIBER_CONFLICT"
