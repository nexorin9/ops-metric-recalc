"""归因边界用例集：同名不同口径 / 近似指标名 / 双缺 / 负数与零 / 同句多指标。

归因判定在边界上最容易错：把这些边界显式列成用例集，逐条写清期望归因与
理由码，作为夹具的一部分冻结。零分母占比与负数零的容差语义明确（绝对值
比较，不用相对容差）。
"""

from __future__ import annotations

from dataclasses import dataclass

from .attribute import within_tolerance


@dataclass(frozen=True)
class BoundaryCase:
    case_id: str
    scenario: str
    spoken: float | None
    system: float | None
    expected_attribution: str
    expected_reason_code: str
    note: str = ""


BOUNDARY_CASES: tuple[BoundaryCase, ...] = (
    BoundaryCase("B-01", "同名不同口径", 78.5, 80.1, "口径差", "CALIBER_MISMATCH"),
    BoundaryCase("B-02", "近似指标名（使用率/周转率）", 78.5, 78.4, "一致", "MATCH", "名称近似但数值一致"),
    BoundaryCase("B-03", "口播值与系统值双缺", None, None, "不可判定", "NO_AUTHORITATIVE_RECORD"),
    BoundaryCase("B-04", "负数：口播-1.201 系统-1.2", -1.201, -1.2, "一致", "MATCH", "容差按绝对值，差 0.001 在容差内"),
    BoundaryCase("B-05", "零与零", 0.0, 0.0, "一致", "MATCH"),
    BoundaryCase("B-06", "零分母占比", 100.0, 0.0, "不可判定", "ZERO_DENOMINATOR"),
    BoundaryCase("B-07", "同句多指标须各自成条", 78.5, 78.5, "一致", "MATCH", "拆分由抽取层负责"),
    BoundaryCase("B-08", "百分比与百分点混说", 2.5, 0.025, "不可判定", "UNIT_AMBIGUOUS"),
    BoundaryCase("B-09", "跨度大的负数", -50.0, -49.8, "一致", "MATCH", "绝对容差 0.01 不足，相对 0.5% 生效"),
    BoundaryCase("B-10", "超容差数据差", 80.0, 78.0, "数据差", "COMPONENT_DATA_MISMATCH"),
    BoundaryCase("B-11", "同码多版本", 78.5, 78.5, "不可判定", "MULTI_CALIBER_PENDING"),
    BoundaryCase("B-12", "极小值绝对容差兜底", 0.005, 0.010, "一致", "MATCH", "绝对容差 0.01 生效"),
)


def tolerance_for_absolute_compare(left: float, right: float) -> float:
    """负数与零场景：容差按绝对值比较（与 within_tolerance 一致）。"""
    return within_tolerance(left, right)


def case_by_id(case_id: str) -> BoundaryCase:
    for case in BOUNDARY_CASES:
        if case.case_id == case_id:
            return case
    raise KeyError(f"未知边界用例：{case_id}")
