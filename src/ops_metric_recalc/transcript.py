"""转写片段装载与锚点交叉校验。

两条来源产出同一种片段结构：
  1. 本地 ASR（`asr.pipeline`，沿用源产品的 AutoModel 调用链）；
  2. 会议系统自带的转写导出稿（`recording.transcript.json`）——
     院内会议系统/会议软件本身就会导出带时间戳的转写稿，这是一条真实的取数形态。

无论哪条来源，片段都要过一道**音频交叉校验**：该时间窗在解码后的音频里
必须有语音能量，否则判为「锚点不可信」并拒收，不进复算、不进差异清单。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .audio import DecodedAudio

SIDECAR_NAME = "recording.transcript.json"
ENERGY_FLOOR_DB = -45.0


class TranscriptError(RuntimeError):
    """转写不可用：来源缺失 / 格式不合法 / 锚点越界。"""


@dataclass(frozen=True)
class TranscriptSegment:
    """一条可寻址片段：时间窗 + 文本 + 说话人参考列。"""

    start: int
    end: int
    text: str
    speaker: str = "spk0"
    timestamp: tuple[int, ...] = ()
    origin: str = "会议系统转写导出"

    @property
    def duration_ms(self) -> int:
        return self.end - self.start


@dataclass
class RejectedSegment:
    """被拒收的片段：原因可追溯，不静默丢弃。"""

    start: int
    end: int
    text: str
    reason: str


@dataclass
class Transcript:
    segments: list[TranscriptSegment] = field(default_factory=list)
    rejected: list[RejectedSegment] = field(default_factory=list)
    source: str = ""

    @property
    def unanchored_count(self) -> int:
        return len(self.rejected)


def _load_sidecar(path: Path) -> tuple[list[TranscriptSegment], str]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TranscriptError(f"转写导出稿不可用：{exc}") from exc
    raw_segments = payload.get("segments")
    if not isinstance(raw_segments, list):
        raise TranscriptError("转写导出稿格式不符：缺少 segments 数组")
    segments: list[TranscriptSegment] = []
    for item in raw_segments:
        try:
            segments.append(
                TranscriptSegment(
                    start=int(item["start"]),
                    end=int(item["end"]),
                    text=str(item.get("text", "")).strip(),
                    speaker=str(item.get("speaker", "spk0")),
                    timestamp=tuple(int(x) for x in item.get("timestamp", []) or []),
                    origin=str(payload.get("source", "会议系统转写导出")),
                )
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise TranscriptError(f"转写导出稿字段不合法：{exc}") from exc
    return segments, str(payload.get("source", "会议系统转写导出"))


def _validate(segments: list[TranscriptSegment], audio: DecodedAudio, energy_floor_db: float) -> Transcript:
    kept: list[TranscriptSegment] = []
    rejected: list[RejectedSegment] = []
    last_end = -1
    for seg in segments:
        if seg.end <= seg.start:
            rejected.append(RejectedSegment(seg.start, seg.end, seg.text, "时间窗非法（end<=start）"))
            continue
        if seg.start < 0 or seg.end > audio.duration_ms + 250:
            rejected.append(RejectedSegment(seg.start, seg.end, seg.text, "锚点越界（超出录音时长）"))
            continue
        if seg.start < last_end:
            rejected.append(RejectedSegment(seg.start, seg.end, seg.text, "时间戳乱序（非单调）"))
            continue
        ratio = audio.speech_ratio(seg.start, seg.end, energy_floor_db)
        if ratio < 0.25:
            rejected.append(RejectedSegment(seg.start, seg.end, seg.text, "锚点不可信（区间内无语音能量）"))
            continue
        kept.append(seg)
        last_end = seg.end
    return Transcript(segments=kept, rejected=rejected)


def load_transcript(
    meeting_dir: Path,
    audio: DecodedAudio,
    *,
    energy_floor_db: float = ENERGY_FLOOR_DB,
) -> Transcript:
    """装载一场会的转写片段并做锚点交叉校验。

    优先用会议系统的转写导出稿；没有时尝试本地 ASR。两条路都拿不到，
    显式报错并给出可执行提示（离线权重目录 / 转写导出稿文件名）。
    """
    meeting_dir = Path(meeting_dir)
    sidecar = meeting_dir / SIDECAR_NAME
    if sidecar.is_file():
        segments, source = _load_sidecar(sidecar)
        result = _validate(segments, audio, energy_floor_db)
        result.source = source
        return result

    from .asr.pipeline import AsrUnavailableError, transcribe_with_automodel

    try:
        segments = transcribe_with_automodel(meeting_dir)
    except AsrUnavailableError as exc:
        raise TranscriptError(
            f"转写不可用：既无 {SIDECAR_NAME}，本地 ASR 也不可用（{exc}）"
        ) from exc
    result = _validate(segments, audio, energy_floor_db)
    result.source = "本地 ASR（AutoModel）"
    return result
