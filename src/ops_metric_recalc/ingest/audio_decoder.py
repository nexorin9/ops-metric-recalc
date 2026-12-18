"""ffmpeg 多格式解码：wav/mp3/m4a 统一到 16k 单声道 + 8k 窄带降级。

在 audio.decode_audio 基础上补：8k 窄带录音显式提示精度下降并下调置信阈值；
格式不支持 / 文件损坏给显式错误码；ffmpeg 缺失时 doctor 报安装提示。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..audio import AudioDecodeError, DecodedAudio, decode_audio, ffmpeg_available

NARROWBAND_RATE = 8000
TARGET_RATE = 16000


@dataclass(frozen=True)
class DecodeOutcome:
    audio: DecodedAudio
    narrowband: bool
    confidence_penalty: float
    warnings: tuple[str, ...]


def decode_with_policy(path) -> DecodeOutcome:
    """解码 + 窄带降级策略。"""
    audio = decode_audio(path)
    warnings: list[str] = []
    narrowband = False
    penalty = 0.0
    if audio.sample_rate <= NARROWBAND_RATE:
        narrowband = True
        penalty = 0.1
        warnings.append("8k 窄带录音，精度下降，置信阈值已下调")
    if audio.decoder == "stdlib-wave":
        warnings.append("ffmpeg 未安装，仅解码 PCM wav；mp3/m4a 需 ffmpeg")
    return DecodeOutcome(audio, narrowband, penalty, tuple(warnings))


def doctor_decoder() -> dict:
    """解码器自检结论（供 doctor 子命令）。"""
    return {
        "ffmpeg": ffmpeg_available(),
        "pcm_wav": True,
        "hint": "" if ffmpeg_available() else "安装 ffmpeg 以支持 mp3/m4a 解码",
    }
