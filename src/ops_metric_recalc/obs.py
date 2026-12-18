"""结构化运行日志 + 错误码 + 运行摘要。

一行一事件：ts / level / stage / code / endpoint / meeting_id / item_id / duration_ms。
分步进度事件：转写中 → 抽取中 → 复算中 → 写回中，供状态条与加载态消费。
运行摘要：一场会的各步耗时与五类计数（成功 / 拒判 / 取数失败 / unanchored / 写回）。

**敏感信息脱敏**：凭据值、录音路径里的患者可识别部分一律不写日志；只记标识与
环境变量名（如 ``OPS_API_TOKEN=<set>``）。日志落 logs/，单文件滚动，发布前清理。
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

#: 可枚举日志级别
LEVELS = ("DEBUG", "INFO", "WARN", "ERROR")

#: 可枚举错误码（与 error_policy 的处置对齐）
ERROR_CODES = (
    "AUTH_FAILED",          # 401/403
    "RATE_LIMIT",           # 429
    "SERVER_5XX",           # 5xx 耗尽重试
    "TIMEOUT",              # 读超时
    "SCHEMA_INVALID",       # 结构校验失败
    "ANCHOR_UNRELIABLE",    # 锚点不可信
    "TIMESTAMP_DISORDER",   # 时间戳乱序
    "AUDIO_UNAVAILABLE",    # 音频不可用
    "WRITE_CONFLICT_412",   # 乐观并发冲突
    "MODEL_DEGRADED",       # 模型不可达降级
    "PRECHECK_FAILED",      # 写回前置校验失败
)

#: 分步进度
STAGES = ("转写中", "抽取中", "复算中", "写回中")

#: 凭据变量名（值须脱敏）
CREDENTIAL_KEYS = (
    "OPS_API_TOKEN", "FIN_API_TOKEN", "OA_API_TOKEN", "OPS_DB_PASSWORD",
    "MODEL_API_KEY",
)

#: 患者可识别片段（住院号 / 身份证 / 患者标识）的路径段模式
_PATIENT_ID_RE = re.compile(r"(?:住院号|身份证|患者)[-_=]?\d{6,}")


def redact(text: str) -> str:
    """脱敏：凭据字面值与患者可识别路径段一律替换为占位。"""
    out = text
    for key in CREDENTIAL_KEYS:
        value = os.environ.get(key, "")
        if value:
            out = out.replace(value, f"{key}=<redacted>")
    out = _PATIENT_ID_RE.sub("<patient-id-redacted>", out)
    out = re.sub(r"(Bearer\s+)\S+", r"\1<redacted>", out, flags=re.I)
    return out


@dataclass(frozen=True)
class LogEvent:
    """一行结构化事件。"""

    ts: str
    level: str
    stage: str
    code: str
    endpoint: str = ""
    meeting_id: str = ""
    item_id: str = ""
    duration_ms: int = 0
    message: str = ""

    def to_line(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


class RunLogger:
    """结构化日志器：落 logs/ 目录，单文件滚动。"""

    def __init__(self, log_dir: str | Path | None = None, max_bytes: int = 2_000_000) -> None:
        self.log_dir = Path(log_dir) if log_dir else Path.cwd() / "logs"
        self.max_bytes = max_bytes
        self.events: list[LogEvent] = []

    def emit(
        self,
        level: str,
        stage: str,
        code: str,
        *,
        endpoint: str = "",
        meeting_id: str = "",
        item_id: str = "",
        duration_ms: int = 0,
        message: str = "",
    ) -> LogEvent:
        if level not in LEVELS:
            raise ValueError(f"未知日志级别：{level}")
        if code and code not in ERROR_CODES and code not in ("OK", "STAGE_DONE", "RUN_SUMMARY"):
            raise ValueError(f"未知错误码：{code}")
        event = LogEvent(
            ts=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            level=level, stage=stage, code=code,
            endpoint=redact(endpoint), meeting_id=meeting_id, item_id=item_id,
            duration_ms=duration_ms, message=redact(message),
        )
        self.events.append(event)
        self._write(event)
        return event

    def _write(self, event: LogEvent) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        path = self.log_dir / "run.jsonl"
        if path.exists() and path.stat().st_size >= self.max_bytes:
            path.replace(path.with_suffix(".1.jsonl"))
        with path.open("a", encoding="utf-8") as handle:
            handle.write(event.to_line() + "\n")

    def stage(self, stage: str, meeting_id: str = "", duration_ms: int = 0) -> LogEvent:
        """分步进度事件（转写中 → 抽取中 → 复算中 → 写回中）。"""
        if stage not in STAGES:
            raise ValueError(f"未知步骤：{stage}")
        return self.emit("INFO", stage, "STAGE_DONE", meeting_id=meeting_id,
                         duration_ms=duration_ms, message=f"{stage}完成")


@dataclass
class RunSummary:
    """一场会的运行摘要（数字须与实际条数一致）。"""

    meeting_id: str
    stage_duration_ms: dict[str, int] = field(default_factory=dict)
    success_count: int = 0
    rejected_count: int = 0
    fetch_failed_count: int = 0
    unanchored_count: int = 0
    writeback_count: int = 0

    def as_event(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["level"] = "INFO"
        payload["stage"] = "汇总"
        payload["code"] = "RUN_SUMMARY"
        return payload

    @property
    def total_ms(self) -> int:
        return sum(self.stage_duration_ms.values())
