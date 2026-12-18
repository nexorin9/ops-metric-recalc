"""运营部导出表接入：多表头 xlsx → IndicatorFact（系统值 + 成分项）。

这是系统侧的权威记录来源（系统里那个数是多少、由哪些成分构成）。
脏数据处理：多表头探测、合并单元格回填、千分位、「万元/亿元」单位归一、
空行与合计行剔除、GB18030 回退解码。缺列即停该文件，不做部分导入。
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from .alias_table import TableFormatError, build_column_map, detect_header_row, _sheet_rows

UNIT_SCALE = {"万元": 1e4, "亿元": 1e8, "千元": 1e3, "元": 1.0, "": 1.0}
TOTAL_MARKERS = ("合计", "小计", "总计", "汇总")


@dataclass
class IndicatorFact:
    """权威指标事实：系统值 + 口径版本 + 成分快照 + 来源引用。"""

    indicator_code: str
    period: str
    value: float
    unit: str
    caliber_code: str
    caliber_version: int
    source_ref: str
    dept: str = ""
    components: dict[str, float] = field(default_factory=dict)

    def component(self, name: str) -> float | None:
        return self.components.get(name)


def _clean_number(text: object) -> float | None:
    """把「1,234.5」「78.5%」「12,345元」这类写法解析成数字；解析不了返回 None。"""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    raw = str(text).strip().replace(",", "").replace("，", "")
    if not raw:
        return None
    for suffix in ("%", "％", "元", "天", "人", "次"):
        raw = raw.replace(suffix, "")
    try:
        return float(raw)
    except ValueError:
        return None


def _normalize_unit(raw_unit: object, raw_value: object) -> tuple[str, float, float]:
    """返回 (基准单位, 换算系数, 换算后的值)。"""
    unit = str(raw_unit or "").strip()
    scale = UNIT_SCALE.get(unit, None)
    value = _clean_number(raw_value)
    if value is None:
        return unit, 1.0, 0.0
    if scale is None:
        return unit, 1.0, value
    if unit in ("万元", "亿元", "千元"):
        return "元", scale, value * scale
    return unit, 1.0, value


def _is_total_row(row: list, columns: dict[str, int]) -> bool:
    for idx in columns.values():
        if idx >= len(row):
            continue
        cell = str(row[idx] or "").strip()
        if any(marker in cell for marker in TOTAL_MARKERS):
            return True
    return False


def _read_csv_rows(path: Path) -> list[list]:
    """读 CSV 投递表：优先 UTF-8（含 BOM），失败回退 GB18030（老系统导出常见编码）。"""
    raw = path.read_bytes()
    text = ""
    for encoding in ("utf-8-sig", "gb18030", "utf-8"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if not text:
        raise TableFormatError(f"导出表编码无法识别：{path.name}（试过 utf-8 / gb18030）")
    return [list(row) for row in csv.reader(io.StringIO(text))]


def load_indicator_facts(
    path: Path,
    period: str,
    component_aliases: dict[str, str] | None = None,
) -> list[IndicatorFact]:
    """读运营部导出的月度指标表，归一成 IndicatorFact 列表。

    component_aliases 把导出表里的中文列名（如「住院占用床日」）映射到口径表里的
    成分键（如 used_bed_days_hosp）——映射不上的列不进成分快照。
    """
    path = Path(path)
    if not path.is_file():
        raise TableFormatError(f"导出表不存在：{path.name}")
    if path.suffix.lower() == ".csv":
        rows = _read_csv_rows(path)
    else:
        workbook = load_workbook(path, data_only=True, read_only=False)
        sheet = workbook.active
        rows = _sheet_rows(sheet)
    if not rows:
        raise TableFormatError("导出表为空")
    header_idx = detect_header_row(rows)
    columns = build_column_map(
        rows[header_idx],
        {
            "indicator_code": ("指标编码", "编码"),
            "indicator_name": ("指标名称", "名称"),
            "value": ("数值", "值", "指标值"),
            "unit": ("单位",),
            "caliber_code": ("口径编码", "口径"),
            "caliber_version": ("口径版本", "版本"),
            "dept": ("科室", "部门"),
            "period": ("期间", "统计期间"),
        },
    )
    # 成分列：表头以「成分_」开头的列一律视为成分项
    component_cols: dict[str, int] = {}
    for idx, cell in enumerate(rows[header_idx]):
        name = str(cell or "").strip()
        if name.startswith("成分_"):
            component_cols[name[len("成分_") :].strip()] = idx

    facts: list[IndicatorFact] = []
    skipped_total = 0
    skipped_blank = 0
    for row in rows[header_idx + 1 :]:
        if not any(cell not in (None, "") for cell in row):
            skipped_blank += 1
            continue
        if _is_total_row(row, columns):
            skipped_total += 1
            continue

        def cell(name: str) -> object:
            idx = columns.get(name, -1)
            return row[idx] if 0 <= idx < len(row) else None

        code = str(cell("indicator_code") or "").strip()
        if not code:
            continue
        unit, _scale, value = _normalize_unit(cell("unit"), cell("value"))
        components: dict[str, float] = {}
        for comp_name, idx in component_cols.items():
            if idx >= len(row):
                continue
            comp_value = _clean_number(row[idx])
            if comp_value is None:
                continue
            canonical = (component_aliases or {}).get(comp_name, comp_name)
            components[canonical] = comp_value
        try:
            version = int(str(cell("caliber_version") or 1).strip())
        except ValueError:
            version = 1
        facts.append(
            IndicatorFact(
                indicator_code=code,
                period=str(cell("period") or period).strip(),
                value=value,
                unit=unit,
                caliber_code=str(cell("caliber_code") or "").strip(),
                caliber_version=version,
                source_ref=f"file:{path.name}",
                dept=str(cell("dept") or "").strip(),
                components=components,
            )
        )
    if not facts:
        raise TableFormatError(
            f"导出表没有可用指标行（空行 {skipped_blank} 行、合计行 {skipped_total} 行已剔除）"
        )
    return facts
