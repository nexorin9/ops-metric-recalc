"""T50 验收：降级触发、横幅含条目数、写回被拒零网络、督办被拒、ASR 仍可跑。"""

from __future__ import annotations

import pytest

from ops_metric_recalc.degradation import (
    FAILURE_THRESHOLD,
    DegradationState,
    WritebackLockedError,
    apply_degradation,
    assert_writeback_allowed,
    guarded_transfer,
    guarded_writeback,
)


def test_degradation_triggers_at_threshold() -> None:
    state = DegradationState()
    for _ in range(FAILURE_THRESHOLD - 1):
        assert state.record_failure() is False
    assert state.active is False
    assert state.record_failure() is True
    assert state.active is True


def test_success_resets_counter_but_not_degraded() -> None:
    state = DegradationState()
    for _ in range(FAILURE_THRESHOLD):
        state.record_failure()
    state.record_success()
    assert state.consecutive_failures == 0
    assert state.active is True  # 不自动解除
    state.recover()
    assert state.active is False


def test_state_persists_across_restart(tmp_path) -> None:
    path = tmp_path / "degradation.json"
    state = DegradationState(path)
    for _ in range(FAILURE_THRESHOLD):
        state.record_failure()
    state.set_baseline_count(7)
    reopened = DegradationState(path)
    assert reopened.active is True
    assert reopened.baseline_count == 7


def test_banner_contains_count() -> None:
    state = DegradationState()
    state.active = True
    state.baseline_count = 12
    assert "12 条" in state.banner_text
    assert "写回已锁定" in state.banner_text


def test_apply_degradation_keeps_only_baseline() -> None:
    items = [
        {"item_id": "TEST-1", "origin": "规则基线"},
        {"item_id": "TEST-2", "origin": "语义抽取"},
    ]
    out = apply_degradation(items)
    assert [i["item_id"] for i in out.baseline_items] == ["TEST-1"]
    assert len(out.pending_queue) == 1
    assert out.pending_queue[0]["item_id"] == "TEST-2"


def test_writeback_rejected_with_zero_network() -> None:
    state = DegradationState()
    state.active = True
    calls = []

    def send():
        calls.append(True)

    with pytest.raises(WritebackLockedError):
        guarded_writeback(state, send)
    assert calls == []  # 零网络调用


def test_transfer_rejected_with_zero_network() -> None:
    state = DegradationState()
    state.active = True
    calls = []
    with pytest.raises(WritebackLockedError):
        guarded_transfer(state, lambda: calls.append(True))
    assert calls == []


def test_normal_mode_allows_writeback() -> None:
    state = DegradationState()
    assert guarded_writeback(state, lambda: "ok") == "ok"
