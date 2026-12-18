"""T25 逐规则混淆矩阵 · T26 门槛总报告 · T21 算术对拍。"""

import json
from pathlib import Path

from ops_metric_recalc.eval.gate import (
    THRESHOLDS, evaluate_gate, run_full_gate, write_report,
)
from ops_metric_recalc.eval.matrix import RULES, compute_matrix, matrix_to_dict
from ops_metric_recalc.eval.fixtures import load_cases
from ops_metric_recalc.eval.recalc_baseline import (
    build_baseline, compare, write_report as write_recalc_report,
)


# ── T25 矩阵 ──────────────────────────────────────────────────────────
def test_per_rule_matrix_has_all_rules() -> None:
    matrix = compute_matrix(load_cases())
    assert set(matrix.per_rule) == set(RULES)
    assert matrix.overall.tp > 0


def test_matrix_json_and_dict_consistent() -> None:
    matrix = compute_matrix(load_cases())
    data = matrix_to_dict(matrix)
    assert data["overall"]["precision"] == round(matrix.overall.precision, 4)
    assert set(data["per_rule"]) == set(RULES)


# ── T26 门槛 ──────────────────────────────────────────────────────────
def test_gate_thresholds_hardcoded() -> None:
    assert THRESHOLDS == {"precision": 0.90, "recall": 0.85, "rejection_recall": 0.75}


def test_full_gate_passes() -> None:
    matrix, gate = run_full_gate()
    assert gate.precision >= 0.90
    assert gate.recall >= 0.85
    assert gate.rejection_recall >= 0.75
    assert gate.passed is True


def test_report_files_consistent(tmp_path: Path) -> None:
    matrix, gate = run_full_gate()
    json_path, md_path = write_report(matrix, gate, tmp_path)
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["gate"]["precision"] == gate.precision
    text = md_path.read_text(encoding="utf-8")
    assert str(gate.precision) in text and str(gate.recall) in text
    assert str(gate.rejection_recall) in text


# ── T21 算术对拍 ─────────────────────────────────────────────────────
def test_baseline_at_least_30_and_rate() -> None:
    cases = build_baseline()
    assert len(cases) >= 30
    result = compare(cases)
    assert result["rate"] >= 0.95
    assert result["inconsistent"] == []


def test_recalc_report_written(tmp_path: Path) -> None:
    result = compare(build_baseline())
    path = write_recalc_report(result, tmp_path)
    assert "一致率" in path.read_text(encoding="utf-8")
