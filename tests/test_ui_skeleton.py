"""主屏灰度骨架回归：结构、七态、单一主按钮、令牌纪律。

这组测试守的是任务 3 的验收口径——骨架是**容器**，后面的功能任务往里填内容。
容器本身错了，后面每个任务都要返工，所以：九列齐、单主按钮、七态可见、
界面代码里不出现裸色值与裸字号，这几条在这里钉死。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QFrame,
    QLabel,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableView,
)

from ops_metric_recalc.ui.discrepancy_model import (  # noqa: E402
    DISCREPANCY_COLUMNS,
    NUMERIC_COLUMN_INDEX,
    DiscrepancyModel,
)
from ops_metric_recalc.ui.main_window import PROCESS_STEPS, UI_MODES, MainWindow  # noqa: E402
from ops_metric_recalc.ui.theme import PROJECT_ROOT, apply_theme, token_value  # noqa: E402

HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002B00-\U00002BFF]"
)
BARE_FONT_SIZE_RE = re.compile(r"setPointSize\(\s*\d+\s*\)|font-size\s*:\s*\d+(?:\.\d+)?px")

UI_SOURCE_DIR = PROJECT_ROOT / "src" / "ops_metric_recalc" / "ui"


@pytest.fixture(scope="session")
def app() -> QApplication:
    instance = QApplication.instance() or QApplication(["ui-skeleton-test"])
    apply_theme(instance, "light")
    return instance


@pytest.fixture()
def window(app: QApplication) -> MainWindow:
    win = MainWindow()
    yield win
    win.close()


# ── 结构 ────────────────────────────────────────────────────────────

def test_window_has_three_panels_and_a_status_bar(window: MainWindow) -> None:
    assert window.findChild(QTableView) is not None
    assert window.statusBar() is not None
    assert window.findChild(QStackedWidget) is not None


def test_discrepancy_table_has_the_nine_columns(window: MainWindow) -> None:
    view = window.findChild(QTableView)
    assert view is not None
    assert view.model().columnCount() == 9
    assert DISCREPANCY_COLUMNS == (
        "会上值",
        "系统值",
        "复算值",
        "差异",
        "归因",
        "口径",
        "证据时间戳",
        "证据原话",
        "置信度",
    )
    headers = [
        view.model().headerData(index, Qt.Orientation.Horizontal)
        for index in range(view.model().columnCount())
    ]
    assert headers == list(DISCREPANCY_COLUMNS)


def test_table_rows_are_placeholders_not_fabricated_numbers() -> None:
    """骨架行必须是占位符：不得出现看起来像真实院内数据的数字。"""
    model = DiscrepancyModel()
    assert model.rowCount() > 0
    for row in range(model.rowCount()):
        assert set(model.row_at(row)) == {"—"}


def test_header_and_row_height_come_from_tokens(window: MainWindow) -> None:
    view = window.findChild(QTableView)
    assert view is not None
    assert view.verticalHeader().defaultSectionSize() == int(token_value("size.row"))
    assert view.horizontalHeader().height() == int(token_value("size.header"))


def test_numeric_columns_are_right_aligned(window: MainWindow) -> None:
    model = DiscrepancyModel()
    index = model.index(0, 0)
    alignment = model.data(index, Qt.ItemDataRole.TextAlignmentRole)
    assert alignment & int(Qt.AlignmentFlag.AlignRight)
    text_index = model.index(0, 4)
    text_alignment = model.data(text_index, Qt.ItemDataRole.TextAlignmentRole)
    assert not text_alignment & int(Qt.AlignmentFlag.AlignRight)
    assert 0 in NUMERIC_COLUMN_INDEX


def test_nine_columns_fit_without_horizontal_scroll(app: QApplication) -> None:
    """1440 视口下九列同屏可见——核查类产品不能把最后一列推到滚动条外。"""
    window = MainWindow()
    try:
        window.resize(1440, 900)
        window.show()
        app.processEvents()
        view = window.findChild(QTableView)
        assert view is not None
        assert view.horizontalScrollBar().maximum() == 0, "九列没放下，出现了横向滚动"
        total = sum(view.columnWidth(column) for column in range(view.model().columnCount()))
        assert total <= view.viewport().width(), "九列宽度超出可视区"
    finally:
        window.close()


# ── 一屏一个主角 ───────────────────────────────────────────────────

def test_exactly_one_primary_button(window: MainWindow) -> None:
    assert len(window.primary_buttons()) == 1
    assert window.primary_buttons()[0].text() == "写回已勾选条目"


def test_all_buttons_carry_text_not_only_icons(window: MainWindow) -> None:
    """图标不单独承载含义：按钮都要有文字。"""
    for button in window.findChildren(QPushButton):
        assert button.text().strip(), f"按钮 {button.objectName()!r} 没有文字标签"


# ── 七态 ───────────────────────────────────────────────────────────

@pytest.mark.parametrize("mode", UI_MODES)
def test_every_mode_switches_the_visible_page(window: MainWindow, mode: str) -> None:
    window.set_ui_mode(mode)
    assert window.ui_mode == mode
    stack = window.findChild(QStackedWidget)
    assert stack is not None
    assert stack.currentWidget() is not None


def test_loading_mode_shows_progress_and_step_log(window: MainWindow) -> None:
    window.set_ui_mode("loading")
    progress = window.findChild(QProgressBar)
    assert progress is not None
    assert progress.isVisible() or not progress.isHidden()
    assert progress.property("state") == "loading"
    labels = [label.text() for label in window.findChildren(QLabel) if label.text() in PROCESS_STEPS]
    assert set(PROCESS_STEPS).issubset(set(labels))


def test_error_state_names_endpoint_status_code_and_affected_count(window: MainWindow) -> None:
    window.set_ui_mode("error")
    texts = [label.text() for label in window.findChildren(QLabel)]
    blob = "\n".join(texts)
    assert "503" in blob, "错态必须说清状态码"
    assert "api/v1/indicators" in blob, "错态必须说清端点"
    assert "6 个指标" in blob, "错态必须说清受影响的指标数"
    buttons = [b.text() for b in window.findChildren(QPushButton)]
    assert "重试" in buttons, "错态必须给重试动作"


def test_empty_state_offers_next_actions(window: MainWindow) -> None:
    window.set_ui_mode("empty")
    texts = "\n".join(label.text() for label in window.findChildren(QLabel))
    assert "未发现口径或数值差异" in texts
    buttons = [b.text() for b in window.findChildren(QPushButton)]
    assert any("导出" in text for text in buttons), "空态要给下一步动作"
    assert any("拒判" in text for text in buttons), "空态要给下一步动作"


def test_disabled_state_is_reachable(window: MainWindow) -> None:
    """骨架阶段没有可勾选条目，写回入口保持禁用——禁用态有落点。"""
    window.set_ui_mode("ready")
    assert window.primary_buttons()[0].isEnabled() is False


def test_unknown_mode_is_rejected(window: MainWindow) -> None:
    with pytest.raises(ValueError):
        window.set_ui_mode("nope")


# ── 令牌纪律 ────────────────────────────────────────────────────────

def test_ui_source_has_no_bare_colors_or_font_sizes() -> None:
    """界面代码里不出现裸色值与裸字号：颜色与字号一律走 tokens.json。"""
    for path in sorted(UI_SOURCE_DIR.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert not HEX_RE.findall(text), f"{path.name} 里有裸色值"
        assert not BARE_FONT_SIZE_RE.findall(text), f"{path.name} 里有裸字号"
        assert not EMOJI_RE.search(text), f"{path.name} 里有 emoji"


def test_widgets_use_token_values_for_geometry() -> None:
    """侧栏与证据面板宽度取自 size 令牌，不是写死的数字。"""
    window = MainWindow()
    try:
        sidebar = window.findChild(QFrame, "Sidebar")
        assert sidebar is not None, "找不到左栏会议队列容器"
        sizes = [int(token_value(f"size.{name}")) for name in ("sidebar", "panel", "row", "header")]
        assert all(size > 0 for size in sizes)
        assert sidebar.maximumWidth() == sizes[0]
        assert sidebar.width() == sizes[0]
    finally:
        window.close()


def test_theme_qss_is_actually_applied(app: QApplication) -> None:
    """骨架必须接 theme.py 注入令牌，不是裸 QApplication 默认样式。"""
    sheet = app.styleSheet()
    assert sheet, "应用上没有装样式表"
    assert "{{" not in sheet, "样式表里有未解析的令牌占位符"
    assert "QTableView" in sheet, "样式表没有覆盖表格控件"
