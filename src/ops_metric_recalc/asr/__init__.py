"""本地 ASR 流水线（离线权重）。"""

from .pipeline import AsrUnavailableError, MODEL_CONFIGS, build_hotword_string, transcribe_with_automodel

__all__ = ["AsrUnavailableError", "MODEL_CONFIGS", "build_hotword_string", "transcribe_with_automodel"]
