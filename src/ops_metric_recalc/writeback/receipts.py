"""回执与审计链：audit/caliber-receipts.jsonl 与口径版本前后值。

回执记录结构可反查「哪场会、哪一分钟、谁确认的」。写回成功、412 冲突、
幂等命中三种事件各写一行，事件类型可区分；回执只追加不修改（防篡改）。
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class Receipt:
    event: str  # writeback_success / conflict / idempotent_hit / rollback
    meeting_id: str
    indicator_code: str
    caliber_before: int
    caliber_after: int
    evidence_start_ms: int
    evidence_quote: str
    confirmed_by: str
    confirmed_at: str
    server_receipt: str
    idempotency_key: str
    ts: str = ""


class ReceiptLedger:
    """只追加的回执账本。"""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, receipt: Receipt) -> None:
        if not receipt.ts:
            receipt.ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(receipt), ensure_ascii=False) + "\n")

    def all(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [
            json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def query_by_anchor(self, meeting_id: str, start_ms: int) -> list[dict]:
        """按 (meeting_id, start_ms) 反查回执。"""
        return [
            r for r in self.all()
            if r["meeting_id"] == meeting_id and r["evidence_start_ms"] == start_ms
        ]

    def query_by_indicator(self, indicator_code: str) -> list[dict]:
        """按 indicator_code 查全部口径变更史（按 ts 排序）。"""
        rows = [r for r in self.all() if r["indicator_code"] == indicator_code]
        return sorted(rows, key=lambda r: r["ts"])
