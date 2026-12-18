"""差异归因（薄层）：把「会上说的数 / 系统里的数 / 复算出来的数」判成四类。

判定顺序：
  1. 复算不成立（缺成分 / 公式不可求值）→ 不可判定，停；
  2. 会上值与系统值在容差内 → 一致；
  3. 两边各自复算都对得上，但口径不同 → 口径差；
  4. 系统值与系统自己的成分对不上 → 数据差；
  5. 其余 → 不可判定。

容差 R7 无数值上界官方依据，按「经验推断」取相对 0.5% 且绝对 0.01，待运营部确认。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .recalc import CaliberSpec, RecalcResult, recalculate

ATTRIBUTIONS = ("一致", "口径差", "数据差", "不可判定")
RELATIVE_TOLERANCE = 0.005
ABSOLUTE_TOLERANCE = 0.01


def within_tolerance(left: float, right: float) -> bool:
    """R7 容差：相对 0.5% 与绝对 0.01 取大者。"""
    scale = max(abs(left), abs(right))
    return abs(left - right) <= max(scale * RELATIVE_TOLERANCE, ABSOLUTE_TOLERANCE)


@dataclass
class Attribution:
    """归因结果：分类 + 理由码 + 三方取值，供导出表与写回校验共用。"""

    attribution: str
    reason_code: str
    detail: str
    spoken_value: float | None = None
    system_value: float | None = None
    recalc_value: float | None = None
    diff: float | None = None
    spoken_caliber: str = ""
    system_caliber: str = ""
    recalc_snapshot: dict[str, float] = field(default_factory=dict)


def _spec_for(
    calibers: dict[tuple[str, str], CaliberSpec], indicator_code: str, caliber_code: str
) -> CaliberSpec | None:
    if not caliber_code:
        return None
    return calibers.get((indicator_code, caliber_code))


def attribute(
    *,
    indicator_code: str,
    spoken_value: float,
    spoken_caliber: str,
    system_value: float | None,
    system_caliber: str,
    fact,
    calibers: dict[tuple[str, str], CaliberSpec],
) -> Attribution:
    """对一条口播指标做归因。fact 为系统侧权威记录（可含成分快照）。"""
    if system_value is None:
        return Attribution(
            attribution="不可判定",
            reason_code="NO_AUTHORITATIVE_RECORD",
            detail="系统侧无对应权威记录，不猜",
            spoken_value=spoken_value,
            spoken_caliber=spoken_caliber,
        )

    spoken_spec = _spec_for(calibers, indicator_code, spoken_caliber)
    system_spec = _spec_for(calibers, indicator_code, system_caliber)
    if spoken_spec is None:
        return Attribution(
            attribution="不可判定",
            reason_code="CALIBER_UNKNOWN",
            detail=f"会上口径「{spoken_caliber}」未登记口径换算表",
            spoken_value=spoken_value,
            system_value=system_value,
            spoken_caliber=spoken_caliber,
            system_caliber=system_caliber,
        )

    spoken_recalc: RecalcResult = recalculate(spoken_spec, fact)
    if not spoken_recalc.ok:
        return Attribution(
            attribution="不可判定",
            reason_code=spoken_recalc.reason_code,
            detail=spoken_recalc.reject_reason,
            spoken_value=spoken_value,
            system_value=system_value,
            spoken_caliber=spoken_caliber,
            system_caliber=system_caliber,
            recalc_snapshot=spoken_recalc.snapshot,
        )

    system_recalc: RecalcResult | None = None
    if system_spec is not None:
        system_recalc = recalculate(system_spec, fact)

    diff = spoken_value - system_value
    if within_tolerance(spoken_value, system_value):
        return Attribution(
            attribution="一致",
            reason_code="MATCH",
            detail="会上口播值与系统记录在容差内一致",
            spoken_value=spoken_value,
            system_value=system_value,
            recalc_value=spoken_recalc.value,
            diff=diff,
            spoken_caliber=spoken_caliber,
            system_caliber=system_caliber,
            recalc_snapshot=spoken_recalc.snapshot,
        )

    spoken_consistent = within_tolerance(spoken_recalc.value, spoken_value)
    system_consistent = (
        system_recalc.ok and within_tolerance(system_recalc.value, system_value)
    )

    if spoken_consistent and system_consistent and spoken_caliber != system_caliber:
        return Attribution(
            attribution="口径差",
            reason_code="CALIBER_MISMATCH",
            detail=(
                f"两套口径各自复算均自洽：会上按「{spoken_caliber}」复算 {spoken_recalc.value:.2f}，"
                f"系统按「{system_caliber}」复算 {system_recalc.value:.2f}"
            ),
            spoken_value=spoken_value,
            system_value=system_value,
            recalc_value=spoken_recalc.value,
            diff=diff,
            spoken_caliber=spoken_caliber,
            system_caliber=system_caliber,
            recalc_snapshot=spoken_recalc.snapshot,
        )

    if system_recalc is not None and not system_consistent:
        return Attribution(
            attribution="数据差",
            reason_code="COMPONENT_DATA_MISMATCH",
            detail=(
                f"系统值 {system_value:.2f} 与系统自身成分复算 {system_recalc.value:.2f} 不符"
            ),
            spoken_value=spoken_value,
            system_value=system_value,
            recalc_value=spoken_recalc.value,
            diff=diff,
            spoken_caliber=spoken_caliber,
            system_caliber=system_caliber,
            recalc_snapshot=spoken_recalc.snapshot,
        )

    return Attribution(
        attribution="不可判定",
        reason_code="AMBIGUOUS",
        detail="会上值、系统值与复算值无法对齐到唯一归因",
        spoken_value=spoken_value,
        system_value=system_value,
        recalc_value=spoken_recalc.value,
        diff=diff,
        spoken_caliber=spoken_caliber,
        system_caliber=system_caliber,
        recalc_snapshot=spoken_recalc.snapshot,
    )
