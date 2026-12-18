"""证据详情面板：点差异跳到录音时间戳并高亮原话。

核心交互（本产品区别于「导出表格」的地方）：每条差异都能回到录音里的那一句。
拆成两层：

* 纯逻辑层（:func:`locate_quote`, :func:`prev_index`, :func:`next_index`,
  :func:`anchor_label`）——可脱离 Qt 单测，锚点定位失败返回 ``None`` 并由界面显示
  「锚点不可定位」，不静默不高亮；
* 控件层（:class:`EvidencePanel`）——片段全文 + 高亮区间、说话人参考列、
  mm:ss 时间戳、上一条/下一条、键盘可达（Tab / 上下键），滑入动效 240ms
  只此一处，降级时动画时长置 0（见 :mod:`.theme` 的 reduced_motion）。
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .discrepancy_entry import DiscrepancyEntry, format_timestamp
from .icons import load_icon
from .theme import motion_duration_ms, token_value

#: 锚点不可定位时的显式降级文案（不高亮、不静默）
ANCHOR_MISSING_TEXT = "锚点不可定位"


@dataclass(frozen=True)
class QuoteLocation:
    """原话在片段文字中的位置。"""

    start: int
    end: int

    @property
    def valid(self) -> bool:
        return self.end > self.start


def locate_quote(
    segment_text: str,
    evidence_quote: str,
    text_range: tuple[int, int] | None = None,
) -> QuoteLocation | None:
    """在片段全文里定位原话。

    优先用显式 ``text_range``（锚点精确）；否则按子串查找。**绝不改写锚点**：
    找不到就返回 ``None``，由界面显示「锚点不可定位」。
    """
    if not segment_text:
        return None
    if text_range is not None:
        start, end = text_range
        if 0 <= start < end <= len(segment_text):
            return QuoteLocation(start, end)
        return None
    if not evidence_quote:
        return None
    pos = segment_text.find(evidence_quote)
    if pos < 0:
        return None
    return QuoteLocation(pos, pos + len(evidence_quote))


def prev_index(current: int, total: int) -> int | None:
    """上一条差异下标；首条返回 None（不循环，避免误跳到末条）。"""
    if total <= 0 or current <= 0:
        return None
    return current - 1


def next_index(current: int, total: int) -> int | None:
    """下一条差异下标；末条返回 None。"""
    if total <= 0 or current >= total - 1:
        return None
    return current + 1


def anchor_label(entry: DiscrepancyEntry) -> str:
    """证据时间戳文案：mm:ss（起止都给时写成 mm:ss–mm:ss）。"""
    if entry.evidence_start_ms is None:
        return ANCHOR_MISSING_TEXT
    start = format_timestamp(entry.evidence_start_ms)
    if entry.evidence_end_ms is not None and entry.evidence_end_ms > entry.evidence_start_ms:
        return f"{start}–{format_timestamp(entry.evidence_end_ms)}"
    return start


class EvidencePanel(QFrame):
    """右侧证据详情控件。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("EvidencePanel")
        self._current: DiscrepancyEntry | None = None
        self._entries: list[DiscrepancyEntry] = []
        self._index: int = -1
        self._animation: QPropertyAnimation | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            int(token_value("space.4")), int(token_value("space.4")),
            int(token_value("space.4")), int(token_value("space.4")),
        )
        layout.setSpacing(int(token_value("space.3")))

        title = QLabel("证据详情")
        title.setProperty("role", "heading")
        layout.addWidget(title)

        self.anchor = QLabel("时间戳：—")
        self.anchor.setProperty("role", "mono")
        layout.addWidget(self.anchor)

        self.speaker = QLabel("说话人：—")
        self.speaker.setProperty("role", "caption")
        layout.addWidget(self.speaker)

        self.quote_browser = QTextBrowser()
        self.quote_browser.setObjectName("EvidenceQuote")
        self.quote_browser.setReadOnly(True)
        self.quote_browser.setToolTip("片段全文；原话高亮，可键盘上下浏览")
        layout.addWidget(self.quote_browser, 1)

        self.highlight_state = QLabel("")
        self.highlight_state.setProperty("role", "caption")
        layout.addWidget(self.highlight_state)

        nav = QHBoxLayout()
        nav.setSpacing(int(token_value("space.2")))
        self.prev_button = QPushButton("上一条")
        self.prev_button.setIcon(load_icon("filter", size=int(token_value("size.icon-sm"))))
        self.next_button = QPushButton("下一条")
        self.next_button.setIcon(load_icon("filter", size=int(token_value("size.icon-sm"))))
        self.prev_button.clicked.connect(self.show_previous)
        self.next_button.clicked.connect(self.show_next)
        nav.addWidget(self.prev_button)
        nav.addWidget(self.next_button)
        nav.addStretch(1)
        layout.addLayout(nav)

    # ── 数据接线 ────────────────────────────────────────────────────
    def set_entries(self, entries: list[DiscrepancyEntry]) -> None:
        """设置可浏览的差异条目集合（前后跳转用）。"""
        self._entries = list(entries)
        self._index = -1

    def show_entry(self, entry: DiscrepancyEntry, index: int = -1) -> bool:
        """载入一条差异并高亮原话；返回是否定位到高亮区间。"""
        self._current = entry
        if index >= 0:
            self._index = index
        self.anchor.setText(f"时间戳：{anchor_label(entry)}")
        self.speaker.setText(f"说话人：{entry.speaker or '—'}")
        self.quote_browser.setPlainText(entry.segment_text or entry.evidence_quote or "（无片段全文）")

        location = locate_quote(entry.segment_text, entry.evidence_quote, entry.text_range)
        if location is None or not location.valid:
            self.highlight_state.setText(ANCHOR_MISSING_TEXT)
            self.highlight_state.setProperty("status", "warning")
            self._repolish(self.highlight_state)
            return False

        cursor = self.quote_browser.textCursor()
        cursor.setPosition(location.start)
        cursor.setPosition(location.end, QTextCursor.MoveMode.KeepAnchor)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(str(token_value("color.warning-subtle"))))
        fmt.setForeground(QColor(str(token_value("color.text"))))
        cursor.mergeCharFormat(fmt)
        self.highlight_state.setText(f"已在片段第 {location.start}–{location.end} 字高亮原话")
        self.highlight_state.setProperty("status", "success")
        self._repolish(self.highlight_state)
        self._slide_in()
        return True

    def show_previous(self) -> None:
        target = prev_index(self._index, len(self._entries))
        if target is not None:
            self.show_entry(self._entries[target], target)

    def show_next(self) -> None:
        target = next_index(self._index, len(self._entries))
        if target is not None:
            self.show_entry(self._entries[target], target)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        """键盘可达：上下键前后跳转（Tab 由 Qt 焦点链处理）。"""
        if event.key() == int(Qt.Key.Key_Up):
            self.show_previous()
            return
        if event.key() == int(Qt.Key.Key_Down):
            self.show_next()
            return
        super().keyPressEvent(event)

    @property
    def current(self) -> DiscrepancyEntry | None:
        return self._current

    @property
    def highlight_text(self) -> str:
        return self.highlight_state.text()

    # ── 滑入动效（240ms，只此一处；降级时 0） ──────────────────────
    def _slide_in(self) -> None:
        duration = motion_duration_ms("panel-enter")
        if duration <= 0:
            return
        parent_width = self.parentWidget().width() if self.parentWidget() else 1200
        self._animation = QPropertyAnimation(self, b"pos", self)
        self._animation.setDuration(duration)
        self._animation.setStartValue(QPoint(parent_width, self.pos().y()))
        self._animation.setEndValue(self.pos())
        self._animation.start()

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        style = widget.style()
        if style is not None:
            style.unpolish(widget)
            style.polish(widget)
