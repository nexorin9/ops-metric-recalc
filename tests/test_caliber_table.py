"""T9 · 口径换算表加载校验 + 公式子集 + 导出模板。"""

import csv
import json
from pathlib import Path

import pytest

from ops_metric_recalc.caliber.recalc import FormulaError
from ops_metric_recalc.caliber.table import (
    CALIBER_CSV_COLUMNS, FIRST_BATCH, calculate, export_template, load_validated_table,
)
from ops_metric_recalc.cli import DEFAULT_CALIBERS


def test_first_batch_has_five_indicators() -> None:
    assert len(FIRST_BATCH) == 5


def test_load_validated_table_ok() -> None:
    table = load_validated_table(DEFAULT_CALIBERS)
    assert len(table.specs) == 5


def test_load_rejects_undeclared_component(tmp_path: Path) -> None:
    """公式引用未在 components 声明的成分 → 加载校验报错。"""
    payload = {
        "calibers": [{
            "indicator_code": "X", "caliber_code": "S", "caliber_version": 1,
            "formula": "a + b", "components": ["a"], "unit": "%",
        }]
    }
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    # 加载层校验：公式变量 b 未在 components 声明 → 报错
    with pytest.raises(FormulaError, match="未在成分项声明"):
        load_validated_table(path)


def test_formula_subset_operations() -> None:
    assert calculate("a / b * 100", {"a": 78.5, "b": 100}) == pytest.approx(78.5)
    assert calculate("a - b", {"a": 80, "b": 2}) == 78
    with pytest.raises(FormulaError):
        calculate("a & b", {"a": 1, "b": 2})


def test_export_template_has_signoff_columns(tmp_path: Path) -> None:
    path = export_template(tmp_path / "caliber-table.csv")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == list(CALIBER_CSV_COLUMNS)
    assert "运营部签认" in rows[0] and "财务科签认" in rows[0]
    assert len(rows) == 6  # 表头 + 5 指标
    # 签认列为空待院方填
    assert all(row[8] == "" and row[9] == "" for row in rows[1:])
