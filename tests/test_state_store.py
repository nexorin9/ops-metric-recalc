"""T48 验收：合法/非法迁移、重启续跑、写回前状态不一致被拒、模型不自动进确认。"""

from __future__ import annotations

import pytest

from ops_metric_recalc.state_store import (
    ALLOWED_TRANSITIONS,
    StateError,
    StateStore,
    can_transition,
)


def test_chain_is_directional() -> None:
    assert can_transition("已抽取", "待复核")
    assert can_transition("待复核", "已确认")
    assert can_transition("已确认", "已写回")
    assert not can_transition("已抽取", "已写回")
    assert not can_transition("已确认", "待复核")


def test_model_output_cannot_register_confirmed(tmp_path) -> None:
    store = StateStore(tmp_path / "state.db")
    with pytest.raises(StateError):
        store.register_item("X", "M", state="已确认")
    with pytest.raises(StateError):
        store.register_item("X", "M", state="已写回")
    store.close()


def test_legal_transition_chain(tmp_path) -> None:
    store = StateStore(tmp_path / "state.db")
    store.register_item("X", "M")
    assert store.state_of("X") == "已抽取"
    assert store.transition("X", "待复核") is True
    assert store.transition("X", "已确认") is True
    assert store.advance_by_receipt("X", "R1", "M") is True
    assert store.state_of("X") == "已写回"
    store.close()


def test_illegal_transition_rejected_and_audited(tmp_path) -> None:
    store = StateStore(tmp_path / "state.db")
    store.register_item("X", "M")
    assert store.transition("X", "已写回") is False  # 非法跳跃
    assert store.state_of("X") == "已抽取"
    audit = store.audit_rows()
    assert any(a["outcome"] == "rejected" for a in audit)
    store.close()


def test_resume_point_survives_restart(tmp_path) -> None:
    db = tmp_path / "state.db"
    store = StateStore(db)
    store.register_meeting("M")
    store.set_session_step("M", "复算", cursor=17)
    assert store.resume_point("M") == ("复算", 17)
    store.close()
    reopened = StateStore(db)  # 重启：从库里读，不靠内存
    assert reopened.resume_point("M") == ("复算", 17)
    reopened.close()


def test_writeback_state_mismatch_rejected(tmp_path) -> None:
    store = StateStore(tmp_path / "state.db")
    store.register_item("X", "M")
    store.transition("X", "待复核")
    with pytest.raises(StateError, match="状态不一致"):
        store.assert_state_for_writeback("X", "已确认")
    store.close()


def test_item_count_before_after_restart(tmp_path) -> None:
    db = tmp_path / "state.db"
    store = StateStore(db)
    for i in range(5):
        store.register_item(f"X{i}", "M")
    store.close()
    reopened = StateStore(db)
    assert reopened.item_count() == 5
    reopened.close()
