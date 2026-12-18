"""投递目录监听：扫描 meeting-inbox/<MEETING_ID>/、文件名脱敏检查、单场失败不中断整批。

会议录音进入产品的方式：扫描投递目录，识别录音 / 别名表 / 参会名单 / 可选议程
四类文件，缺文件时显式报缺哪一项。文件名含住院号 / 姓名 / 身份证样式串时
标「文件名含可识别信息」并拒收。批量跑多场会时，某场失败只标该场并保留原文件，
其余场次照常产出。会议队列按目录 mtime 排序展示待处理场次。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

RECORDING_SUFFIXES = (".wav", ".mp3", ".m4a", ".flac", ".pcm")
REQUIRED_FILES = ("recording", "indicator-aliases.xlsx")
OPTIONAL_FILES = ("attendees.xlsx", "agenda.xlsx")

# 文件名里疑似可识别信息的样式（住院号 8+ 位数字、身份证 15/18 位、姓名+住院号）
_ID_PATTERNS = (
    re.compile(r"\d{15,18}[Xx]?"),        # 身份证
    re.compile(r"(住院号|门诊号|身份证|患者)[_\-]?\d+"),  # 显式标识 + 数字
    re.compile(r"(?<!\d)\d{8,}(?!\d)"),   # 8 位以上连续数字（住院号样式）
)


@dataclass
class MeetingEntry:
    meeting_id: str
    path: Path
    mtime: float
    files: dict[str, Path] = field(default_factory=dict)
    status: str = "待处理"
    reject_reason: str = ""

    @property
    def flagged_identifier(self) -> bool:
        return "文件名含可识别信息" in self.reject_reason


def filename_has_identifier(name: str) -> bool:
    """文件名是否含疑似可识别信息。"""
    return any(p.search(name) for p in _ID_PATTERNS)


def inspect_meeting_dir(meeting_dir: Path) -> MeetingEntry:
    """检查一场会的投递目录：识别四类文件 + 文件名脱敏。"""
    meeting_dir = Path(meeting_dir)
    entry = MeetingEntry(
        meeting_id=meeting_dir.name,
        path=meeting_dir,
        mtime=meeting_dir.stat().st_mtime if meeting_dir.exists() else 0.0,
    )
    if not meeting_dir.is_dir():
        entry.status = "失败"
        entry.reject_reason = "投递目录不存在"
        return entry
    for path in sorted(meeting_dir.iterdir()):
        if path.is_dir():
            continue
        if filename_has_identifier(path.name):
            entry.status = "失败"
            entry.reject_reason = "文件名含可识别信息：" + path.name
            return entry
        suffix = path.suffix.lower()
        if suffix in RECORDING_SUFFIXES and "recording" not in entry.files:
            entry.files["recording"] = path
        elif path.name == "indicator-aliases.xlsx":
            entry.files["aliases"] = path
        elif path.name == "attendees.xlsx":
            entry.files["attendees"] = path
        elif path.name == "agenda.xlsx":
            entry.files["agenda"] = path
        elif "indicator-values" in path.name or suffix in (".xlsx", ".csv"):
            entry.files.setdefault("values", path)
    missing = [name for name in ("recording", "aliases", "values") if name not in entry.files]
    if missing:
        entry.status = "失败"
        entry.reject_reason = "缺少文件：" + "、".join(missing)
    return entry


def scan_inbox(inbox: Path) -> list[MeetingEntry]:
    """扫描投递根目录，按 mtime 排序（待处理在前）。"""
    inbox = Path(inbox)
    if not inbox.is_dir():
        return []
    entries = [inspect_meeting_dir(p) for p in inbox.iterdir() if p.is_dir()]
    return sorted(entries, key=lambda e: (e.status != "待处理", -e.mtime))


def process_batch(inbox: Path, process_one) -> dict:
    """批量跑多场会，单场失败不中断整批。"""
    results = {"ok": [], "failed": []}
    for entry in scan_inbox(inbox):
        if entry.status == "失败":
            results["failed"].append({"meeting_id": entry.meeting_id, "reason": entry.reject_reason})
            continue
        try:
            outcome = process_one(entry)
            results["ok"].append({"meeting_id": entry.meeting_id, "outcome": outcome})
        except Exception as exc:  # noqa: BLE001 - 单场失败不中断
            results["failed"].append({"meeting_id": entry.meeting_id, "reason": str(exc)})
    return results
