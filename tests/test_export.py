"""T49 验收：列齐与顺序、拒判条目不在主表、CSV BOM、版本不一致拒绝导出。"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from ops_metric_recalc.report.export import (
    COLUMNS,
    CORE_COLUMNS,
    VersionMismatchError,
    check_version_consistency,
    export_recalc_table,
    split_included,
)


def _row(code: str = "TEST-KPI-01", version: str = "v1", **kwargs) -> dict:
    row = {key: f"测试{key}" for key in COLUMNS}
    row.update({"指标编码": code, "口径版本": version, "会上值": 78.5, "差异": -1.2})
    row.update(kwargs)
    return row


def test_columns_order() -> None:
    assert len(CORE_COLUMNS) == 9
    assert CORE_COLUMNS[0] == "会上值" and CORE_COLUMNS[-1] == "置信度"
    assert COLUMNS[:2] == ["指标编码", "指标名称"]


def test_split_included_excludes_rejected() -> None:
    good = _row("TEST-GOOD")
    bad = _row("TEST-BAD", 纳入=False, 拒判原因="COMPONENT_MISSING")
    included, excluded = split_included([good, bad])
    assert included == [good]
    assert excluded == [bad]


def test_csv_has_bom_and_nine_columns(tmp_path: Path) -> None:
    result = export_recalc_table([_row()], tmp_path, "TEST-MEETING")
    raw = result["csv"].read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), "CSV 必须 UTF-8 BOM"
    with result["csv"].open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == COLUMNS
    assert len(rows) == 2


def test_xlsx_numeric_cells_are_numbers(tmp_path: Path) -> None:
    from openpyxl import load_workbook

    result = export_recalc_table([_row()], tmp_path, "TEST-MEETING")
    sheet = load_workbook(result["xlsx"]).active
    # 表头后第一行的「会上值」列应是数值型，不是文本
    col = COLUMNS.index("会上值") + 1
    assert isinstance(sheet.cell(row=2, column=col).value, (int, float))


def test_version_mismatch_rejects_export(tmp_path: Path) -> None:
    with pytest.raises(VersionMismatchError):
        export_recalc_table([_row(version="v1")], tmp_path, "TEST-MEETING",
                            expected_version="v2")


def test_version_consistent_allows_export(tmp_path: Path) -> None:
    result = export_recalc_table([_row(version="v1")], tmp_path, "TEST-MEETING",
                                 expected_version="v1")
    assert result["csv"].is_file()


def test_rejected_rows_go_to_undecided(tmp_path: Path) -> None:
    good = _row("TEST-GOOD")
    bad = _row("TEST-BAD", 纳入=False)
    result = export_recalc_table([good, bad], tmp_path, "TEST-MEETING")
    assert "undecided" in result
    with result["csv"].open(encoding="utf-8-sig") as handle:
        assert "TEST-BAD" not in handle.read()
