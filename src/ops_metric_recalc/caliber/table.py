"""口径换算表加载 + 公式求值 + 首批 5 指标 + 导出模板。

口径换算表是复算引擎的输入：数据结构、加载与校验、首批 5 个指标的口径行、
公式求值子集（加减乘除、占比、环比、同比）在 recalc.py 的 AST 白名单基础上
提供「加载校验 + 模板导出 + 环比同比求值的显式语义」。未知算子显式报
「公式不可求值」而不静默取 0。

T4 的规则表在 rules.py；本模块专注「表能用、能填、能校验」。
"""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .recalc import CaliberTable, FormulaError, evaluate_formula, load_calibers

FIRST_BATCH = ("床位使用率", "平均住院日", "科室收入结构", "医保收入占比", "次均费用")
CALIBER_CSV_COLUMNS = (
    "指标编码", "指标名称", "口径编码", "口径版本", "公式", "成分项",
    "单位", "生效期", "运营部签认", "财务科签认", "签认时间",
)


@dataclass
class CaliberRow:
    """口径表的一行（可导出给运营部/财务科线下填报）。"""

    indicator_code: str
    indicator_name: str
    caliber_code: str
    caliber_version: int
    formula: str
    components: str  # 中文顿号分隔
    unit: str
    effective_period: str
    confirmed_ops: str = ""
    confirmed_fin: str = ""
    confirmed_at: str = ""


def load_validated_table(path: Path) -> CaliberTable:
    """加载并校验口径表：顶层结构、必填字段、成分与公式变量一致性。"""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("calibers"), list):
        raise FormulaError("口径表顶层结构不合法：缺 calibers 数组")
    for item in payload["calibers"]:
        for required in ("indicator_code", "caliber_code", "formula"):
            if not str(item.get(required, "")).strip():
                raise FormulaError(f"口径行缺必填字段 {required}：{item}")
        formula = str(item["formula"])
        components = set(str(c) for c in item.get("components", []))
        # 公式里的成分名必须都在 components 里声明（防止未声明变量混入）
        import ast
        for node in ast.walk(ast.parse(formula, mode="eval")):
            if isinstance(node, ast.Name) and node.id not in components:
                raise FormulaError(f"公式变量 {node.id} 未在成分项声明：{formula}")
    return load_calibers(path)


def calculate(formula: str, values: dict[str, float], mode: str = "") -> float:
    """公式求值：mode 支持 ``ratio``（占比×100）/``yoy``（同比）/``mom``（环比）。

    这些模式只是把成分值的预处理显式化；求值仍走 recalc 的白名单 AST。
    """
    prepared = dict(values)
    if mode == "ratio":
        for key in prepared:
            prepared[key] = prepared[key] * 100
    elif mode in ("yoy", "mom"):
        # 同比/环比：values 须含 current / baseline 两个成分
        if "current" not in prepared or "baseline" not in prepared:
            raise FormulaError(f"{mode} 模式需要 current / baseline 两个成分")
        base = prepared["baseline"]
        if base == 0:
            raise FormulaError(f"{mode} 模式基线为零，无法计算")
        prepared["result"] = (prepared["current"] - base) / abs(base) * 100
    return evaluate_formula(formula, prepared)


def export_template(path: Path, specs: list[CaliberRow] | None = None) -> Path:
    """导出口径表填报模板：签认列留空，供运营部/财务科线下填。"""
    rows = specs or [
        CaliberRow(
            indicator_code="BED_OCC", indicator_name="床位使用率", caliber_code="HOSP",
            caliber_version=3, formula="used_bed_days_hosp / bed_days * 100",
            components="住院占用床日、实有床日", unit="%", effective_period="2026-10",
        ),
        CaliberRow(
            indicator_code="ALOS", indicator_name="平均住院日", caliber_code="STD",
            caliber_version=1, formula="inpatient_days / discharges",
            components="住院人天、出院人次", unit="天", effective_period="2026-10",
        ),
        CaliberRow(
            indicator_code="INSURANCE_RATIO", indicator_name="医保收入占比", caliber_code="STD",
            caliber_version=1, formula="insurance_revenue / total_revenue * 100",
            components="医保收入、总收入", unit="%", effective_period="2026-10",
        ),
        CaliberRow(
            indicator_code="COST_PER_VISIT", indicator_name="次均费用", caliber_code="STD",
            caliber_version=1, formula="total_cost / visits",
            components="总费用、门急诊人次", unit="元", effective_period="2026-10",
        ),
        CaliberRow(
            indicator_code="DEPT_REVENUE_STRUCT", indicator_name="科室收入结构", caliber_code="STD",
            caliber_version=1, formula="dept_revenue / total_revenue * 100",
            components="科室收入、总收入", unit="%", effective_period="2026-10",
        ),
    ]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(CALIBER_CSV_COLUMNS)
        for row in rows:
            writer.writerow([
                row.indicator_code, row.indicator_name, row.caliber_code, row.caliber_version,
                row.formula, row.components, row.unit, row.effective_period,
                row.confirmed_ops, row.confirmed_fin, row.confirmed_at,
            ])
    return path
