"""T46 验收：空 / 错 / 加载 / 锁死四态各有内容与下一步动作；禁用态用 Disabled 角色。"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from ops_metric_recalc.ui.main_window import UI_MODES, MainWindow
from ops_metric_recalc.ui.theme import apply_theme
from ui_fixtures import make_entries

try:
    from ui_fixtures import make_entries
except ImportError:  # pragma: no cover
    from tests.ui_fixtures import make_entries  # type: ignore  # noqa: E402


@pytest.fixture(scope="session")
def app() -> QApplication:
    instance = QApplication.instance() or QApplication(["ui-states-test"])
    apply_theme(instance, "light")
    return instance


def test_five_modes_including_locked() -> None:
    assert "locked" in UI_MODES
    assert set(UI_MODES) == {"ready", "empty", "error", "loading", "locked"}


def test_locked_mode_shows_table_not_blank(app: QApplication) -> None:
    window = MainWindow()
    try:
        window.set_entries(make_entries(2))
        window.set_ui_mode("locked")
        assert window.ui_mode == "locked"
        assert window.table_view.isVisible() or not window.table_view.isHidden()
        assert "写回锁定" in window.step_label.text()
    finally:
        window.close()


def test_degraded_banner_has_count_and_unlock_condition(app: QApplication) -> None:
    window = MainWindow()
    try:
        window.set_degraded(True, baseline_count=7)
        text = window.degraded_label.text()
        assert "7 条" in text
        assert "写回已锁定" in text
        assert "解锁" in text or "恢复" in text
        assert window.degraded_banner.isVisible() or not window.degraded_banner.isHidden()
        assert window.writeback_button.isEnabled() is False
    finally:
        window.close()


def test_degraded_writeback_locked_even_if_checked(app: QApplication) -> None:
    window = MainWindow()
    try:
        window.set_entries(make_entries(2, checked=True))
        window.set_degraded(True, 2)
        assert window.writeback_button.isEnabled() is False
        window.set_degraded(False)
        assert window.writeback_button.isEnabled() is True
    finally:
        window.close()


def test_empty_mode_offers_next_actions(app: QApplication) -> None:
    window = MainWindow()
    try:
        window.set_ui_mode("empty")
        texts = "\n".join(label.text() for label in window.findChildren(QLabel))
        assert "未发现口径或数值差异" in texts
        buttons = [b.text() for b in window.findChildren(QPushButton)]
        assert any("导出" in b for b in buttons) and any("拒判" in b for b in buttons)
    finally:
        window.close()


def test_error_mode_names_endpoint_status_count(app: QApplication) -> None:
    window = MainWindow()
    try:
        window.set_ui_mode("error")
        texts = "\n".join(label.text() for label in window.findChildren(QLabel))
        assert "503" in texts and "api/v1/indicators" in texts and "6 个指标" in texts
    finally:
        window.close()
