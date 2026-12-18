"""语义四元组抽取器：调 ModelGateway，按 schema 取条目，越界锚点一律拒收。

- ``evidence_start_ms`` 不在片段时间窗内、或 ``evidence_quote`` 不是该片段原文子串
  → 丢该条目并记失败计数，不静默改写时间戳。
- 单条目字段越界只丢该条目，不中断整批；失败条目计入批次失败计数。
- 模型输出只到「待复核」状态，永不自动进「已生效」。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..transcript import TranscriptSegment
from .gateway import ModelGateway, GatewayError
from .schema import QUAD_SCHEMA, SYSTEM_PROMPT


@dataclass
class SemanticQuad:
    """一条通过锚点校验的语义四元组（状态=待复核）。"""

    indicator_code: str
    value: float
    unit: str
    period: str
    caliber_code: str
    evidence_quote: str
    evidence_start_ms: int
    evidence_end_ms: int
    confidence: float
    speaker: str = ""
    reason_code: str = ""
    status: str = "待复核"


@dataclass
class ExtractionOutcome:
    quads: list[SemanticQuad] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    failed_count: int = 0

    @property
    def extraction_failed(self) -> bool:
        return self.failed_count > 0 and not self.quads


def anchor_valid(item: dict, segment: TranscriptSegment) -> tuple[bool, str]:
    """锚点校验：时间戳落在片段时间窗内 + 原话是片段文本子串。"""
    start = item.get("evidence_start_ms")
    end = item.get("evidence_end_ms")
    quote = item.get("evidence_quote", "")
    if not isinstance(start, int) or not isinstance(end, int):
        return False, "锚点时间戳非法"
    if start < segment.start or end > segment.end or end <= start:
        return False, "evidence 时间戳越出片段窗口"
    if not quote or quote not in segment.text:
        return False, "evidence_quote 不是片段原文子串"
    return True, ""


def semantic_extract(
    gateway: ModelGateway, segments: list[TranscriptSegment], *, meeting_id: str = ""
) -> ExtractionOutcome:
    """从片段抽四元组；逐片段调用网关，逐条目做锚点校验。"""
    outcome = ExtractionOutcome()
    for index, segment in enumerate(segments):
        if not segment.text:
            continue
        user_prompt = (
            f"片段时间窗 [{segment.start}, {segment.end}] ms，说话人 {segment.speaker}。\n"
            f"转写原文：{segment.text}\n"
            "把其中的经营指标口播抽成 items；没有指标返回 {\"items\": []}。"
        )
        try:
            response = gateway.structured_call(
                SYSTEM_PROMPT, user_prompt, QUAD_SCHEMA,
                meeting_id=meeting_id, item_ids=[f"seg-{index}"],
            )
        except (GatewayError, Exception) as exc:  # noqa: BLE001 - 任何调用失败都记批次失败
            outcome.failed_count += 1
            outcome.rejected.append({"segment": index, "reason": f"调用失败：{exc}"})
            continue
        items = response.data.get("items", []) if isinstance(response.data, dict) else []
        if not isinstance(items, list):
            outcome.failed_count += 1
            outcome.rejected.append({"segment": index, "reason": "items 不是数组"})
            continue
        for item in items:
            if not isinstance(item, dict):
                outcome.failed_count += 1
                outcome.rejected.append({"segment": index, "reason": "条目不是对象"})
                continue
            ok, reason = anchor_valid(item, segment)
            if not ok:
                outcome.failed_count += 1
                outcome.rejected.append({"segment": index, "reason": reason, "item": item})
                continue
            try:
                outcome.quads.append(SemanticQuad(
                    indicator_code=str(item["indicator_code"]),
                    value=float(item["value"]),
                    unit=str(item.get("unit", "")),
                    period=str(item["period"]),
                    caliber_code=str(item.get("caliber_code", "")),
                    evidence_quote=str(item["evidence_quote"]),
                    evidence_start_ms=int(item["evidence_start_ms"]),
                    evidence_end_ms=int(item["evidence_end_ms"]),
                    confidence=float(item.get("confidence", 0.8)),
                    speaker=segment.speaker,
                    reason_code=str(item.get("reason_code", "")),
                ))
            except (KeyError, TypeError, ValueError) as exc:
                outcome.failed_count += 1
                outcome.rejected.append({"segment": index, "reason": f"字段越界：{exc}"})
    return outcome
