"""SQLite 状态链持久化 + 重启续跑 / 断点续跑。

差异条目的状态链：已抽取 → 待复核 →（已确认 | 已驳回）→ 已写回。
只有这个方向合法，任何跳跃（尤其模型输出直接进「已确认 / 已写回」）都被拒并记审计。
会话级进度（跑到哪一步、处理到哪条）写进库，不靠内存，重启后接着走。

**模型边界**：模型的输出只落到「待复核」，永不自动进「已确认 / 已写回」——
这两态只能由写回成功回执驱动（见 :func:`advance_by_receipt`）。
"""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

#: 状态链（顺序即合法迁移方向）
STATE_CHAIN: tuple[str, ...] = ("已抽取", "待复核", "已确认", "已驳回", "已写回")

#: 合法迁移边（from → 允许的 to 集合）。已确认/已驳回都只进已写回。
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "已抽取": frozenset({"待复核"}),
    "待复核": frozenset({"已确认", "已驳回"}),
    "已确认": frozenset({"已写回"}),
    "已驳回": frozenset(),
    "已写回": frozenset(),
}

#: 会话步骤（断点续跑的游标）
SESSIONS_STEPS: tuple[str, ...] = ("转写", "抽取", "复算", "写回")


class StateError(RuntimeError):
    """非法状态迁移 / 状态不一致。"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def can_transition(current: str, target: str) -> bool:
    """状态迁移是否合法（查表，不猜）。"""
    return target in ALLOWED_TRANSITIONS.get(current, frozenset())


class StateStore:
    """五类最小表：会议 / 片段 / 差异条目 / 口径版本 / 回执 + 会话游标 + 审计。"""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meetings (
                    meeting_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS segments (
                    meeting_id TEXT NOT NULL,
                    start_ms INTEGER NOT NULL,
                    end_ms INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    PRIMARY KEY (meeting_id, start_ms)
                );
                CREATE TABLE IF NOT EXISTS items (
                    item_id TEXT PRIMARY KEY,
                    meeting_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    payload TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS caliber_versions (
                    code TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    signed_by TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (code, version)
                );
                CREATE TABLE IF NOT EXISTS receipts (
                    receipt_id TEXT PRIMARY KEY,
                    item_id TEXT NOT NULL,
                    meeting_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    meeting_id TEXT PRIMARY KEY,
                    step TEXT NOT NULL,
                    cursor INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS state_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    from_state TEXT NOT NULL,
                    to_state TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT ''
                );
                """
            )

    # ── 会议 / 条目登记 ────────────────────────────────────────────
    def register_meeting(self, meeting_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO meetings(meeting_id, state, created_at) VALUES (?,?,?)",
                (meeting_id, "已抽取", _now()),
            )
            self._conn.execute(
                "INSERT OR IGNORE INTO sessions(meeting_id, step, cursor, updated_at) VALUES (?,?,?,?)",
                (meeting_id, "转写", 0, _now()),
            )

    def register_item(self, item_id: str, meeting_id: str, *, state: str = "已抽取",
                      payload: dict[str, Any] | None = None) -> None:
        """登记条目。注意：允许的最高初始态是「待复核」（模型输出），不接受已确认/已写回。"""
        if state not in STATE_CHAIN:
            raise StateError(f"未知状态：{state}")
        if state in {"已确认", "已写回"}:
            raise StateError("模型输出不得直接登记为已确认/已写回，须经人工与写回回执")
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO items(item_id, meeting_id, state, payload, updated_at) "
                "VALUES (?,?,?,?,?)",
                (item_id, meeting_id, state, json.dumps(payload or {}, ensure_ascii=False), _now()),
            )

    # ── 状态迁移 ────────────────────────────────────────────────────
    def state_of(self, item_id: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT state FROM items WHERE item_id=?", (item_id,)).fetchone()
        return str(row["state"]) if row else None

    def transition(self, item_id: str, target: str, *, reason: str = "") -> bool:
        """合法迁移才执行；非法迁移被拒并记审计，返回 False。"""
        current = self.state_of(item_id)
        if current is None:
            self._audit(item_id, "不存在", target, "rejected", "条目不存在")
            raise StateError(f"条目不存在：{item_id}")
        if not can_transition(current, target):
            self._audit(item_id, current, target, "rejected", reason or "非法状态迁移")
            return False
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE items SET state=?, updated_at=? WHERE item_id=?",
                (target, _now(), item_id),
            )
        self._audit(item_id, current, target, "accepted", reason)
        return True

    def advance_by_receipt(self, item_id: str, receipt_id: str, meeting_id: str) -> bool:
        """写回回执驱动：只有「已确认」条目能进「已写回」，并登记回执。"""
        ok = self.transition(item_id, "已写回", reason=f"回执 {receipt_id}")
        if ok:
            with self._lock, self._conn:
                self._conn.execute(
                    "INSERT OR IGNORE INTO receipts(receipt_id, item_id, meeting_id, created_at) "
                    "VALUES (?,?,?,?)",
                    (receipt_id, item_id, meeting_id, _now()),
                )
        return ok

    def assert_state_for_writeback(self, item_id: str, expected: str = "已确认") -> None:
        """写回前从库里读当前状态，与界面期望不一致时拒绝。"""
        current = self.state_of(item_id)
        if current != expected:
            raise StateError(
                f"写回前状态不一致：{item_id} 库内为 {current}，界面期望 {expected}"
            )

    def _audit(self, item_id: str, source: str, target: str, outcome: str, reason: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO state_audit(ts, item_id, from_state, to_state, outcome, reason) "
                "VALUES (?,?,?,?,?,?)",
                (_now(), item_id, source, target, outcome, reason),
            )

    # ── 断点续跑 ────────────────────────────────────────────────────
    def set_session_step(self, meeting_id: str, step: str, cursor: int = 0) -> None:
        if step not in SESSIONS_STEPS:
            raise StateError(f"未知会话步骤：{step}")
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO sessions(meeting_id, step, cursor, updated_at) "
                "VALUES (?,?,?,?)",
                (meeting_id, step, cursor, _now()),
            )

    def resume_point(self, meeting_id: str) -> tuple[str, int]:
        """重启后从库里读最后一步与游标，不靠内存。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT step, cursor FROM sessions WHERE meeting_id=?", (meeting_id,)
            ).fetchone()
        if row is None:
            return ("转写", 0)
        return (str(row["step"]), int(row["cursor"]))

    def item_count(self, meeting_id: str | None = None) -> int:
        with self._lock:
            if meeting_id is None:
                row = self._conn.execute("SELECT COUNT(*) AS n FROM items").fetchone()
            else:
                row = self._conn.execute(
                    "SELECT COUNT(*) AS n FROM items WHERE meeting_id=?", (meeting_id,)
                ).fetchone()
        return int(row["n"])

    def audit_rows(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._conn.execute(
                "SELECT * FROM state_audit ORDER BY id"
            ).fetchall()]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
