"""指标别名词表接入：运营部维护的 xlsx → 别名 → 指标编码 / 默认口径。

运营部表的脏处与导出表同源：多表头、合并单元格、千分位、GB18030 生僻字。
这里实现通用表头探测与合并单元格回填，两个表格适配器共用。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook


class TableFormatError(RuntimeError):
    """表格不可用：缺列 / 表头探测失败 / 文件读不出。"""


@dataclass(frozen=True)
class AliasEntry:
    """一条别名：运营部口径下的说法 → 指标编码 + 默认口径编码。"""

    alias: str
    indicator_code: str
    indicator_name: str
    caliber_code: str = ""
    unit_hint: str = ""


def _sheet_rows(sheet) -> list[list]:
    """读出二维表并把合并单元格向下回填（部门名只在首行时尤其重要）。"""
    rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    merged = [str(rng) for rng in sheet.merged_cells.ranges]
    for rng in sheet.merged_cells.ranges:
        min_col, min_row, max_col, max_row = rng.min_col, rng.min_row, rng.max_col, rng.max_row
        if min_row >= len(rows):
            continue
        head = rows[min_row - 1][min_col - 1] if len(rows[min_row - 1]) >= min_col else None
        if head is None:
            continue
        for r in range(min_row, max_row + 1):
            if r - 1 >= len(rows):
                continue
            row = rows[r - 1]
            while len(row) < max_col:
                row.append(None)
            row[min_col - 1] = head
    return rows


def detect_header_row(rows: list[list]) -> int:
    """探测表头行：非空单元格最多的一行；并列时取靠前的一行。"""
    best_idx, best_count = -1, 0
    for idx, row in enumerate(rows[:20]):
        count = sum(1 for cell in row if cell not in (None, ""))
        if count > best_count:
            best_idx, best_count = idx, count
    if best_idx < 0 or best_count < 2:
        raise TableFormatError("表头探测失败：前 20 行没有找到非空单元格足够的候选行")
    return best_idx


def _norm_header(text: object) -> str:
    return str(text or "").strip().replace(" ", "").replace("　", "")


def build_column_map(header: list, wanted: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """按候选列名把表头映射到内部字段；缺列即报错并报出缺失清单。"""
    normalized = [_norm_header(cell) for cell in header]
    mapping: dict[str, int] = {}
    missing: list[str] = []
    for field_name, candidates in wanted.items():
        hit = -1
        for idx, cell in enumerate(normalized):
            if cell and any(cand in cell for cand in candidates):
                hit = idx
                break
        if hit < 0:
            missing.append(field_name)
        else:
            mapping[field_name] = hit
    if missing:
        raise TableFormatError(f"缺少必需列：{'、'.join(missing)}（期望列名清单见各适配器）")
    return mapping


def load_alias_table(path: Path) -> list[AliasEntry]:
    """读运营部维护的指标别名词表。"""
    path = Path(path)
    if not path.is_file():
        raise TableFormatError(f"别名词表不存在：{path.name}")
    workbook = load_workbook(path, data_only=True, read_only=False)
    sheet = workbook.active
    rows = _sheet_rows(sheet)
    if not rows:
        raise TableFormatError("别名词表为空")
    header_idx = detect_header_row(rows)
    columns = build_column_map(
        rows[header_idx],
        {
            "alias": ("别名", "口径别称", "alias"),
            "indicator_code": ("指标编码", "编码", "code"),
            "indicator_name": ("指标名称", "名称", "name"),
            "caliber_code": ("口径编码", "口径", "caliber"),
            "unit_hint": ("单位", "unit"),
        },
    )
    entries: list[AliasEntry] = []
    for row in rows[header_idx + 1 :]:
        def cell(name: str) -> object:
            idx = columns.get(name, -1)
            return row[idx] if 0 <= idx < len(row) else None

        alias = str(cell("alias") or "").strip()
        code = str(cell("indicator_code") or "").strip()
        if not alias or not code:
            continue
        entries.append(
            AliasEntry(
                alias=alias,
                indicator_code=code,
                indicator_name=str(cell("indicator_name") or alias).strip(),
                caliber_code=str(cell("caliber_code") or "").strip(),
                unit_hint=str(cell("unit_hint") or "").strip(),
            )
        )
    if not entries:
        raise TableFormatError("别名词表没有可用行")
    return entries
