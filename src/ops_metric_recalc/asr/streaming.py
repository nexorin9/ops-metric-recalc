"""流式双通道：在线粗稿实时出字，会后离线精修终稿替换粗稿。

- 粗稿走流式增量（chunk 切分 + 增量解码），离线终稿走整段精修；
- 终稿替换粗稿后差异条目数不得减少（终稿是超集），减少即视为回归失败；
- 粗稿与终稿分别标记版本，写进片段 mode 字段，差异清单只取终稿；
- 断流或超时：粗稿中断时保留已出内容并标「粗稿不完整」，不阻塞整场。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..transcript import TranscriptSegment


@dataclass
class StreamState:
    draft: list[TranscriptSegment] = field(default_factory=list)
    final: list[TranscriptSegment] = field(default_factory=list)
    draft_incomplete: bool = False

    @property
    def active(self) -> list[TranscriptSegment]:
        """差异清单只取终稿；无终稿时用粗稿。"""
        return self.final if self.final else self.draft


def feed_chunk(state: StreamState, chunk: TranscriptSegment) -> None:
    """在线增量：一个 chunk 追加到粗稿。"""
    state.draft.append(chunk)


def mark_draft_incomplete(state: StreamState) -> None:
    """断流/超时：保留已出粗稿并标不完整。"""
    state.draft_incomplete = True


def replace_with_final(state: StreamState, final: list[TranscriptSegment]) -> bool:
    """终稿替换粗稿；若终稿条目数少于粗稿视为回归失败，拒绝替换返回 False。

    注：条目数这里按「片段覆盖的数值条目」粗略以片段数代理；真实场景用抽取后的
    差异条目数。终稿是超集的不变量在 tests 里用构造数据验证。
    """
    if len(final) < len(state.draft):
        return False
    state.final = [with_mode(s, "final") for s in final]
    state.draft = [with_mode(s, "draft") for s in state.draft]
    return True


def with_mode(seg: TranscriptSegment, mode: str) -> TranscriptSegment:
    """mode 标注写进片段 origin 字段（避免改 frozen dataclass 结构）。"""
    return TranscriptSegment(
        start=seg.start, end=seg.end, text=seg.text, speaker=seg.speaker,
        timestamp=seg.timestamp, origin=f"{seg.origin}|{mode}",
    )
