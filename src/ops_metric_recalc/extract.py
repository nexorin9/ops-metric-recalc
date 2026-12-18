"""指标语义四元组抽取（确定性基线版）。

基线口径：别名词表精确命中 + 数值明确 + 期间明确，三条同时满足才抽出一条；
任一条不满足即丢弃，不做猜测性放宽。这与 spec.md §9「确定性基线」一致——
模型不可达时产品仍能出东西，但只出规则能站得住的条目。

本模块只负责「说了什么」（指标 / 数值 / 期间 / 口径 / 原话 / 时间戳），
不负责「算得对不对」（复算在 caliber.recalc）与「差在哪」（归因在 caliber.attribute）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .alias_table import AliasEntry
from .transcript import TranscriptSegment

# 期间词表（可叠加的修饰在任务 8 展开）
PERIOD_WORDS = ("本年", "今年", "上年", "本月", "上月", "本季", "上季", "同比", "环比", "全年")
PERIOD_PATTERNS = (
    (re.compile(r"截至\s*\d{1,2}\s*月"), "截至X月"),
    (re.compile(r"同比"), "同比"),
    (re.compile(r"环比"), "环比"),
    (re.compile(r"本年|今年"), "本年"),
    (re.compile(r"上年"), "上年"),
    (re.compile(r"本月"), "本月"),
    (re.compile(r"上月"), "上月"),
    (re.compile(r"本季"), "本季"),
    (re.compile(r"上季"), "上季"),
)

# 数值 + 可选单位
NUMBER_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(%|％|亿元|万元|千元|元|天|人次|人|次)?")
SCALE = {"亿元": 1e8, "万元": 1e4, "千元": 1e3}


@dataclass
class Quad:
    """语义四元组 + 证据锚点。"""

    indicator_code: str
    indicator_name: str
    value: float
    unit: str
    period: str
    caliber_code: str
    evidence_quote: str
    evidence_start_ms: int
    evidence_end_ms: int
    confidence: float
    origin: str = "规则基线"
    speaker: str = ""
    segment_index: int = 0


@dataclass
class ExtractOutcome:
    quads: list[Quad] = field(default_factory=list)
    dropped: list[dict] = field(default_factory=list)


def _find_period(text: str) -> str:
    for pattern, label in PERIOD_PATTERNS:
        if pattern.search(text):
            return label
    return ""


def _find_number(text: str) -> tuple[float, str] | None:
    """取片段里第一个「数值 + 单位」；支持「1.2 亿」这类带量级的写法。"""
    for match in NUMBER_RE.finditer(text):
        raw_value, unit = match.group(1), (match.group(2) or "")
        if not unit:
            continue
        value = float(raw_value)
        if unit in SCALE:
            value *= SCALE[unit]
            unit = unit[0]  # 亿元/万元/千元 → 元
        elif unit in ("%", "％"):
            unit = "%"
        return value, unit
    return None


def _evidence_window(segment: TranscriptSegment, char_start: int, char_end: int) -> tuple[int, int]:
    """把片段内的字符区间映射到毫秒时间窗。

    优先用词级时间戳（timestamp 为每字毫秒偏移）；没有则按字符位置线性分摊，
    结果始终落在片段时间窗内，不越界。
    """
    stamps = list(segment.timestamp)
    if stamps and len(stamps) >= segment.duration_ms:
        return segment.start, segment.end
    text_len = max(1, len(segment.text))
    span = max(1, segment.duration_ms)
    start = segment.start + int(span * (char_start / text_len))
    end = segment.start + int(span * (char_end / text_len))
    return start, max(start + 1, min(segment.end, end))


_BOUNDARY_CHARS = "。！？；，、!?;"


def _is_boundary(text: str, idx: int) -> bool:
    """句读边界判定；小数点与千分位不算边界（否则 78.5 会被截成 78.）。"""
    char = text[idx]
    if char in _BOUNDARY_CHARS:
        return True
    if char in ".,":
        prev_digit = idx > 0 and text[idx - 1].isdigit()
        next_digit = idx + 1 < len(text) and text[idx + 1].isdigit()
        return not (prev_digit and next_digit)
    return False


def _clause_bounds(text: str, alias_pos: int) -> tuple[int, int]:
    """取别名所在小句：向前到句读，向后到句读。"""
    left = alias_pos
    while left > 0 and not _is_boundary(text, left - 1):
        left -= 1
    right = alias_pos
    while right < len(text) and not _is_boundary(text, right):
        right += 1
    return left, right


def extract_quads(segments: list[TranscriptSegment], aliases: list[AliasEntry]) -> ExtractOutcome:
    """从片段里抽四元组。别名按长度降序匹配，长别名优先。"""
    outcome = ExtractOutcome()
    ordered_aliases = sorted(aliases, key=lambda a: len(a.alias), reverse=True)
    for index, segment in enumerate(segments):
        text = segment.text
        if not text:
            continue
        claimed_until = -1
        for alias in ordered_aliases:
            if not alias.alias or alias.alias not in text:
                continue
            alias_pos = text.find(alias.alias)
            if alias_pos < claimed_until:
                continue
            left, right = _clause_bounds(text, alias_pos)
            clause = text[left:right]
            number = _find_number(clause)
            period = _find_period(clause)
            if number is None:
                outcome.dropped.append(
                    {"segment": index, "alias": alias.alias, "reason": "数值不明确", "quote": clause}
                )
                continue
            if not period:
                outcome.dropped.append(
                    {"segment": index, "alias": alias.alias, "reason": "期间不明确", "quote": clause}
                )
                continue
            value, unit = number
            quote = clause.strip()
            start_ms, end_ms = _evidence_window(segment, left, right)
            confidence = 0.9
            if alias.unit_hint and alias.unit_hint != unit:
                confidence -= 0.1
            outcome.quads.append(
                Quad(
                    indicator_code=alias.indicator_code,
                    indicator_name=alias.indicator_name,
                    value=value,
                    unit=unit,
                    period=period,
                    caliber_code=alias.caliber_code,
                    evidence_quote=quote,
                    evidence_start_ms=start_ms,
                    evidence_end_ms=end_ms,
                    confidence=round(confidence, 2),
                    speaker=segment.speaker,
                    segment_index=index,
                )
            )
            claimed_until = right
            break
    return outcome
