"""T5 · 金标准夹具：数量、负样本比例、分布、冻结校验、隔离。"""

import json
from pathlib import Path

import pytest

from ops_metric_recalc.eval.fixtures import (
    CASES_FILE, FROZEN_FILE, GOLD_DIR, NEGATIVE_KINDS, build_cases,
    freeze, load_cases, materialize, stats, verify_frozen,
)


def test_gold_has_60_cases_and_32_negative() -> None:
    cases = load_cases()
    s = stats(cases)
    assert s["total"] >= 60
    assert s["negative"] >= 32
    assert s["negative"] / s["total"] >= 0.5


def test_six_negative_kinds_covered() -> None:
    s = stats()
    for kind in NEGATIVE_KINDS:
        assert s[kind] >= 1, f"负样本类别缺失：{kind}"


def test_case_fields_complete() -> None:
    required = {
        "case_id", "meeting_id", "audio_span_ms", "input", "expected_verdict",
        "expected_spoken_metric", "expected_caliber_code", "expected_attribution",
        "expected_reject_reason", "basis_quote", "annotator", "annotated_at",
        "is_negative", "negative_kind",
    }
    for case in load_cases():
        data = case.__dict__
        assert required.issubset(data), f"{case.case_id} 缺字段 {required - set(data)}"


def test_frozen_detects_modified_expectation(tmp_path: Path) -> None:
    cases = build_cases()
    source = tmp_path / "cases.json"
    frozen = tmp_path / "frozen.json"
    source.write_text(json.dumps([c.__dict__ for c in cases], ensure_ascii=False), encoding="utf-8")
    freeze(source, frozen)
    assert verify_frozen(source, frozen) == []

    # 改动一条既有期望值 → 被拒
    data = json.loads(source.read_text(encoding="utf-8"))
    data[0]["expected_spoken_metric"]["value"] = 999.0
    source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert cases[0].case_id in verify_frozen(source, frozen)


def test_frozen_allows_new_case(tmp_path: Path) -> None:
    cases = build_cases()
    source = tmp_path / "cases.json"
    frozen = tmp_path / "frozen.json"
    source.write_text(json.dumps([c.__dict__ for c in cases], ensure_ascii=False), encoding="utf-8")
    freeze(source, frozen)
    data = json.loads(source.read_text(encoding="utf-8"))
    new_case = dict(data[0])
    new_case["case_id"] = "G-NEW-01"
    data.append(new_case)
    source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    assert verify_frozen(source, frozen) == []


def test_gold_and_stress_physically_separated() -> None:
    gold = Path(__file__).resolve().parent / "gold"
    stress = Path(__file__).resolve().parent / "stress"
    assert gold.is_dir() and stress.is_dir()
    assert gold.resolve() != stress.resolve()
