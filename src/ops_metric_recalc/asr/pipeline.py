"""本地 ASR：一条命令跑完 VAD 分段 + 识别 + 标点 + 说话人 + 词级时间戳。

调用链沿用源产品的服务端接收链，不重造语音栈：
    配置形状 {model / vad_model / punc_model / spk_model}
        → AutoModel(device=..., disable_update=True, **config)
        → model.generate(input=音频路径, hotword=热词串, batch_size_s=...)
        → 由 sentence_info 组装片段（start / end / text / timestamp / spk）

院内无外网时权重从本地离线目录加载（ASR_MODEL_DIR）。权重不齐或引擎未安装，
显式报缺哪个组件与期望路径，不静默跳过。
"""

from __future__ import annotations

import os
from pathlib import Path

from ..transcript import TranscriptSegment

# 配置形状对齐源产品的模型组合表；本产品默认带说话人分离与标点。
MODEL_CONFIGS: dict[str, dict[str, str]] = {
    "paraformer": {
        "model": "paraformer-zh",
        "vad_model": "fsmn-vad",
        "punc_model": "ct-punc",
        "spk_model": "cam++",
    },
    "sensevoice": {
        "model": "iic/SenseVoiceSmall",
        "vad_model": "fsmn-vad",
    },
}
DEFAULT_PROFILE = "paraformer"
RECORDING_SUFFIXES = (".wav", ".mp3", ".m4a", ".flac", ".pcm")


class AsrUnavailableError(RuntimeError):
    """本地 ASR 不可用：引擎未安装 / 权重不齐 / 模型加载失败。"""


def build_hotword_string(aliases: list[str]) -> str:
    """把指标别名词表拼成空格分隔的热词串（源产品 generate 的 hotword 形参）。"""
    seen: set[str] = set()
    parts: list[str] = []
    for alias in aliases:
        alias = alias.strip()
        if alias and alias not in seen:
            seen.add(alias)
            parts.append(alias)
    return " ".join(parts)


def _find_recording(meeting_dir: Path) -> Path:
    for path in sorted(meeting_dir.iterdir()):
        if path.suffix.lower() in RECORDING_SUFFIXES and not path.name.startswith("."):
            return path
    raise AsrUnavailableError(f"投递目录 {meeting_dir.name} 下没有录音文件（支持 {'/'.join(RECORDING_SUFFIXES)}）")


def _assemble(result: object) -> list[TranscriptSegment]:
    """从 generate() 的返回结果组装片段（优先 sentence_info，其次整体 text+timestamp）。"""
    segments: list[TranscriptSegment] = []
    items = result if isinstance(result, list) else [result]
    for item in items:
        if not isinstance(item, dict):
            continue
        sentence_info = item.get("sentence_info") or []
        if sentence_info:
            for sentence in sentence_info:
                if not isinstance(sentence, dict):
                    continue
                text = str(sentence.get("text", "")).strip()
                if not text:
                    continue
                segments.append(
                    TranscriptSegment(
                        start=int(sentence.get("start", 0)),
                        end=int(sentence.get("end", 0)),
                        text=text,
                        speaker=str(sentence.get("spk", sentence.get("speaker", "spk0"))),
                        timestamp=tuple(int(x) for x in sentence.get("timestamp", []) or []),
                        origin="本地 ASR（AutoModel）",
                    )
                )
            continue
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        stamps = [int(x) for x in item.get("timestamp", []) or []]
        segments.append(
            TranscriptSegment(
                start=stamps[0] if stamps else 0,
                end=stamps[-1] if stamps else 0,
                text=text,
                speaker="spk0",
                timestamp=tuple(stamps),
                origin="本地 ASR（AutoModel）",
            )
        )
    return segments


def transcribe_with_automodel(meeting_dir: Path) -> list[TranscriptSegment]:
    """用本地离线权重跑完整语音流水线，产出带时间戳的片段。"""
    meeting_dir = Path(meeting_dir)
    model_dir = os.environ.get("ASR_MODEL_DIR", "").strip()
    if not model_dir:
        raise AsrUnavailableError("ASR_MODEL_DIR 未配置（本地离线权重目录）")
    model_root = Path(model_dir)
    if not model_root.is_dir():
        raise AsrUnavailableError(f"ASR 权重目录不存在：{model_root}")

    try:
        from funasr import AutoModel  # type: ignore
    except ImportError as exc:
        raise AsrUnavailableError(
            "本机未安装本地 ASR 引擎（funasr），请在离线环境安装并把权重落到 ASR_MODEL_DIR"
        ) from exc

    config = dict(MODEL_CONFIGS[DEFAULT_PROFILE])
    missing = [
        component
        for component in ("vad_model",)
        if not (model_root / config[component]).exists()
        and not any(model_root.glob(f"*{config[component]}*"))
    ]
    if missing:
        raise AsrUnavailableError(
            f"ASR 权重不齐：缺 {', '.join(missing)}，期望路径 {model_root}/<组件名>"
        )

    recording = _find_recording(meeting_dir)
    try:
        model = AutoModel(model=model_dir, disable_update=True, device="cpu", **config)
    except Exception as exc:  # 引擎加载失败的错误码由 doctor 统一展示
        raise AsrUnavailableError(f"本地 ASR 模型加载失败：{exc}") from exc

    hotwords = ""
    alias_file = meeting_dir / "indicator-aliases.xlsx"
    if alias_file.is_file():
        try:
            from ..alias_table import load_alias_table

            hotwords = build_hotword_string([a.alias for a in load_alias_table(alias_file)])
        except Exception:
            hotwords = ""

    generate_kwargs: dict[str, object] = {"input": str(recording), "batch_size_s": 300}
    if hotwords:
        generate_kwargs["hotword"] = hotwords
    result = model.generate(**generate_kwargs)
    return _assemble(result)
