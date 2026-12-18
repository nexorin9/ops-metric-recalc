"""T44 验收：证据面板载入片段、高亮原话、前后跳转、锚点不可定位降级。"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from ops_metric_recalc.ui.evidence_panel import (
    ANCHOR_MISSING_TEXT,
    EvidencePanel,
    anchor_label,
    locate_quote,
    next_index,
    prev_index,
)
from ops_metric_recalc.ui.main_window import MainWindow
from ops_metric_recalc.ui.theme import apply_theme

try:
    from ui_fixtures import make_entries
except ImportError:  # pragma: no cover
    from tests.ui_fixtures import make_entries  # type: ignore  # noqa: E402


@pytest.fixture(scope="session")
def app() -> QApplication:
    instance = QApplication.instance() or QApplication(["evidence-test"])
    apply_theme(instance, "light")
    return instance


# ── 纯逻辑 ─────────────────────────────────────────────────────────
def test_locate_quote_by_substring() -> None:
    loc = locate_quote("（开头）本月医保占比下降（结尾）", "本月医保占比下降")
    assert loc is not None
    assert (loc.start, loc.end) == (4, 4 + len("本月医保占比下降"))


def test_locate_quote_by_explicit_range() -> None:
    loc = locate_quote("0123456789", "忽略", (2, 5))
    assert loc is not None and (loc.start, loc.end) == (2, 5)


def test_locate_quote_missing_returns_none() -> None:
    assert locate_quote("片段里没有这句话", "另一句话") is None
    assert locate_quote("片段", "话", (99, 100)) is None  # 越界 range 不改写锚点


def test_prev_next_do_not_wrap() -> None:
    assert prev_index(0, 3) is None
    assert prev_index(2, 3) == 1
    assert next_index(2, 3) is None
    assert next_index(0, 3) == 1


def test_anchor_label_formats_mmss() -> None:
    entry = make_entries(1)[0]
    assert anchor_label(entry).startswith("01:0")
    entry_no_anchor = make_entries(1, with_anchor=False)[0]
    assert anchor_label(entry_no_anchor) == ANCHOR_MISSING_TEXT


# ── 控件接线 ───────────────────────────────────────────────────────
def test_click_row_loads_quote_and_highlights(app: QApplication) -> None:
    window = MainWindow()
    try:
        entries = make_entries(3)
        window.set_entries(entries)
        panel = window.evidence_panel
        assert panel.show_entry(entries[0], 0) is True
        assert "高亮" in panel.highlight_text
        assert panel.anchor.text().startswith("时间戳：")
        assert entries[0].speaker in panel.speaker.text()
    finally:
        window.close()


def test_unlocatable_anchor_shows_explicit_degradation(app: QApplication) -> None:
    panel = EvidencePanel()
    entry = make_entries(1, with_anchor=False)[0]
    entry.segment_text = "这段片段里根本没有那句原话"
    entry.evidence_quote = "不存在的原话"
    assert panel.show_entry(entry, 0) is False
    assert panel.highlight_text == ANCHOR_MISSING_TEXT


def test_keyboard_prev_next(app: QApplication) -> None:
    panel = EvidencePanel()
    entries = make_entries(3)
    panel.set_entries(entries)
    panel.show_entry(entries[0], 0)
    panel.show_next()
    assert panel.current is not None and panel.current.item_id == entries[1].item_id
    panel.show_previous()
    assert panel.current is not None and panel.current.item_id == entries[0].item_id
