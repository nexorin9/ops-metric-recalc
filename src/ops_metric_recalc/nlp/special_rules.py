"""专项判定器：否定改口 / 期间修饰叠加。

模型相对确定性基线多解决的两类问题：
1. 否定与改口（「不是 78，是 77」——否定句被当正数抽出是最危险的错误）：
   只取改口后的值；否定但无改口 → 不可判定，不猜。
2. 期间修饰叠加（同比 / 上半年 / 截至 X 月 / 上年同期）：归一为
   {period, compare_mode}；无法唯一定位期间 → 标「期间不可定位」。

两类各给理由码，进归因与拒判证据字段。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# 否定 + 改口：「不是 X，是 Y」「不是X」「其实Y」「其实不是X」「最后确认Y」
_NEGATION_TOKEN = ("不是", "并非", "不是的", "并没有")
_CORRECTION_TOKEN = ("是", "其实", "实际", "应为", "确认", "准确说", "纠正一下", "改口")
_NUM_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(%|％|亿元|万元|千元|元|天|人次|人|次)?")


@dataclass
class NegationVerdict:
    """否定改口判定结果。"""

    value: float | None
    reason_code: str
    detail: str

    @property
    def usable(self) -> bool:
        return self.value is not None


def judge_negation(text: str) -> NegationVerdict:
    """否定改口判定：有明确改口取改口后的值；否定无改口 → 不可判定。"""
    has_negation = any(tok in text for tok in _NEGATION_TOKEN)
    # 「其实 Y」这类无否定词但带改口语气的结构，也算改口
    has_correction_word = any(tok in text for tok in ("其实", "实际", "最后确认", "确切说"))
    nums = [(float(m.group(1)), m.start(), m.end()) for m in _NUM_RE.finditer(text)]
    if not has_negation and not has_correction_word:
        return NegationVerdict(None, "NO_NEGATION", "无否定结构，按常规抽取")
    # 找最后一个改口标志词之后的第一个数值（改口后的值）。
    # 注意：「不是」里的「是」不是改口标志——必须找「不是」之后的独立「是」。
    last_correction = -1
    for tok in _CORRECTION_TOKEN:
        start = 0
        while True:
            idx = text.find(tok, start)
            if idx < 0:
                break
            if tok == "是":
                # 「不是」里的「是」不算改口（其前一字符是「不」）
                if idx > 0 and text[idx - 1] == "不":
                    start = idx + len(tok)
                    continue
            if idx > last_correction:
                last_correction = idx
            start = idx + len(tok)
    if last_correction < 0:
        return NegationVerdict(None, "NEGATION_NO_CORRECTION", "否定但无明确改口值，不可判定")
    after = [v for v, s, _ in nums if s >= last_correction]
    if not after:
        return NegationVerdict(None, "NEGATION_NO_CORRECTION", "改口标志后无数值，不可判定")
    # 若整句有多个「不是X，是Y，又说Z」的连环改口，取最后的数值（最终确认）
    return NegationVerdict(after[-1], "NEGATION_CORRECTED", f"取改口后的值 {after[-1]}")


@dataclass
class PeriodVerdict:
    """期间修饰判定结果。"""

    period: str
    compare_mode: str
    reason_code: str
    detail: str

    @property
    def usable(self) -> bool:
        return bool(self.period)


_COMPARE_WORDS = ("同比", "环比")
_PERIOD_WORDS = (
    ("上半年", "上半年"), ("下半年", "下半年"), ("截至", "截至X月"),
    ("上年同期", "上年同期"), ("去年", "上年"), ("今年", "本年"), ("本年", "本年"),
    ("本月", "本月"), ("上月", "上月"), ("本季", "本季"), ("上季", "上季"), ("全年", "全年"),
)


def judge_period(text: str) -> PeriodVerdict:
    """期间修饰叠加：归一为 (period, compare_mode)；无法唯一定位 → 期间不可定位。"""
    compare = next((w for w in _COMPARE_WORDS if w in text), "")
    found: list[str] = []
    for token, label in _PERIOD_WORDS:
        if token in text and label not in found:
            found.append(label)
    if "截至" in text:
        match = re.search(r"截至\s*(\d{1,2})\s*月", text)
        if match:
            found = [f"{match.group(1)}月" if f == "截至X月" else f for f in found]
    # 期间叠加：只保留一个主期间 + 可选 compare_mode；多个互斥主期间 → 不可定位
    primary = [p for p in found if p not in ("同比", "环比")]
    if len(primary) > 1:
        return PeriodVerdict("", compare, "PERIOD_AMBIGUOUS", f"多个期间并存：{primary}")
    period = primary[0] if primary else ""
    if not period and not compare:
        return PeriodVerdict("", "", "PERIOD_NOT_LOCATED", "无期间词，期间不可定位")
    return PeriodVerdict(period or "本月", compare, "PERIOD_OK", f"期间={period or '本月'} 比较={compare or '无'}")
