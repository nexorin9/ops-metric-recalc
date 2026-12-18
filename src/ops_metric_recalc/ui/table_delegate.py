"""差异清单单元格绘制：数值列等宽右对齐，长文本省略号 + 悬浮全文。

**这一层不碰颜色**——归因着色是任务 43 的活。这里只做与业务无关的两件事：

1. 数值列换等宽数字字体并右对齐。QSS 没有 ``font-variant-numeric: tabular-nums``，
   用等宽字体达到数字不跳字的同等效果（见 ``theme.tabular_font`` 的说明）。
2. 长文本由视图层的 ``ElideRight`` 截断，全文由模型的 ``ToolTipRole`` 挂在悬浮提示上。

**等宽字体的适用范围**：只给数值列与「证据时间戳」列。证据原话是中文，
``Menlo`` 这类西文等宽字体没有中文字形，混排会出现字重不匀，中文原话走无衬线栈。
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QStyledItemDelegate

from .discrepancy_model import NUMERIC_COLUMN_INDEX, TIMESTAMP_COLUMN_INDEX
from .theme import tabular_font, token_value


class DiscrepancyDelegate(QStyledItemDelegate):
    """差异清单的单元格 delegate。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        size = int(token_value("font.size.sm"))
        self._tabular = tabular_font(size=size)

    def initStyleOption(self, option, index) -> None:  # noqa: N802
        super().initStyleOption(option, index)
        column = index.column()
        if column in NUMERIC_COLUMN_INDEX or column == TIMESTAMP_COLUMN_INDEX:
            option.font = self._tabular
            option.displayAlignment = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        else:
            option.displayAlignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
