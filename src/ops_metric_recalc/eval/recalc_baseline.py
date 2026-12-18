"""复算算术对拍基准：与运营部人工手算基准集逐条对照并出一致率报告。

复算引擎的算术正确性不能自证：与人工手算基准集逐条对拍，产出一致率与
不一致清单。基准集只用于算术对拍，不用于声明抽取准确率；与金标准分开存放。

**反自证**：manual_value 是逐条人工写死的手算结果（见每条的手算式），
不是调用复算引擎生成、也不是从成分反推。复算引擎必须算对才能对上。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..caliber.recalc import FormulaError, evaluate_formula


@dataclass(frozen=True)
class ManualCase:
    case_id: str
    indicator_code: str
    formula: str
    components: dict[str, float]
    manual_value: float
    manual_expression: str


# 每个指标：formula + 若干组 (成分, 人工手算值)。手算值逐条写死，独立可信。
_SPECS: list[tuple[str, str, tuple[tuple[dict[str, float], float, str], ...]]] = [
    ("BED_OCC", "used_bed_days_hosp / bed_days * 100", (
        ({"used_bed_days_hosp": 785.0, "bed_days": 1000.0}, 78.5, "785/1000*100"),
        ({"used_bed_days_hosp": 700.0, "bed_days": 1000.0}, 70.0, "700/1000*100"),
        ({"used_bed_days_hosp": 820.0, "bed_days": 1000.0}, 82.0, "820/1000*100"),
        ({"used_bed_days_hosp": 615.0, "bed_days": 820.0}, 75.0, "615/820*100"),
        ({"used_bed_days_hosp": 123.0, "bed_days": 200.0}, 61.5, "123/200*100"),
        ({"used_bed_days_hosp": 456.0, "bed_days": 600.0}, 76.0, "456/600*100"),
        ({"used_bed_days_hosp": 999.0, "bed_days": 1200.0}, 83.25, "999/1200*100"),
    )),
    ("ALOS", "inpatient_days / discharges", (
        ({"inpatient_days": 6800.0, "discharges": 1000.0}, 6.8, "6800/1000"),
        ({"inpatient_days": 6300.0, "discharges": 900.0}, 7.0, "6300/900"),
        ({"inpatient_days": 5500.0, "discharges": 1000.0}, 5.5, "5500/1000"),
        ({"inpatient_days": 4200.0, "discharges": 600.0}, 7.0, "4200/600"),
        ({"inpatient_days": 7800.0, "discharges": 1200.0}, 6.5, "7800/1200"),
        ({"inpatient_days": 2460.0, "discharges": 400.0}, 6.15, "2460/400"),
        ({"inpatient_days": 9990.0, "discharges": 1500.0}, 6.66, "9990/1500"),
    )),
    ("INSURANCE_RATIO", "insurance_revenue / total_revenue * 100", (
        ({"insurance_revenue": 623.0, "total_revenue": 1000.0}, 62.3, "623/1000*100"),
        ({"insurance_revenue": 555.0, "total_revenue": 1000.0}, 55.5, "555/1000*100"),
        ({"insurance_revenue": 410.0, "total_revenue": 500.0}, 82.0, "410/500*100"),
        ({"insurance_revenue": 720.0, "total_revenue": 1200.0}, 60.0, "720/1200*100"),
        ({"insurance_revenue": 189.0, "total_revenue": 300.0}, 63.0, "189/300*100"),
        ({"insurance_revenue": 345.0, "total_revenue": 600.0}, 57.5, "345/600*100"),
        ({"insurance_revenue": 918.0, "total_revenue": 1200.0}, 76.5, "918/1200*100"),
    )),
    ("COST_PER_VISIT", "total_cost / visits", (
        ({"total_cost": 1250000.0, "visits": 1000.0}, 1250.0, "1250000/1000"),
        ({"total_cost": 990000.0, "visits": 900.0}, 1100.0, "990000/900"),
        ({"total_cost": 1080000.0, "visits": 1200.0}, 900.0, "1080000/1200"),
        ({"total_cost": 460000.0, "visits": 400.0}, 1150.0, "460000/400"),
        ({"total_cost": 735000.0, "visits": 700.0}, 1050.0, "735000/700"),
        ({"total_cost": 1300000.0, "visits": 1000.0}, 1300.0, "1300000/1000"),
        ({"total_cost": 570000.0, "visits": 600.0}, 950.0, "570000/600"),
    )),
    ("DEPT_REVENUE_STRUCT", "dept_revenue / total_revenue * 100", (
        ({"dept_revenue": 250.0, "total_revenue": 1000.0}, 25.0, "250/1000*100"),
        ({"dept_revenue": 180.0, "total_revenue": 900.0}, 20.0, "180/900*100"),
        ({"dept_revenue": 330.0, "total_revenue": 1200.0}, 27.5, "330/1200*100"),
        ({"dept_revenue": 123.0, "total_revenue": 500.0}, 24.6, "123/500*100"),
        ({"dept_revenue": 456.0, "total_revenue": 800.0}, 57.0, "456/800*100"),
        ({"dept_revenue": 210.0, "total_revenue": 700.0}, 30.0, "210/700*100"),
        ({"dept_revenue": 99.0, "total_revenue": 300.0}, 33.0, "99/300*100"),
    )),
]


def build_baseline() -> list[ManualCase]:
    """人工手算基准集：5 指标 × 7 组 = 35 条（≥30）。"""
    cases: list[ManualCase] = []
    n = 0
    for code, formula, groups in _SPECS:
        for components, value, expr in groups:
            n += 1
            cases.append(ManualCase(
                case_id=f"RB-{n:02d}", indicator_code=code, formula=formula,
                components=components, manual_value=value, manual_expression=expr,
            ))
    return cases


def recalc_value(case: ManualCase) -> float | None:
    """跑复算引擎（白名单求值），失败返回 None。"""
    try:
        return evaluate_formula(case.formula, case.components)
    except FormulaError:
        return None


def compare(cases: list[ManualCase], *, tolerance: float = 0.01) -> dict:
    """逐条对拍：一致率 + 不一致清单（每条带差值来源分类）。"""
    consistent = 0
    inconsistent: list[dict] = []
    for case in cases:
        value = recalc_value(case)
        if value is None:
            inconsistent.append({"case_id": case.case_id, "source": "公式不可求值", "recalc": None})
            continue
        scale = max(abs(case.manual_value), abs(value))
        if abs(value - case.manual_value) <= max(scale * tolerance, tolerance):
            consistent += 1
        else:
            inconsistent.append({
                "case_id": case.case_id,
                "source": "公式差" if "*" in case.formula else "成分差",
                "recalc": round(value, 4), "expected": case.manual_value,
            })
    return {
        "total": len(cases),
        "consistent": consistent,
        "rate": round(consistent / len(cases), 4) if cases else 0.0,
        "inconsistent": inconsistent,
    }


def write_report(result: dict, reports_dir: Path) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / "recalc-baseline.md"
    lines = [
        "# 复算算术对拍报告",
        "",
        f"- 基准集条数: {result['total']}",
        f"- 一致条数: {result['consistent']}",
        f"- 一致率: **{result['rate']:.2%}**（门槛 ≥95%）",
        "",
        "## 不一致清单",
        "",
    ]
    for item in result["inconsistent"]:
        lines.append(f"- {item['case_id']}：{item.get('source')} 复算={item.get('recalc')} 手算={item.get('expected')}")
    if not result["inconsistent"]:
        lines.append("- 无不一致")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
