"""差异清单表模型：九列 + 勾选 + 归因/状态角色 + 分页。

骨架阶段（任务 3）这里只有占位行；任务 42–45 在原模型上接真实条目：
* :meth:`set_entries` 装入 :class:`DiscrepancyEntry`，九列文本取自条目的
  :meth:`~DiscrepancyEntry.display_values`；
* 勾选态走 ``CheckStateRole``（第 0 列），未签认条目 ``flags`` 里去掉
  ``ItemIsUserCheckable``，在勾选这一层就拦截（提示由 controller 给）；
* 归因与状态除展示文本外，还各带一个语义角色（``AttributionRole`` /
  ``StatusRole``），供 :mod:`.attribution_delegate` 取图标与配色；
* 超过 200 行自动分页（:data:`PAGE_SIZE`），视图只映射当前页——
  不靠滚动 300 行，离屏渲染与真实使用都不抖。

**反拟真数据**：占位模式仍返回全破折号；真实行只来自上层传入的条目，
本模块不凭空生成任何看似真实的院内数字。
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt

from .discrepancy_entry import DiscrepancyEntry

#: 差异清单九列（顺序即导出表核心列序）
DISCREPANCY_COLUMNS: tuple[str, ...] = (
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

#: 数值列下标：右对齐 + 等宽数字（QSS 没有 tabular-nums，用等宽字体替代）
NUMERIC_COLUMN_INDEX: frozenset[int] = frozenset({0, 1, 2, 3, 8})

#: 时间戳列下标：等宽字体让「12:07」这类锚点对齐
TIMESTAMP_COLUMN_INDEX: int = 6

#: 归因列下标（delegate 在这里画图标 + 文字）
ATTRIBUTION_COLUMN_INDEX: int = 4

#: 占位符——骨架阶段每个单元格的固定内容
PLACEHOLDER_MARK = "—"

#: 骨架默认行数：一屏可见约 14 行（行高 36px + 表头 40px）
PLACEHOLDER_ROW_COUNT: int = 14

#: 分页阈值：超过 200 行只映射当前页
PAGE_SIZE: int = 200

#: 自定义角色（从 UserRole 起，避开 Qt 保留区）
AttributionRole = int(Qt.ItemDataRole.UserRole) + 1
StatusRole = int(Qt.ItemDataRole.UserRole) + 2
ItemIdRole = int(Qt.ItemDataRole.UserRole) + 3


def placeholder_rows(count: int = PLACEHOLDER_ROW_COUNT) -> list[list[str]]:
    """生成占位行：每格一个破折号。"""
    return [[PLACEHOLDER_MARK] * len(DISCREPANCY_COLUMNS) for _ in range(count)]


class DiscrepancyModel(QAbstractTableModel):
    """差异清单模型：占位模式与真实条目模式共用一套九列结构。"""

    def __init__(self, rows: list[list[str]] | None = None, parent=None) -> None:
        super().__init__(parent)
        self._placeholder: list[list[str]] = [list(row) for row in (rows or placeholder_rows())]
        self._entries: list[DiscrepancyEntry] | None = None
        self._page: int = 0

    # ── 基本结构 ────────────────────────────────────────────────────
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        if parent.isValid():
            return 0
        if self._entries is None:
            return len(self._placeholder)
        return len(self._page_entries())

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(DISCREPANCY_COLUMNS)

    def headerData(  # noqa: N802
        self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole
    ):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            if 0 <= section < len(DISCREPANCY_COLUMNS):
                return DISCREPANCY_COLUMNS[section]
            return None
        return str(section + 1)

    # ── 单元格内容 ──────────────────────────────────────────────────
    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        column = index.column()
        entry = self._entry_at(index.row())
        if entry is not None:
            return self._entry_data(entry, column, role)
        # 占位模式
        row = self._placeholder[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return row[column] if 0 <= column < len(row) else None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return self._alignment(column)
        if role == Qt.ItemDataRole.ToolTipRole:
            return row[column] or None
        return None

    def _entry_data(self, entry: DiscrepancyEntry, column: int, role: int):
        if role == Qt.ItemDataRole.DisplayRole:
            values = entry.display_values()
            return values[column] if 0 <= column < len(values) else None
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return self._alignment(column)
        if role == Qt.ItemDataRole.ToolTipRole:
            if column == 4:
                # 归因：把人话提示挂在悬浮上（颜色不单独承载含义）
                return f"归因：{entry.attribution} · 状态：{entry.status}"
            values = entry.display_values()
            return values[column] or None
        if role == Qt.ItemDataRole.CheckStateRole and column == 0:
            return (
                Qt.CheckState.Checked if entry.checked else Qt.CheckState.Unchecked
            )
        if role == AttributionRole and column == ATTRIBUTION_COLUMN_INDEX:
            return entry.attribution
        if role == StatusRole and column == ATTRIBUTION_COLUMN_INDEX:
            return entry.status
        if role == ItemIdRole:
            return entry.item_id
        return None

    @staticmethod
    def _alignment(column: int) -> int:
        if column in NUMERIC_COLUMN_INDEX or column == TIMESTAMP_COLUMN_INDEX:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def flags(self, index: QModelIndex) -> Qt.ItemFlags:  # noqa: N802
        base = super().flags(index)
        entry = self._entry_at(index.row())
        if entry is None:
            return base
        if index.column() == 0:
            # 未双签的口径不可勾选——在 flags 层就拦截，controller 再给出原因
            if entry.signed:
                return base | Qt.ItemFlag.ItemIsUserCheckable
            return base & ~Qt.ItemFlag.ItemIsUserCheckable
        return base

    def setData(  # noqa: N802
        self, index: QModelIndex, value, role: int = Qt.ItemDataRole.EditRole
    ) -> bool:
        entry = self._entry_at(index.row())
        if entry is None or index.column() != 0:
            return False
        if role == Qt.ItemDataRole.CheckStateRole:
            if not entry.signed:
                return False
            entry.checked = value == Qt.CheckState.Checked.value or value == Qt.CheckState.Checked
            self.dataChanged.emit(index, index, [Qt.ItemDataRole.CheckStateRole])
            return True
        return False

    # ── 数据替换 ────────────────────────────────────────────────────
    def set_rows(self, rows: list[list[str]]) -> None:
        """整表替换为占位行（骨架模式）。"""
        self.beginResetModel()
        self._entries = None
        self._placeholder = [list(row) for row in rows]
        self._page = 0
        self.endResetModel()

    def set_entries(self, entries: list[DiscrepancyEntry]) -> None:
        """装入真实差异条目，回到第一页。"""
        self.beginResetModel()
        self._entries = list(entries)
        self._page = 0
        self.endResetModel()

    @property
    def entries(self) -> list[DiscrepancyEntry] | None:
        return self._entries

    def entry_at_global(self, global_row: int) -> DiscrepancyEntry | None:
        """按全表行号取条目（不分页的绝对下标），供证据面板前后跳转。"""
        if self._entries is None or not (0 <= global_row < len(self._entries)):
            return None
        return self._entries[global_row]

    def _page_entries(self) -> list[DiscrepancyEntry]:
        assert self._entries is not None
        start = self._page * PAGE_SIZE
        return self._entries[start : start + PAGE_SIZE]

    def _entry_at(self, row: int) -> DiscrepancyEntry | None:
        if self._entries is None:
            return None
        page = self._page_entries()
        return page[row] if 0 <= row < len(page) else None

    # ── 分页 ────────────────────────────────────────────────────────
    @property
    def page_count(self) -> int:
        if self._entries is None or not self._entries:
            return 1
        return max(1, (len(self._entries) + PAGE_SIZE - 1) // PAGE_SIZE)

    @property
    def page(self) -> int:
        return self._page

    def set_page(self, page: int) -> bool:
        if not (0 <= page < self.page_count):
            return False
        if page == self._page:
            return True
        self.beginResetModel()
        self._page = page
        self.endResetModel()
        return True

    def row_at(self, row: int) -> list[str]:
        """取占位模式某一行（骨架阶段给证据面板占位用）。"""
        if self._entries is None and 0 <= row < len(self._placeholder):
            return list(self._placeholder[row])
        if self._entries is not None:
            entry = self._entry_at(row)
            if entry is not None:
                return list(entry.display_values())
        return []
