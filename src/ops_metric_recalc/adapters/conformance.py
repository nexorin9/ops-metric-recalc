"""三路 conformance：同一份样例走 HTTP / 数据库视图 / 文件三条路，归一后逐字段相等。

三种取数形态必须产出同一个内部结构，否则下游复算与归因无从对齐。
差异须能定位到字段名与两路取值（含 None 与 0 的区分、空串与 None 的区分）。
"""

from __future__ import annotations

from dataclasses import asdict

from ..indicator_table import IndicatorFact


def compare_facts(left: list[IndicatorFact], right: list[IndicatorFact]) -> list[str]:
    """逐字段比对两路归一结果，返回差异清单（空=全等）。"""
    diffs: list[str] = []
    if len(left) != len(right):
        diffs.append(f"条数不同：{len(left)} vs {len(right)}")
        return diffs
    lmap = {f.indicator_code: f for f in left}
    rmap = {f.indicator_code: f for f in right}
    if set(lmap) != set(rmap):
        diffs.append(f"指标编码集合不同：{set(lmap) ^ set(rmap)}")
        return diffs
    for code in lmap:
        lf, rf = lmap[code], rmap[code]
        for field in ("period", "value", "unit", "caliber_code", "caliber_version", "components"):
            lv, rv = getattr(lf, field), getattr(rf, field)
            if lv != rv:
                diffs.append(f"{code}.{field}: {lv!r} vs {rv!r}")
    return diffs


def conformance_check(
    http: list[IndicatorFact], db: list[IndicatorFact], file: list[IndicatorFact]
) -> dict:
    """三路两两比对，返回是否全等 + 逐对差异。"""
    pairs = {
        "http-vs-db": compare_facts(http, db),
        "http-vs-file": compare_facts(http, file),
        "db-vs-file": compare_facts(db, file),
    }
    return {"all_equal": all(not d for d in pairs.values()), "diffs": pairs}


def as_dicts(facts: list[IndicatorFact]) -> list[dict]:
    return [asdict(f) for f in facts]
