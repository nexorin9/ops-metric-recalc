"""混淆矩阵总报告 + 门槛判定（precision ≥ 0.90 / recall ≥ 0.85 / 拒判率 ≥ 0.75）。

门槛写死：达不到就改判据不改门槛，并把差距与误判清单记进留痕。
判定内核任务必须产出三个数字。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .fixtures import load_cases
from .matrix import FullMatrix, compute_matrix, matrix_to_dict

THRESHOLDS = {"precision": 0.90, "recall": 0.85, "rejection_recall": 0.75}


@dataclass(frozen=True)
class GateResult:
    passed: bool
    precision: float
    recall: float
    rejection_recall: float
    gaps: dict[str, float]


def evaluate_gate(matrix: FullMatrix) -> GateResult:
    """按写死的门槛判定；返回三数 + 差距（正数=达标余量，负数=缺口）。"""
    p = matrix.overall.precision
    r = matrix.overall.recall
    rr = matrix.rejection_recall
    gaps = {
        "precision": round(p - THRESHOLDS["precision"], 4),
        "recall": round(r - THRESHOLDS["recall"], 4),
        "rejection_recall": round(rr - THRESHOLDS["rejection_recall"], 4),
    }
    passed = all(g >= 0 for g in gaps.values())
    return GateResult(passed, round(p, 4), round(r, 4), round(rr, 4), gaps)


def write_report(matrix: FullMatrix, gate: GateResult, reports_dir: Path) -> tuple[Path, Path]:
    """落 reports/gold-matrix.json（机器读）与 .md（人读），数字一致。"""
    reports_dir.mkdir(parents=True, exist_ok=True)
    data = matrix_to_dict(matrix)
    data["gate"] = {
        "passed": gate.passed,
        "precision": gate.precision, "recall": gate.recall,
        "rejection_recall": gate.rejection_recall,
        "thresholds": THRESHOLDS, "gaps": gate.gaps,
    }
    json_path = reports_dir / "gold-matrix.json"
    import json
    json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# 金标准混淆矩阵报告",
        "",
        f"- 总体 precision: **{gate.precision}**（门槛 ≥{THRESHOLDS['precision']}）",
        f"- 总体 recall: **{gate.recall}**（门槛 ≥{THRESHOLDS['recall']}）",
        f"- 拒判率（本应拒判子集）: **{gate.rejection_recall}**（门槛 ≥{THRESHOLDS['rejection_recall']}）",
        f"- 门槛结论: **{'达标' if gate.passed else '未达标'}**",
        "",
        "## 逐规则明细",
        "",
        "| 规则 | precision | recall | TP | FP | FN | TN |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, rm in matrix.per_rule.items():
        lines.append(
            f"| {name} | {rm.precision:.4f} | {rm.recall:.4f} | "
            f"{rm.tp} | {rm.fp} | {rm.fn} | {rm.tn} |"
        )
    lines.append("")
    lines.append("## 误判清单")
    lines.append("")
    any_wrong = False
    for name, rm in matrix.per_rule.items():
        if rm.wrong_case_ids:
            any_wrong = True
            lines.append(f"- {name}: {', '.join(rm.wrong_case_ids)}")
    if not any_wrong:
        lines.append("- 无误判")
    lines.append("")
    md_path = reports_dir / "gold-matrix.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


def run_full_gate(cases_path=None) -> tuple[FullMatrix, GateResult]:
    """从夹具跑全流程：加载 → 矩阵 → 门槛。"""
    cases = load_cases(cases_path) if cases_path else load_cases()
    matrix = compute_matrix(cases)
    return matrix, evaluate_gate(matrix)
