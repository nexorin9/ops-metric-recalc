"""归因/状态列绘制：语义四色令牌 + Lucide 图标 + 文字标签。

**颜色不单独承载含义**（UI 基线 §四 / WCAG 1.4.1）：每个归因单元格都同时给出
图标形状与文字标签，色觉障碍与灰度打印下去掉色相仍能区分四类。颜色只从
``tokens.json`` 的语义色令牌读取，本模块不出现裸色值。

绘制落在归因列（索引 4）：左侧图标 + 右侧文字，图标与文字同色（语义色），
底纹用对应 ``*-subtle`` 令牌的浅底，让标签在密集表格里成为一个小徽标。
"""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionViewItem, QStyledItemDelegate, QWidget

from .discrepancy_entry import (
    ATTRIBUTION_ICONS,
    ATTRIBUTION_TOKENS,
    STATUS_ICONS,
    STATUS_TOKENS,
)
from .discrepancy_model import AttributionRole, StatusRole
from .icons import load_icon
from .theme import token_value

#: 语义色 → 浅底令牌（徽标底纹）
_SUBTLE_SUFFIX = {
    "success": "color.success-subtle",
    "warning": "color.warning-subtle",
    "danger": "color.danger-subtle",
    "info": "color.info-subtle",
}


def _token_color(path: str) -> str:
    return str(token_value(path))


def _subtle_for(semantic_path: str) -> str:
    """从 ``color.success`` 推到 ``color.success-subtle``。"""
    name = semantic_path.rsplit(".", 1)[-1]
    return _token_color(_SUBTLE_SUFFIX[name])


def icon_and_label(value: str, kind: str) -> tuple[str, str]:
    """给定归因或状态取值，返回（图标名, 文字标签）。

    单独抽成函数便于 pytest 断言「四类各有图标+文字」，不依赖 GUI 绘制。
    """
    mapping = ATTRIBUTION_ICONS if kind == "attribution" else STATUS_ICONS
    if value not in mapping:
        raise ValueError(f"未知{kind}取值：{value}")
    return mapping[value], value


class AttributionDelegate(QStyledItemDelegate):
    """归因列徽标绘制器（图标 + 文字 + 语义色底纹）。"""

    def paint(
        self, painter: QPainter, option: QStyleOptionViewItem, index
    ) -> None:  # noqa: N802
        attribution = index.data(AttributionRole)
        status = index.data(StatusRole)
        if not attribution:
            super().paint(painter, option, index)
            return

        # 主标签用归因；状态作为右侧小字，两者都有图标+文字
        icon_name, label = icon_and_label(str(attribution), "attribution")
        semantic = ATTRIBUTION_TOKENS[str(attribution)]

        rect = option.rect
        painter.save()
        # 选中态底纹交给视图，徽标底纹只占文字实际宽度
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(_token_color("color.row-selected")))

        icon_size = int(token_value("size.icon-sm"))
        pad = int(token_value("space.2"))
        font = QFont(option.font)
        font.setPointSize(int(token_value("font.size.sm")))
        painter.setFont(font)
        metrics = painter.fontMetrics()
        text_width = metrics.horizontalAdvance(label)
        badge_width = icon_size + pad + text_width + pad * 2
        badge_height = min(rect.height() - 2, int(token_value("size.control-sm")) + pad)
        badge = QRect(rect.left() + int(token_value("space.1")),
                      rect.top() + (rect.height() - badge_height) // 2,
                      badge_width, badge_height)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(_subtle_for(semantic)))
        painter.drawRoundedRect(badge, int(token_value("radius.sm")), int(token_value("radius.sm")))

        icon = load_icon(icon_name, color=_token_color(semantic), size=icon_size)
        painter.drawPixmap(badge.left() + pad, badge.top() + (badge_height - icon_size) // 2,
                           icon.pixmap(icon_size, icon_size))
        painter.setPen(QColor(_token_color(semantic)))
        painter.drawText(badge.left() + pad + icon_size + pad,
                         badge.top(), badge.width() - icon_size - pad * 2, badge.height(),
                         Qt.AlignmentFlag.AlignVCenter, label)

        # 右侧状态小字（同样带文字，图标省略由 tooltip 承载，避免单元过宽）
        if status:
            status_label = str(status)
            painter.setPen(QColor(_token_color("color.text-secondary")))
            painter.drawText(rect.left() + badge_width + pad * 2,
                             rect.top(), rect.width() - badge_width - pad * 2, rect.height(),
                             Qt.AlignmentFlag.AlignVCenter, status_label)
        painter.restore()
