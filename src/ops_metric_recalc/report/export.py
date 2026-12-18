"""复算差异清单导出：CSV（UTF-8 BOM，Excel 直接打开不乱码）+ XLSX（数值按数值型落）。

主表只放能给出可核对结论的条目；拒判与取数失败的条目另出「未纳入清单」，
宁可缺项不可错项。
"""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook

CORE_COLUMNS = [
    "会上值",
    "系统值",
    "复算值",
    "差异",
    "归因",
    "口径",
    "证据时间戳",
    "证据原话",
    "置信度",
]
IDENTIFIER_COLUMNS = ["指标编码", "指标名称"]
TRACE_COLUMNS = ["口径版本", "来源引用"]
COLUMNS = IDENTIFIER_COLUMNS + CORE_COLUMNS + TRACE_COLUMNS
NUMERIC_COLUMNS = {"会上值", "系统值", "复算值", "差异", "置信度"}


def format_timestamp(ms: int | None) -> str:
    """毫秒 → mm:ss。"""
    if ms is None:
        return ""
    total_seconds = int(ms) // 1000
    return f"{total_seconds // 60:02d}:{total_seconds % 60:02d}"


def _number(value: object) -> object:
    if value is None:
        return ""
    if isinstance(value, float):
        return round(value, 4)
    return value


class VersionMismatchError(RuntimeError):
    """导出版本与本次复算留痕版本不一致——拒绝导出，宁可缺项不可错项。"""


def check_version_consistency(
    rows: list[dict], expected_version: str | int | None
) -> None:
    """导出前的口径版本一致性检查：任一行的版本与期望不符即拒绝导出。

    ``expected_version`` 为 None 表示调用方未给留痕版本，此时不检查（向后兼容
    既有单测）；给了就必须逐行一致。
    """
    if expected_version is None:
        return
    expected = str(expected_version)
    for row in rows:
        actual = str(row.get("口径版本", ""))
        if actual and actual != expected:
            raise VersionMismatchError(
                f"导出版本不一致：{row.get('指标编码', '?')} 为 {actual}，本次复算留痕为 {expected}"
            )


def split_included(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """把拒判/取数失败条目从主表移出，另出「未纳入清单」说明表。

    主表只放有可核对结论的条目；``纳入`` 显式为 False 或带 ``拒判原因`` 的进未纳入表。
    """
    included: list[dict] = []
    excluded: list[dict] = []
    for row in rows:
        if row.get("纳入", True) is False or row.get("拒判原因"):
            excluded.append(row)
        else:
            included.append(row)
    return included, excluded


def export_recalc_table(
    rows: list[dict],
    out_dir: Path,
    meeting_id: str,
    *,
    expected_version: str | int | None = None,
) -> dict[str, Path]:
    """导出差异清单（CSV + XLSX），列序固定；拒判条目另出未纳入表。

    ``expected_version`` 给定时先做口径版本一致性检查，不一致直接拒绝导出。
    """
    check_version_consistency(rows, expected_version)
    included, excluded = split_included(rows)
    rows = included
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "recalc-table.csv"
    xlsx_path = out_dir / "recalc-table.xlsx"

    with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _number(row.get(key, "")) for key in COLUMNS})

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "复算差异清单"
    sheet.append(COLUMNS)
    for row in rows:
        sheet.append([_number(row.get(key, "")) for key in COLUMNS])
    sheet.freeze_panes = "A2"
    workbook.save(xlsx_path)
    result = {"csv": csv_path, "xlsx": xlsx_path}
    if excluded:
        result["undecided"] = export_undecided(excluded, out_dir, meeting_id)
    return result


def export_undecided(rows: list[dict], out_dir: Path, meeting_id: str) -> Path:
    """导出「未纳入清单」：被拒判或取数失败的条目 + 原因。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "recalc-undecided.csv"
    columns = ["指标编码", "指标名称", "会上值", "原因码", "原因", "证据时间戳", "证据原话"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in columns})
    return path
