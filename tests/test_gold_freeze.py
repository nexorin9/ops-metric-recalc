"""T54 验收：改既有期望值被拒、新增 case 通过、两目录互相引用被拒、prompt 含原话被拒。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ops_metric_recalc.eval.fixtures import GOLD_DIR, load_cases
from ops_metric_recalc.fixture_guard import (
    case_hash,
    check_isolation,
    check_prompt_leak,
    verify_frozen,
)


def test_current_gold_frozen_passes() -> None:
    assert verify_frozen(GOLD_DIR) == []


def test_modified_expected_value_detected(tmp_path: Path) -> None:
    """改一条既有 case 的期望字段，冻结校验须报出 case_id。"""
    cases = json.loads((GOLD_DIR / "cases.json").read_text(encoding="utf-8"))
    frozen = json.loads((GOLD_DIR / "frozen.json").read_text(encoding="utf-8"))
    target_id = next(iter(frozen))
    for case in cases:
        if case["case_id"] == target_id:
            case["expected_attribution"] = "被篡改的归因"
    (tmp_path / "cases.json").write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "frozen.json").write_text(json.dumps(frozen, ensure_ascii=False), encoding="utf-8")
    assert target_id in verify_frozen(tmp_path)


def test_added_case_passes(tmp_path: Path) -> None:
    """新增 case 不在快照里，不影响既有哈希。"""
    cases = json.loads((GOLD_DIR / "cases.json").read_text(encoding="utf-8"))
    frozen = json.loads((GOLD_DIR / "frozen.json").read_text(encoding="utf-8"))
    added = json.loads(json.dumps(cases[0]))
    added["case_id"] = "G-NEW-TEST"
    cases.append(added)
    (tmp_path / "cases.json").write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "frozen.json").write_text(json.dumps(frozen, ensure_ascii=False), encoding="utf-8")
    assert verify_frozen(tmp_path) == []


def test_case_hash_is_stable() -> None:
    case = load_cases()[0]
    payload = json.loads(json.dumps({
        "input": case.input,
        "expected_verdict": case.expected_verdict,
        "expected_spoken_metric": case.expected_spoken_metric,
        "expected_caliber_code": case.expected_caliber_code,
        "expected_attribution": case.expected_attribution,
        "expected_reject_reason": case.expected_reject_reason,
        "is_negative": case.is_negative,
        "negative_kind": case.negative_kind,
    }, ensure_ascii=False, default=str))
    assert case_hash(payload) == case.expected_hash()


def test_directory_isolation_detects_cross_reference(tmp_path: Path) -> None:
    gold = tmp_path / "gold"
    stress = tmp_path / "stress"
    gold.mkdir(); stress.mkdir()
    (gold / "cases.json").write_text('{"ref": "stress 压力集结果"}', encoding="utf-8")
    assert check_isolation(gold, stress)  # 报违规
    (gold / "cases.json").write_text("[]", encoding="utf-8")
    assert check_isolation(gold, stress) == []


def test_prompt_leak_detected(tmp_path: Path) -> None:
    gold = tmp_path / "gold"
    gold.mkdir()
    quote = "本月床位使用率78.5%，按住院口径"
    (gold / "cases.json").write_text(
        json.dumps([{"evidence_quote": quote}], ensure_ascii=False), encoding="utf-8"
    )
    prompt = tmp_path / "system.txt"
    prompt.write_text(f"请抽取：{quote}", encoding="utf-8")
    assert check_prompt_leak(prompt, gold) == [quote]
    prompt.write_text("请抽取口播里的指标数值", encoding="utf-8")
    assert check_prompt_leak(prompt, gold) == []
