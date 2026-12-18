"""审计 JSONL 完整链：复算留痕 → 写回回执，可按 meeting_id + start_ms 反查。

内审与飞检回查要的是「哪场会、哪一分钟、谁确认的」这一条链：

* ``audit/recalc-ledger.jsonl``：每条差异一行，含成分值快照、口径版本前后值、
  证据锚点、置信度、origin（任务 1 已产出首版，本模块统一追加入口）；
* ``audit/caliber-receipts.jsonl``：与 writeback.receipts 的回执链对齐；
* 反查：``(meeting_id, start_ms)`` 返回该场会该分钟的全部留痕；``indicator_code``
  查口径变更史。留痕只追加不修改，跨场会同一指标按时间排序。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class RecalcTrace:
    """一条复算留痕。"""

    meeting_id: str
    indicator_code: str
    start_ms: int | None
    component_snapshot: dict[str, Any] = field(default_factory=dict)
    caliber_version_before: int = 0
    caliber_version_after: int = 0
    evidence_quote: str = ""
    evidence_start_ms: int | None = None
    confidence: float = 0.0
    origin: str = ""
    confirmed_by: str = ""
    ts: str = field(default_factory=_now)

    def as_line(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


class AuditChain:
    """只追加的审计链。"""

    def __init__(self, audit_dir: str | Path) -> None:
        self.audit_dir = Path(audit_dir)
        self.audit_dir.mkdir(parents=True, exist_ok=True)
        self.recalc_path = self.audit_dir / "recalc-ledger.jsonl"
        self.receipts_path = self.audit_dir / "caliber-receipts.jsonl"

    def append_recalc(self, trace: RecalcTrace) -> None:
        with self.recalc_path.open("a", encoding="utf-8") as handle:
            handle.write(trace.as_line() + "\n")

    def append_receipt(self, receipt: dict[str, Any]) -> None:
        """与 writeback.receipts 的回执字典对齐追加。"""
        line = json.dumps(receipt, ensure_ascii=False)
        with self.receipts_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    @staticmethod
    def _read(path: Path) -> list[dict[str, Any]]:
        if not path.is_file():
            return []
        rows: list[dict[str, Any]] = []
        for raw in path.read_text(encoding="utf-8").splitlines():
            if not raw.strip():
                continue
            try:
                rows.append(json.loads(raw))
            except ValueError:
                continue  # 半行（写入中断）跳过，不阻塞回查
        return rows

    def query_by_anchor(
        self, meeting_id: str, start_ms: int
    ) -> list[dict[str, Any]]:
        """按 (meeting_id, start_ms) 反查该场会该分钟的全部复算留痕。"""
        rows = self._read(self.recalc_path)
        matched = [
            row for row in rows
            if row.get("meeting_id") == meeting_id
            and row.get("start_ms") == start_ms
        ]
        return sorted(matched, key=lambda row: str(row.get("ts", "")))

    def query_full_chain(self, meeting_id: str, start_ms: int) -> dict[str, list]:
        """反查从复算到回执的完整链路（同一分钟）。"""
        return {
            "recalc": self.query_by_anchor(meeting_id, start_ms),
            "receipts": [
                row for row in self._read(self.receipts_path)
                if row.get("meeting_id") == meeting_id
                and row.get("start_ms") == start_ms
            ],
        }

    def caliber_history(self, indicator_code: str) -> list[dict[str, Any]]:
        """按 indicator_code 查口径变更史，跨场会按时间排序。"""
        rows = [
            row for row in self._read(self.recalc_path)
            if row.get("indicator_code") == indicator_code
        ]
        return sorted(rows, key=lambda row: str(row.get("ts", "")))

    @property
    def recalc_count(self) -> int:
        return len(self._read(self.recalc_path))

    def line_count(self, which: str = "recalc") -> int:
        path = {"recalc": self.recalc_path, "receipts": self.receipts_path}.get(which)
        if path is None:
            raise ValueError(f"未知链：{which}")
        return len(self._read(path))
