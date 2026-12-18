"""幂等键与重放防护：同一场会重跑不产生第二次写回。

幂等键 = sha256(meeting_id|indicator_code|value|period|caliber_code)，在写回
请求前计算并写入 Idempotency-Key 头。幂等存储（SQLite 表）同键直接返回首次
回执，不再发网络调用。键计算入参与顺序固定，避免不同模块算出不同键。
"""

from __future__ import annotations

import hashlib
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


def idempotency_key(
    meeting_id: str, indicator_code: str, value: float, period: str, caliber_code: str
) -> str:
    """幂等键：入参顺序固定，格式化后取 sha256。"""
    raw = f"{meeting_id}|{indicator_code}|{value}|{period}|{caliber_code}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IdempotencyRecord:
    key: str
    first_receipt: str
    created_at: str


class IdempotencyStore:
    """幂等存储：同键只记一次，返回首次回执。线程安全。"""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS idempotency ("
            "key TEXT PRIMARY KEY, first_receipt TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        self._conn.commit()

    def lookup(self, key: str) -> IdempotencyRecord | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT key, first_receipt, created_at FROM idempotency WHERE key=?", (key,)
            ).fetchone()
        if row is None:
            return None
        return IdempotencyRecord(*row)

    def record(self, key: str, receipt: str) -> IdempotencyRecord:
        """记录首次回执；同键已存在则直接返回既有记录（不覆盖）。

        注意：不复用 :meth:`lookup`（它也要拿 _lock，而普通 Lock 不可重入会死锁），
        直接在已持有的锁内查表。
        """
        with self._lock:
            row = self._conn.execute(
                "SELECT key, first_receipt, created_at FROM idempotency WHERE key=?", (key,)
            ).fetchone()
            if row is not None:
                return IdempotencyRecord(*row)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._conn.execute(
                "INSERT OR IGNORE INTO idempotency (key, first_receipt, created_at) VALUES (?,?,?)",
                (key, receipt, now),
            )
            self._conn.commit()
        return IdempotencyRecord(key, receipt, now)

    def close(self) -> None:
        self._conn.close()
