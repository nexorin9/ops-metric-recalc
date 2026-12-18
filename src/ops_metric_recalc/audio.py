"""音频接入：把会议机录音统一解码为 16k 单声道 s16le，并给出能量包络。

解码参数沿用源产品的服务端接收链（ffmpeg → s16le / pcm_s16le / ac=1 / ar=16000），
只是把「上传落盘」换成「投递目录取文件」。ffmpeg 不可用时退到标准库 wave 解码
PCM wav；其余容器显式报「需要 ffmpeg 解码」，不抛未捕获异常。

能量包络用于交叉校验转写片段的时间窗：片段落在静音处说明锚点不可信，
该片段被拒收，不进复算。
"""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import wave
from dataclasses import dataclass
from pathlib import Path

TARGET_SAMPLE_RATE = 16000
FRAME_MS = 20
SILENCE_DB = -120.0


class AudioDecodeError(RuntimeError):
    """音频不可用：格式不支持 / 文件损坏 / 解码器缺失。"""


@dataclass(frozen=True)
class DecodedAudio:
    """解码后的单声道 16k 音频。"""

    sample_rate: int
    duration_ms: int
    pcm: bytes  # s16le 单声道
    source_format: str
    decoder: str

    def energy_db(self, frame_ms: int = FRAME_MS) -> list[float]:
        """逐帧 RMS（dBFS），用于语音活动粗判。"""
        hop = max(1, int(self.sample_rate * frame_ms / 1000))
        frames: list[float] = []
        for offset in range(0, len(self.pcm), hop * 2):
            chunk = self.pcm[offset : offset + hop * 2]
            count = len(chunk) // 2
            if count == 0:
                break
            values = struct.unpack("<%dh" % count, chunk)
            rms = math.sqrt(sum(v * v for v in values) / count)
            frames.append(20 * math.log10(rms / 32768.0) if rms > 0 else SILENCE_DB)
        return frames

    def rms_db_in(self, start_ms: int, end_ms: int) -> float:
        """区间平均能量（dBFS）；区间非法或无采样返回 -120。"""
        if end_ms <= start_ms:
            return SILENCE_DB
        start = max(0, int(start_ms * self.sample_rate / 1000))
        end = min(len(self.pcm) // 2, int(end_ms * self.sample_rate / 1000))
        if end <= start:
            return SILENCE_DB
        chunk = self.pcm[start * 2 : end * 2]
        count = len(chunk) // 2
        values = struct.unpack("<%dh" % count, chunk)
        rms = math.sqrt(sum(v * v for v in values) / count)
        return 20 * math.log10(rms / 32768.0) if rms > 0 else SILENCE_DB

    def speech_ratio(self, start_ms: int, end_ms: int, floor_db: float = -45.0) -> float:
        """区间内有语音能量的帧占比。"""
        frames = self.energy_db()
        if not frames:
            return 0.0
        first = max(0, int(start_ms / FRAME_MS))
        last = min(len(frames), max(first + 1, int(end_ms / FRAME_MS)))
        window = frames[first:last]
        if not window:
            return 0.0
        return sum(1 for level in window if level >= floor_db) / len(window)


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _decode_with_ffmpeg(path: Path) -> DecodedAudio:
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(path),
        "-f", "s16le", "-acodec", "pcm_s16le", "-ac", "1", "-ar", str(TARGET_SAMPLE_RATE), "-",
    ]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", errors="replace").strip()[:400]
        raise AudioDecodeError(f"ffmpeg 解码失败：{detail or '未提供错误信息'}")
    pcm = proc.stdout
    if not pcm:
        raise AudioDecodeError("音频不可用：解码结果为空")
    return DecodedAudio(
        sample_rate=TARGET_SAMPLE_RATE,
        duration_ms=int(len(pcm) / 2 / TARGET_SAMPLE_RATE * 1000),
        pcm=pcm,
        source_format=path.suffix.lstrip(".").lower() or "wav",
        decoder="ffmpeg",
    )


def _to_mono(samples: list[int], channels: int) -> list[int]:
    if channels == 1:
        return samples
    out: list[int] = []
    for i in range(0, len(samples) - channels + 1, channels):
        out.append(sum(samples[i : i + channels]) // channels)
    return out


def _resample(samples: list[int], src_rate: int, dst_rate: int) -> list[int]:
    if src_rate == dst_rate or not samples:
        return samples
    try:  # 优先用标准库加速（3.13 起已移除，故包在 try 里）
        import audioop  # type: ignore

        raw = struct.pack("<%dh" % len(samples), *samples)
        converted, _ = audioop.ratecv(raw, 2, 1, src_rate, dst_rate, None)
        return list(struct.unpack("<%dh" % (len(converted) // 2), converted))
    except Exception:
        pass
    out_len = max(1, int(len(samples) * dst_rate / src_rate))
    ratio = src_rate / dst_rate
    out: list[int] = []
    for i in range(out_len):
        pos = i * ratio
        i0 = int(pos)
        frac = pos - i0
        i1 = min(i0 + 1, len(samples) - 1)
        out.append(int(samples[i0] * (1 - frac) + samples[i1] * frac))
    return out


def _decode_pcm_wav(path: Path) -> DecodedAudio:
    try:
        with wave.open(str(path), "rb") as wf:
            channels = wf.getnchannels()
            width = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.getnframes()
            raw = wf.readframes(frames)
    except wave.Error as exc:
        raise AudioDecodeError(f"音频不可用（文件损坏或不是 PCM wav）：{exc}") from exc
    except OSError as exc:
        raise AudioDecodeError(f"音频不可用（文件读不出）：{exc}") from exc
    if width != 2:
        raise AudioDecodeError(f"音频不可用：仅支持 16bit PCM wav（当前 {width * 8} bit）")
    samples = list(struct.unpack("<%dh" % (len(raw) // 2), raw))
    mono = _to_mono(samples, channels)
    resampled = _resample(mono, rate, TARGET_SAMPLE_RATE)
    pcm = struct.pack("<%dh" % len(resampled), *resampled)
    return DecodedAudio(
        sample_rate=TARGET_SAMPLE_RATE,
        duration_ms=int(len(resampled) / TARGET_SAMPLE_RATE * 1000),
        pcm=pcm,
        source_format="wav",
        decoder="stdlib-wave",
    )


def decode_audio(path: Path) -> DecodedAudio:
    """统一解码入口：ffmpeg 优先，退到标准库 wav，其余显式报错。"""
    path = Path(path)
    if not path.is_file():
        raise AudioDecodeError(f"音频不可用：文件不存在 {path.name}")
    if path.stat().st_size == 0:
        raise AudioDecodeError(f"音频不可用：文件为空 {path.name}")
    suffix = path.suffix.lower()
    if ffmpeg_available():
        return _decode_with_ffmpeg(path)
    if suffix == ".wav":
        return _decode_pcm_wav(path)
    raise AudioDecodeError(f"音频不可用：{suffix} 需要 ffmpeg 解码（本机未安装 ffmpeg）")
