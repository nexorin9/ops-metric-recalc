"""确定性基线抽取器：模型不可达时的降级产出。

别名词表精确命中 + 数值正则（阿拉伯数字/百分比/万/亿）+ 单位表 + 期间词表，
三条同时满足才产出一条，标 origin=规则基线；任一条不满足即丢弃，不猜测放宽。

基线条目同样带 evidence_quote 与 evidence_start_ms，且必须落在片段时间窗内，
否则丢弃。模型不可达时自动切基线，产出降级标记与「待人工抽取」队列，
不推进任何业务状态。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..alias_table import AliasEntry
from ..transcript import TranscriptSegment
from .special_rules import judge_negation

NUMBER_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(%|％|亿元|万元|千元|元|天|人次|人|次)?")
SCALE = {"亿元": 1e8, "万元": 1e4, "千元": 1e3}
PERIOD_WORDS = ("本月", "上月", "本年", "今年", "上年", "本季", "上季", "全年", "上半年", "下半年")
_BOUNDARY = "。！？；，、!?;"


@dataclass
class BaselineQuad:
    indicator_code: str
    indicator_name: str
    value: float
    unit: str
    period: str
    caliber_code: str
    evidence_quote: str
    evidence_start_ms: int
    evidence_end_ms: int
    origin: str = "规则基线"


@dataclass
class BaselineOutcome:
    quads: list[BaselineQuad] = field(default_factory=list)
    pending_queue: list[dict] = field(default_factory=list)
    degraded: bool = False


def _clause(text: str, pos: int) -> tuple[int, int]:
    left = pos
    while left > 0 and text[left - 1] not in _BOUNDARY:
        left -= 1
    right = pos
    while right < len(text) and text[right] not in _BOUNDARY:
        right += 1
    return left, right


def _find_number(clause: str) -> tuple[float, str] | None:
    for match in NUMBER_RE.finditer(clause):
        raw, unit = match.group(1), match.group(2) or ""
        if not unit:
            continue
        value = float(raw)
        if unit in SCALE:
            value *= SCALE[unit]
            unit = "元"
        elif unit in ("%", "％"):
            unit = "%"
        return value, unit
    return None


def extract_baseline(
    segments: list[TranscriptSegment],
    aliases: list[AliasEntry],
    *,
    degraded: bool = True,
) -> BaselineOutcome:
    """确定性基线抽取。三条（别名/数值/期间）齐备才出条目。"""
    outcome = BaselineOutcome(degraded=degraded)
    ordered = sorted(aliases, key=lambda a: len(a.alias), reverse=True)
    for seg in segments:
        if not seg.text:
            continue
        hit = False
        for alias in ordered:
            if not alias.alias or alias.alias not in seg.text:
                continue
            pos = seg.text.find(alias.alias)
            left, right = _clause(seg.text, pos)
            clause = seg.text[left:right]

            # 否定改口：有明确改口取改口值；否定无改口 → 进待人工队列
            negation = judge_negation(clause)
            if "不是" in clause and not negation.usable:
                outcome.pending_queue.append({
                    "segment_text": seg.text, "clause": clause,
                    "reason": "否定无明确改口值，需人工", "reason_code": negation.reason_code,
                })
                hit = True
                break

            number = _find_number(clause)
            period = next((w for w in PERIOD_WORDS if w in clause), "")
            if number is None or not period:
                outcome.pending_queue.append({
                    "segment_text": seg.text, "clause": clause,
                    "reason": "数值或期间不明确，需人工",
                    "reason_code": "BASELINE_INCOMPLETE",
                })
                hit = True
                break
            value, unit = number
            # 锚点线性映射，保证落在片段窗口内
            tlen = max(1, len(seg.text))
            span = max(1, seg.duration_ms)
            start = seg.start + int(span * left / tlen)
            end = seg.start + int(span * right / tlen)
            outcome.quads.append(BaselineQuad(
                indicator_code=alias.indicator_code, indicator_name=alias.indicator_name,
                value=value, unit=unit, period=period, caliber_code=alias.caliber_code,
                evidence_quote=clause.strip(),
                evidence_start_ms=start, evidence_end_ms=max(start + 1, min(seg.end, end)),
            ))
            hit = True
            break
        if not hit and seg.text:
            outcome.pending_queue.append({
                "segment_text": seg.text, "clause": seg.text,
                "reason": "别名未命中，需人工", "reason_code": "ALIAS_NOT_MATCHED",
            })
    return outcome
