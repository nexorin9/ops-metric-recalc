"""T42 验收：QAbstractTableModel 九列 + 粘性表头 + 数值右对齐 + 200 行分页。

离屏（QT_QPA_PLATFORM=offscreen）构造 300 行，验证模型行数/列数、分页、滚动不报错。
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHeaderView

from ops_metric_recalc.ui.discrepancy_model import (
    DISCREPANCY_COLUMNS,
    NUMERIC_COLUMN_INDEX,
    PAGE_SIZE,
    DiscrepancyModel,
)
from ops_metric_recalc.ui.main_window import MainWindow
from ops_metric_recalc.ui.theme import apply_theme, token_value

try:
    from ui_fixtures import make_entries
except ImportError:  # pragma: no cover - 以包方式收集时
    from tests.ui_fixtures import make_entries  # type: ignore  # noqa: E402


@pytest.fixture(scope="session")
def app() -> QApplication:
    instance = QApplication.instance() or QApplication(["table-full-test"])
    apply_theme(instance, "light")
    return instance


def test_model_nine_columns_and_headers() -> None:
    model = DiscrepancyModel()
    assert model.columnCount() == 9
    assert tuple(
        model.headerData(i, Qt.Orientation.Horizontal) for i in range(9)
    ) == DISCREPANCY_COLUMNS


def test_model_loads_real_entries() -> None:
    model = DiscrepancyModel()
    entries = make_entries(3)
    model.set_entries(entries)
    assert model.rowCount() == 3
    assert model.data(model.index(0, 4), Qt.ItemDataRole.DisplayRole) == "口径差"
    assert model.data(model.index(0, 8), Qt.ItemDataRole.DisplayRole) == "0.9"


def test_numeric_columns_right_aligned() -> None:
    model = DiscrepancyModel()
    model.set_entries(make_entries(1))
    for col in NUMERIC_COLUMN_INDEX:
        align = model.data(model.index(0, col), Qt.ItemDataRole.TextAlignmentRole)
        assert align & int(Qt.AlignmentFlag.AlignRight)
    text_align = model.data(model.index(0, 7), Qt.ItemDataRole.TextAlignmentRole)
    assert not text_align & int(Qt.AlignmentFlag.AlignRight)


def test_paging_over_200_rows() -> None:
    model = DiscrepancyModel()
    model.set_entries(make_entries(300))
    assert model.page_count == 2
    assert model.rowCount() == PAGE_SIZE  # 第一页 200 行
    assert model.set_page(1) is True
    assert model.rowCount() == 100  # 第二页 100 行
    assert model.set_page(2) is False  # 越界拒绝


def test_300_rows_offscreen_scroll_no_error(app: QApplication) -> None:
    """离屏 300 行滚动不报错，表头粘性由 QHeaderView 提供。"""
    window = MainWindow()
    try:
        window.set_entries(make_entries(300))
        view = window.table_view
        view.resize(1000, 600)
        window.show()
        app.processEvents()
        assert view.model().rowCount() == PAGE_SIZE
        assert view.verticalHeader().defaultSectionSize() == int(token_value("size.row"))
        assert view.horizontalHeader().height() == int(token_value("size.header"))
        view.scrollToBottom()
        app.processEvents()
        assert view.verticalScrollBar().value() >= 0
    finally:
        window.close()


def test_column_widths_resizable_and_elide(app: QApplication) -> None:
    window = MainWindow()
    try:
        view = window.table_view
        header = view.horizontalHeader()
        assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
        assert view.textElideMode() == Qt.TextElideMode.ElideRight
    finally:
        window.close()
