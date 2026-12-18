"""片段落盘 + 时间戳单调性不变量：乱序片段标 unanchored，不进复算。

证据锚点必须可信：时间戳起点必须落在前一片段终点之后，否则该片段标
unanchored，不参与复算与四元组抽取，并在运行摘要里报 unanchored 条数。
text_range 与 quote 互校：证据原话可由时间窗在原文字符上精确截回。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..transcript import TranscriptSegment, RejectedSegment


@dataclass
class SegmentCheck:
    kept: list[TranscriptSegment] = field(default_factory=list)
    unanchored: list[RejectedSegment] = field(default_factory=list)

    @property
    def unanchored_count(self) -> int:
        return len(self.unanchored)


def check_monotonic(segments: list[TranscriptSegment]) -> SegmentCheck:
    """时间戳单调性校验：乱序片段标 unanchored，不进复算。"""
    result = SegmentCheck()
    last_end = -1
    for seg in segments:
        if seg.end <= seg.start or seg.start < last_end:
            reason = "时间戳乱序（非单调）" if seg.start < last_end else "时间窗非法"
            result.unanchored.append(RejectedSegment(seg.start, seg.end, seg.text, reason))
            continue
        result.kept.append(seg)
        last_end = seg.end
    return result


def quote_recoverable(seg: TranscriptSegment, quote: str) -> bool:
    """证据原话可由片段文本精确截回（quote 是原文子串）。"""
    return bool(quote) and quote in seg.text


def save_transcript(segments: list[TranscriptSegment], out_dir: Path, meeting_id: str) -> Path:
    """片段落盘 out/<MEETING_ID>/transcript.json，含 start/end/text/timestamp/speaker。"""
    out_dir = Path(out_dir) / meeting_id
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "transcript.json"
    payload = {
        "meeting_id": meeting_id,
        "segments": [
            {
                "start": s.start, "end": s.end, "text": s.text,
                "speaker": s.speaker, "timestamp": list(s.timestamp), "origin": s.origin,
            }
            for s in segments
        ],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path
