"""T47 验收：托盘徽标计数、单实例激活、关闭主窗口不退出（逻辑层）。"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from ops_metric_recalc.ui.main_window import MainWindow
from ops_metric_recalc.ui.theme import apply_theme
from ops_metric_recalc.ui.tray import (
    SingleInstanceGuard,
    TrayManager,
    format_badge,
    should_activate_existing,
)


@pytest.fixture(scope="session")
def app() -> QApplication:
    instance = QApplication.instance() or QApplication(["tray-test"])
    apply_theme(instance, "light")
    return instance


def test_format_badge_counts() -> None:
    assert format_badge(3, 12) == "待处理 3 场 · 待复核 12 条"
    assert format_badge(-1, -2) == "待处理 0 场 · 待复核 0 条"  # 负数不显示


def test_should_activate_existing() -> None:
    assert should_activate_existing(True) is True
    assert should_activate_existing(False) is False


def test_single_instance_guard_acquire_release(app: QApplication) -> None:
    guard = SingleInstanceGuard(name="ops-test-single-instance")
    first = guard.acquire()
    try:
        assert first is True
        another = SingleInstanceGuard(name="ops-test-single-instance")
        assert another.acquire() is False  # 第二份被拒
        another.release()
    finally:
        guard.release()


def test_tray_manager_badge_updates_window(app: QApplication) -> None:
    window = MainWindow()
    try:
        manager = TrayManager(window)
        badge = manager.set_badge(2, 5)
        assert badge == "待处理 2 场 · 待复核 5 条"
        assert "待处理 2 场" in window.meeting_badge.text()
        assert manager.badge == badge
    finally:
        window.close()


def test_notify_disabled_returns_false(app: QApplication) -> None:
    window = MainWindow()
    try:
        manager = TrayManager(window)
        manager.notify_enabled = False
        assert manager.notify_done("TEST-会议") is False
    finally:
        window.close()


def test_activate_signal_emitted_on_second_instance(app: QApplication) -> None:
    window = MainWindow()
    try:
        manager = TrayManager(window)
        seen = []
        manager.activated_window.connect(lambda: seen.append(True))
        manager.activate_existing()
        assert seen == [True]
    finally:
        window.close()
