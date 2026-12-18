"""复算引擎（薄层）：按口径换算表把成分算成可比值。

口径换算表 = 指标在某一口径下的公式与成分项：
    {indicator_code, caliber_code, caliber_version, formula, components[], unit}

求值语言是一小段受限算术表达式（+ - * / %、括号、成分名），
用 ast 解析后白名单求值——不执行任意代码，未知算子显式报「公式不可求值」，
绝不静默取 0。缺成分即拒算，标「不可判定」，不猜、不取默认值。
"""

from __future__ import annotations

import ast
import json
from dataclasses import dataclass, field
from pathlib import Path

from ..indicator_table import IndicatorFact

ALLOWED_NODES = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.Mod,
    ast.USub,
    ast.UAdd,
    ast.Pow,
)


class FormulaError(RuntimeError):
    """公式不可求值：语法不合法 / 出现不允许的算子 / 成分名不在白名单。"""


@dataclass(frozen=True)
class CaliberSpec:
    """一个指标在一套口径下的换算定义。"""

    indicator_code: str
    caliber_code: str
    caliber_version: int
    formula: str
    components: tuple[str, ...]
    unit: str = ""
    effective_period: str = ""
    confirmed_by: str = ""
    confirmed_at: str = ""

    @property
    def key(self) -> tuple[str, str]:
        return (self.indicator_code, self.caliber_code)


@dataclass
class RecalcResult:
    """复算结果：要么出值，要么给出拒判理由码。"""

    value: float | None = None
    reject_reason: str = ""
    reason_code: str = ""
    used_caliber: tuple[str, str, int] | None = None
    snapshot: dict[str, float] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.value is not None


@dataclass
class CaliberTable:
    """口径表：换算定义 + 导出表中文列名到口径成分键的映射。"""

    specs: dict[tuple[str, str], CaliberSpec] = field(default_factory=dict)
    component_aliases: dict[str, str] = field(default_factory=dict)

    def get(self, indicator_code: str, caliber_code: str) -> CaliberSpec | None:
        return self.specs.get((indicator_code, caliber_code))


def load_calibers(path: Path) -> CaliberTable:
    """从 JSON 口径表加载；同一 (指标, 口径) 取版本最高的一条。"""
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FormulaError(f"口径表不可用：{exc}") from exc
    specs: dict[tuple[str, str], CaliberSpec] = {}
    for item in payload.get("calibers", []):
        spec = CaliberSpec(
            indicator_code=str(item["indicator_code"]),
            caliber_code=str(item["caliber_code"]),
            caliber_version=int(item.get("caliber_version", 1)),
            formula=str(item["formula"]),
            components=tuple(str(c) for c in item.get("components", [])),
            unit=str(item.get("unit", "")),
            effective_period=str(item.get("effective_period", "")),
            confirmed_by=str(item.get("confirmed_by", "")),
            confirmed_at=str(item.get("confirmed_at", "")),
        )
        current = specs.get(spec.key)
        if current is None or spec.caliber_version > current.caliber_version:
            specs[spec.key] = spec
    if not specs:
        raise FormulaError(f"口径表为空：{path.name}")
    aliases = {str(k): str(v) for k, v in (payload.get("component_aliases") or {}).items()}
    return CaliberTable(specs=specs, component_aliases=aliases)


def evaluate_formula(formula: str, values: dict[str, float]) -> float:
    """受限算术求值。未知算子或未知成分名显式报错。"""
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"公式不可求值（语法错误）：{formula}") from exc
    for node in ast.walk(tree):
        if not isinstance(node, ALLOWED_NODES):
            raise FormulaError(f"公式不可求值（不允许的算子 {type(node).__name__}）：{formula}")
        if isinstance(node, ast.Name) and node.id not in values:
            raise FormulaError(f"公式不可求值（成分名不在白名单：{node.id}）")
    try:
        return float(eval(compile(tree, "<formula>", "eval"), {"__builtins__": {}}, dict(values)))
    except ZeroDivisionError as exc:
        raise FormulaError("公式不可求值（分母为零）") from exc
    except Exception as exc:  # 兜底：任何求值异常都显式暴露
        raise FormulaError(f"公式不可求值：{exc}") from exc


def recalculate(spec: CaliberSpec, fact: IndicatorFact) -> RecalcResult:
    """按口径复算。成分取不到即拒算（不可判定），不猜。"""
    snapshot: dict[str, float] = {}
    values: dict[str, float] = {}
    missing: list[str] = []
    for name in spec.components:
        raw = fact.components.get(name)
        if raw is None:
            missing.append(name)
            continue
        snapshot[name] = raw
        values[name] = raw
    if missing:
        return RecalcResult(
            reject_reason=f"成分不可得：{'、'.join(missing)}",
            reason_code="COMPONENT_MISSING",
            used_caliber=(spec.indicator_code, spec.caliber_code, spec.caliber_version),
            snapshot=snapshot,
        )
    try:
        value = evaluate_formula(spec.formula, values)
    except FormulaError as exc:
        return RecalcResult(
            reject_reason=str(exc),
            reason_code="FORMULA_NOT_EVALUABLE",
            used_caliber=(spec.indicator_code, spec.caliber_code, spec.caliber_version),
            snapshot=snapshot,
        )
    return RecalcResult(
        value=value,
        used_caliber=(spec.indicator_code, spec.caliber_code, spec.caliber_version),
        snapshot=snapshot,
    )
