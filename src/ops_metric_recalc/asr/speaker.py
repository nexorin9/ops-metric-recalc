"""说话人分离与同人片段合并 + 参会名单映射（仅参考列）。

说话人只作参考列，不作归因依据——归因只看数值与口径，在代码层面把 speaker
字段从归因输入里剥离。同一人连续片段按间隔阈值合并；抢话导致片段重叠、
说话人数超出名单人数时标「说话人不可靠」。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..transcript import TranscriptSegment

MERGE_GAP_MS = 500


@dataclass
class SpeakerVerdict:
    reliable: bool
    reason: str = ""


def merge_same_speaker(
    segments: list[TranscriptSegment], gap_ms: int = MERGE_GAP_MS
) -> list[TranscriptSegment]:
    """同一说话人相邻片段（间隔 ≤ gap_ms）合并，文本拼接一致。"""
    if not segments:
        return []
    merged: list[TranscriptSegment] = [segments[0]]
    for seg in segments[1:]:
        prev = merged[-1]
        if seg.speaker == prev.speaker and seg.start - prev.end <= gap_ms:
            combined = TranscriptSegment(
                start=prev.start, end=seg.end,
                text=prev.text + seg.text,
                speaker=prev.speaker,
                timestamp=prev.timestamp + seg.timestamp,
                origin=prev.origin,
            )
            merged[-1] = combined
        else:
            merged.append(seg)
    return merged


def map_attendees(
    segments: list[TranscriptSegment], attendees: dict[str, tuple[str, str]]
) -> list[dict]:
    """参会名单映射：speaker_index → (科室, 角色)，仅作参考列。"""
    return [
        {
            "speaker": seg.speaker,
            "dept": attendees.get(seg.speaker, ("", ""))[0],
            "role": attendees.get(seg.speaker, ("", ""))[1],
            "text": seg.text,
        }
        for seg in segments
    ]


def judge_reliability(
    segments: list[TranscriptSegment], attendee_count: int
) -> SpeakerVerdict:
    """说话人数超出名单 / 片段重叠 → 说话人不可靠。"""
    speakers = {s.speaker for s in segments}
    if attendee_count and len(speakers) > attendee_count:
        return SpeakerVerdict(False, f"说话人数 {len(speakers)} 超出名单 {attendee_count}")
    for prev, nxt in zip(segments, segments[1:]):
        if nxt.start < prev.end:
            return SpeakerVerdict(False, "片段重叠（抢话）")
    return SpeakerVerdict(True, "")


def attribution_inputs(seg: TranscriptSegment) -> dict:
    """归因输入：显式剥离 speaker 字段（speaker 不参与归因判定）。"""
    return {
        "text": seg.text, "start": seg.start, "end": seg.end,
        # 故意不含 speaker：归因只看数值与口径
    }
