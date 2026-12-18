"""不可判定专项：口径缺失 / 成分不可得 / 期间不可定位 / 前瞻性表述四类拒判。

拒判是本产品的核心能力之一：宁可判不出，不可错判。四类拒判各有独立理由码
与触发条件；拒判条目进「待人工抽取」队列，界面单列显示理由码分布。
"""

from __future__ import annotations

from dataclasses import dataclass

REJECT_REASONS: dict[str, str] = {
    "CALIBER_MISSING": "口径缺失（限定语未登记）",
    "COMPONENT_UNAVAILABLE": "成分不可得（权威记录缺成分）",
    "PERIOD_UNLOCATABLE": "期间不可定位（修饰无法唯一定位）",
    "FORWARD_LOOKING": "前瞻性表述（预计/目标/计划，非当期事实）",
}

_FORWARD_WORDS = ("预计", "将", "目标", "计划", "争取", "争取", "有望", "拟", "打算")


@dataclass(frozen=True)
class RejectVerdict:
    rejected: bool
    reason_code: str
    reason: str


def judge_reject(
    text: str,
    *,
    caliber_registered: bool = True,
    components_available: bool = True,
    period_locatable: bool = True,
) -> RejectVerdict:
    """四类拒判判定，按优先级短路：前瞻性 → 期间 → 口径 → 成分。"""
    if any(word in text for word in _FORWARD_WORDS):
        return RejectVerdict(True, "FORWARD_LOOKING", REJECT_REASONS["FORWARD_LOOKING"])
    if not period_locatable:
        return RejectVerdict(True, "PERIOD_UNLOCATABLE", REJECT_REASONS["PERIOD_UNLOCATABLE"])
    if not caliber_registered:
        return RejectVerdict(True, "CALIBER_MISSING", REJECT_REASONS["CALIBER_MISSING"])
    if not components_available:
        return RejectVerdict(True, "COMPONENT_UNAVAILABLE", REJECT_REASONS["COMPONENT_UNAVAILABLE"])
    return RejectVerdict(False, "", "")


def reason_distribution(verdicts: list[RejectVerdict]) -> dict[str, int]:
    """拒判理由码分布（界面单栏显示用）。"""
    result: dict[str, int] = {}
    for verdict in verdicts:
        if verdict.rejected:
            result[verdict.reason_code] = result.get(verdict.reason_code, 0) + 1
    return result
