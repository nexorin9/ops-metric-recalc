"""T45 验收：勾选与批量提交、含失败条目的批量提交、412 弹层、未签认拦截。"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from ops_metric_recalc.ui.discrepancy_model import DiscrepancyModel
from ops_metric_recalc.ui.main_window import MainWindow
from ops_metric_recalc.ui.theme import apply_theme
from ops_metric_recalc.ui.writeback_ui import (
    batch_check,
    check_item,
    conflict_view_from,
    mark_rejections,
    resubmit_if_mine,
)
from ops_metric_recalc.writeback.conflict import handle_412
from ui_fixtures import make_entries

try:
    from ui_fixtures import make_entries
except ImportError:  # pragma: no cover
    from tests.ui_fixtures import make_entries  # type: ignore  # noqa: E402


@pytest.fixture(scope="session")
def app() -> QApplication:
    instance = QApplication.instance() or QApplication(["ui-writeback-test"])
    apply_theme(instance, "light")
    return instance


# ── 未签认拦截 ─────────────────────────────────────────────────────
def test_unsigned_item_cannot_be_checked() -> None:
    model = DiscrepancyModel()
    entry = make_entries(1, signed=False)[0]
    model.set_entries([entry])
    index = model.index(0, 0)
    flags = model.flags(index)
    assert not flags & Qt.ItemFlag.ItemIsUserCheckable
    assert model.setData(index, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole) is False
    assert entry.checked is False


def test_signed_item_can_be_checked() -> None:
    model = DiscrepancyModel()
    entry = make_entries(1, signed=True)[0]
    model.set_entries([entry])
    index = model.index(0, 0)
    assert model.flags(index) & Qt.ItemFlag.ItemIsUserCheckable
    assert model.setData(index, Qt.CheckState.Checked, Qt.ItemDataRole.CheckStateRole) is True
    assert entry.checked is True


# ── 前置校验逐条 ───────────────────────────────────────────────────
def test_check_item_missing_anchor() -> None:
    entry = make_entries(1, checked=True, with_anchor=False)[0]
    result = check_item(entry)
    assert result.passed is False
    assert "anchor" in result.missing
    assert "证据锚点" in "".join(result.messages)


def test_check_item_missing_human_check() -> None:
    entry = make_entries(1, checked=False)[0]
    result = check_item(entry)
    assert "human_check" in result.missing


def test_batch_check_keeps_failures_in_place() -> None:
    good = make_entries(1, checked=True)[0]
    bad = make_entries(1, checked=True, with_anchor=False)[0]
    bad.item_id = "TEST-BAD-001"
    result = batch_check([good, bad])
    assert result.accepted == [good.item_id]
    assert len(result.rejected) == 1
    assert result.rejected[0].item_id == bad.item_id


def test_mark_rejections_shows_messages() -> None:
    model = DiscrepancyModel()
    bad = make_entries(1, checked=True, with_anchor=False)[0]
    model.set_entries([bad])
    result = batch_check([bad])
    mark_rejections(model, result.rejected)
    assert bad.precheck_messages  # 缺项文案留在原位


# ── 主按钮接线 ─────────────────────────────────────────────────────
def test_writeback_button_enabled_only_when_checked(app: QApplication) -> None:
    window = MainWindow()
    try:
        window.set_entries(make_entries(2))
        assert window.writeback_button.isEnabled() is False
        window.model.setData(window.model.index(0, 0), Qt.CheckState.Checked,
                             Qt.ItemDataRole.CheckStateRole)
        # 勾选后需刷新按钮态（真实交互由 dataChanged 驱动；这里直接调同步函数）
        window._sync_writeback_enabled()
        assert window.writeback_button.isEnabled() is True
    finally:
        window.close()


def test_submit_writeback_runs_precheck(app: QApplication) -> None:
    window = MainWindow()
    try:
        entries = make_entries(2, checked=True)
        window.set_entries(entries)
        result = window.submit_writeback()
        assert len(result.accepted) == 2
        assert result.all_passed is True
    finally:
        window.close()


# ── 412 冲突 ───────────────────────────────────────────────────────
def test_conflict_view_and_resubmit() -> None:
    view = handle_412(1, 2, "R1", "R2", 10.0, 11.0)
    payload = conflict_view_from(view)
    assert payload["my_version"] == 1 and payload["server_version"] == 2
    assert resubmit_if_mine("mine", 2, 1) == 3
    assert resubmit_if_mine("server", 2, 1) == 2
