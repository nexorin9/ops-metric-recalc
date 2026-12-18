"""主屏灰度骨架：会议队列 / 差异清单 / 证据面板 + 底部状态条。

**这一层只搭壳，不接业务逻辑**（任务 3）。模型里是占位行，控件上不挂任何真实
数据源，交互只到「每个状态长什么样能看见」。任务 42–47 在这个容器上逐块接线：
42 差异清单表、43 归因着色、44 证据面板、45 勾选与写回、46 四态、47 托盘常驻。

**一屏一个主角**：主角是中部差异清单表。左栏会议队列与右栏证据面板都是配角
（宽度固定、字号不超过 base、底色用 surface），全屏唯一同权重主按钮是
「写回已勾选条目」。

**七态齐备**：默认 / 悬停 / 按下 / 焦点可见由 ``theme.qss`` 的交互态规则承担；
禁用态是「写回已勾选条目」按钮（骨架阶段没有可勾选的条目，所以它禁用）；
加载态是底部进度条 + 四段分步日志；空态与错态是中部区域的两块独立面板，
错态必须说清端点、状态码、受影响指标数并给重试按钮——空白表会被误读成「没有差异」。

**样式纪律**：界面代码里不出现裸色值与裸字号，颜色、字号、间距、圆角一律走
``tokens.json``（经 :mod:`ops_metric_recalc.ui.theme` 读取）；图标用 Lucide SVG，
不用 emoji。
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from .attribution_delegate import AttributionDelegate
from .discrepancy_entry import DiscrepancyEntry
from .discrepancy_model import (
    ATTRIBUTION_COLUMN_INDEX,
    DISCREPANCY_COLUMNS,
    PAGE_SIZE,
    PLACEHOLDER_ROW_COUNT,
    DiscrepancyModel,
)
from .evidence_panel import EvidencePanel
from .icons import load_icon
from .table_delegate import DiscrepancyDelegate
from .theme import token_value
from .writeback_ui import (
    BatchResult,
    ConflictDialog,
    batch_check,
    conflict_view_from,
    mark_rejections,
)

#: 界面模式：正常 / 空 / 错 / 加载 / 锁死（模型不可达时写回锁定）
UI_MODES: tuple[str, ...] = ("ready", "empty", "error", "loading", "locked")

#: 底部状态条的四段分步日志
PROCESS_STEPS: tuple[str, ...] = ("转写中", "抽取中", "复算中", "写回中")

#: 九列的初始列宽（合计 832px，落在 1440 视口的中栏净宽 846px 内——
#: 九列同屏可见，不出横向滚动条。第一列带勾选框，留足宽度避免三位数被截成「1...」；
#: 多出的宽度从证据原话列匀出，总宽不变）。
COLUMN_WIDTHS: tuple[int, ...] = (92, 74, 74, 74, 90, 100, 94, 160, 74)


def _space(step: int) -> int:
    """间距栅格取值（4 为基数、8 为主格）。"""
    return int(token_value(f"space.{step}"))


def _size(name: str) -> int:
    """尺寸令牌取值。"""
    return int(token_value(f"size.{name}"))


def _color(path: str) -> str:
    """颜色令牌取值。"""
    return str(token_value(path))


class MainWindow(QMainWindow):
    """经营分析指标复算的主窗口骨架。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("经营分析指标复算")
        self.setMinimumSize(900, 640)
        self.resize(1440, 900)

        self._mode = "ready"
        self._step_labels: list[QLabel] = []
        self._entries: list[DiscrepancyEntry] = []
        self._degraded = False
        self._degraded_count = 0
        self._current_index = -1
        self.tray_icon = None  # 由 T47 的 TrayManager 注入，骨架离屏构造不依赖系统托盘

        self._build_ui()
        self.writeback_button.clicked.connect(self.submit_writeback)
        # 键盘可达：Ctrl+Enter 提交（空格勾选由表格 delegate/视图的原生 CheckStateRole 承担）
        from PySide6.QtGui import QKeySequence, QShortcut

        self._submit_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._submit_shortcut.activated.connect(self.submit_writeback)
        self.set_ui_mode("ready")

    # ── 组装 ────────────────────────────────────────────────────────
    def _build_ui(self) -> None:
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(0)
        page_layout.addWidget(self._build_body())
        self.setCentralWidget(page)
        self.setStatusBar(self._build_status_bar())

    def _build_body(self) -> QSplitter:
        """三栏：会议队列 | 差异清单（主角）| 证据详情。"""
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(1)
        splitter.addWidget(self._build_sidebar())
        splitter.addWidget(self._build_discrepancy_panel())
        splitter.addWidget(self._build_evidence_panel())
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([_size("sidebar"), 880, _size("panel")])
        return splitter

    # ── 左栏：会议队列 ─────────────────────────────────────────────
    def _build_sidebar(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Sidebar")
        frame.setFixedWidth(_size("sidebar"))
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(_space(4), _space(4), _space(3), _space(4))
        layout.setSpacing(_space(3))

        title = QLabel("会议队列")
        title.setProperty("role", "heading")
        layout.addWidget(title)

        caption = QLabel("按投递时间排序，待处理场次在前")
        caption.setProperty("role", "caption")
        caption.setWordWrap(True)
        layout.addWidget(caption)

        self.meeting_list = QListWidget()
        self.meeting_list.setIconSize(QSize(_size("icon-sm"), _size("icon-sm")))
        self.meeting_list.setSpacing(_space(1))
        for index in range(1, 4):
            item = QListWidgetItem(f"占位会议 {index:02d}")
            item.setIcon(load_icon("recording", color=_color("color.text-secondary")))
            item.setToolTip("骨架占位：任务 13 接投递目录监听的真实队列")
            self.meeting_list.addItem(item)
        layout.addWidget(self.meeting_list, 1)

        self.meeting_badge = QLabel("待处理 0 场 · 待复核 0 条")
        self.meeting_badge.setProperty("role", "caption")
        layout.addWidget(self.meeting_badge)
        return frame

    # ── 中栏：差异清单（主角） ─────────────────────────────────────
    def _build_discrepancy_panel(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("Card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(_space(4), _space(4), _space(4), _space(4))
        layout.setSpacing(_space(3))

        header = QHBoxLayout()
        header.setSpacing(_space(3))
        heading_box = QVBoxLayout()
        heading_box.setSpacing(_space(1))
        title = QLabel("差异清单")
        title.setProperty("role", "heading")
        heading_box.addWidget(title)
        caption = QLabel("九列：会上值 / 系统值 / 复算值 / 差异 / 归因 / 口径 / 证据时间戳 / 证据原话 / 置信度")
        caption.setProperty("role", "caption")
        heading_box.addWidget(caption)
        header.addLayout(heading_box)
        header.addStretch(1)

        # 唯一的同权重主按钮：写回已勾选条目
        self.writeback_button = QPushButton("写回已勾选条目")
        self.writeback_button.setProperty("variant", "primary")
        self.writeback_button.setIcon(load_icon("writeback", color=_color("color.on-brand")))
        self.writeback_button.setToolTip("需人工逐条勾选后方可写回")
        header.addWidget(self.writeback_button)

        # 次级动作：导出
        self.export_button = QPushButton("导出差异清单")
        self.export_button.setIcon(load_icon("export", color=_color("color.text-secondary")))
        self.export_button.setToolTip("导出 xlsx / csv 供财务科线下核对")
        header.addWidget(self.export_button)
        layout.addLayout(header)

        # 降级横幅：模型不可达时显式提示，且写回入口锁定（默认隐藏）
        self.degraded_banner = QFrame()
        self.degraded_banner.setObjectName("Banner")
        self.degraded_banner.setProperty("level", "warning")
        banner_layout = QHBoxLayout(self.degraded_banner)
        banner_layout.setContentsMargins(_space(4), _space(2), _space(4), _space(2))
        banner_layout.setSpacing(_space(2))
        self.degraded_label = QLabel(
            "语义抽取服务不可用，当前仅显示词典命中条目（0 条），写回已锁定"
        )
        self.degraded_label.setProperty("status", "warning")
        banner_layout.addWidget(self.degraded_label, 1)
        self.degraded_banner.setVisible(False)
        layout.addWidget(self.degraded_banner)

        # 中部区域：正常 / 空 / 错 三块共用一块地
        self.body_stack = QStackedWidget()
        self.body_stack.addWidget(self._build_table_page())
        self.body_stack.addWidget(self._build_empty_state())
        self.body_stack.addWidget(self._build_error_state())
        layout.addWidget(self.body_stack, 1)
        return frame

    def _build_table_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.table_view = QTableView()
        self.model = DiscrepancyModel(parent=self)
        self.table_view.setModel(self.model)
        self.table_view.setItemDelegate(DiscrepancyDelegate(self.table_view))
        # 归因列单独交给着色 delegate（图标 + 文字 + 语义色徽标）
        self.table_view.setItemDelegateForColumn(
            ATTRIBUTION_COLUMN_INDEX, AttributionDelegate(self.table_view)
        )
        self.table_view.clicked.connect(self._on_row_clicked)
        self.table_view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table_view.setAlternatingRowColors(True)
        self.table_view.setShowGrid(False)
        self.table_view.setWordWrap(False)
        self.table_view.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table_view.setSortingEnabled(False)
        self.table_view.verticalHeader().setDefaultSectionSize(_size("row"))
        self.table_view.verticalHeader().setVisible(False)
        header = self.table_view.horizontalHeader()
        header.setFixedHeight(_size("header"))
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setHighlightSections(False)
        header.setStretchLastSection(True)
        for column, width in enumerate(COLUMN_WIDTHS):
            self.table_view.setColumnWidth(column, width)
        layout.addWidget(self.table_view, 1)
        layout.addWidget(self._build_table_footer())
        return page

    def _build_table_footer(self) -> QWidget:
        """表格页脚：条目数与复算容差口径（核查类产品要把判定依据摆在眼前）。"""
        footer = QWidget()
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(0, _space(2), 0, 0)
        layout.setSpacing(_space(3))
        self.footer_count = QLabel(f"差异条目 {PLACEHOLDER_ROW_COUNT} 条")
        self.footer_count.setProperty("role", "caption")
        layout.addWidget(self.footer_count)
        layout.addStretch(1)
        tolerance = QLabel("复算容差 tol = max(0.5%, 0.01)（经验推断，待运营部确认）")
        tolerance.setProperty("role", "caption")
        layout.addWidget(tolerance)
        return footer

    def _build_empty_state(self) -> QWidget:
        """空态：说清「没有差异」并给两个下一步动作，不写「暂无数据」。"""
        panel = QWidget()
        panel.setProperty("state", "empty")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(_space(4), _space(6), _space(4), _space(6))
        layout.setSpacing(_space(3))
        layout.addStretch(1)

        icon_label = QLabel()
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setPixmap(
            load_icon("empty", color=_color("color.text-placeholder")).pixmap(
                _size("icon-lg"), _size("icon-lg")
            )
        )
        layout.addWidget(icon_label)

        headline = QLabel("本场会未发现口径或数值差异")
        headline.setProperty("state", "empty")
        headline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(headline)

        hint = QLabel("可导出复算表给财务科核对，或打开转写视图抽查三段原话")
        hint.setProperty("role", "caption")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(hint)

        actions = QHBoxLayout()
        actions.setSpacing(_space(3))
        actions.addStretch(1)
        export_action = QPushButton("导出复算表给财务科")
        export_action.setIcon(load_icon("export", color=_color("color.text-secondary")))
        actions.addWidget(export_action)
        reject_action = QPushButton("查看拒判条目")
        reject_action.setIcon(load_icon("filter", color=_color("color.text-secondary")))
        actions.addWidget(reject_action)
        actions.addStretch(1)
        layout.addLayout(actions)
        layout.addStretch(1)
        return panel

    def _build_error_state(self) -> QWidget:
        """错态：端点 + 状态码 + 受影响指标数 + 重试按钮，不显示空白表。

        横幅贴在内容区顶部（见 ``docs/DESIGN.md`` 的「错 → 顶部横幅」落点），
        下方留白而不是一张空白表——空白表会被误读成「没有差异」。
        """
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, _space(4), 0, _space(4))
        layout.setSpacing(_space(3))

        banner = QFrame()
        banner.setObjectName("Banner")
        banner.setProperty("level", "danger")
        banner_layout = QVBoxLayout(banner)
        banner_layout.setContentsMargins(_space(4), _space(3), _space(4), _space(3))
        banner_layout.setSpacing(_space(2))

        headline = QLabel("运营统计服务返回 503，已重试 2 次，6 个指标未能复算")
        headline.setProperty("status", "danger")
        banner_layout.addWidget(headline)

        endpoint = QLabel("端点：GET {ops_base_url}/api/v1/indicators?period=2026-10")
        endpoint.setProperty("role", "mono")
        endpoint.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        banner_layout.addWidget(endpoint)

        affected = QLabel("受影响指标数：6 · 凭据位：OPS_BASE_URL / OPS_API_TOKEN")
        affected.setProperty("role", "caption")
        banner_layout.addWidget(affected)

        retry_row = QHBoxLayout()
        retry_row.setSpacing(_space(3))
        retry_row.addStretch(1)
        retry_button = QPushButton("重试")
        retry_button.setIcon(load_icon("retry", color=_color("color.text-secondary")))
        retry_row.addWidget(retry_button)
        banner_layout.addLayout(retry_row)
        layout.addWidget(banner)

        hint = QLabel("取数失败的指标不会进入差异清单，也不会被写回")
        hint.setProperty("role", "caption")
        layout.addWidget(hint)
        layout.addStretch(1)
        return panel

    # ── 右栏：证据详情（配角） ─────────────────────────────────────
    def _build_evidence_panel(self) -> QWidget:
        """证据详情面板（T44）：点差异跳时间戳并高亮原话。"""
        panel = EvidencePanel()
        panel.setFixedWidth(_size("panel"))
        return panel

    # ── 底部状态条：进度条 + 分步日志 ───────────────────────────────
    def _build_status_bar(self) -> QStatusBar:
        bar = QStatusBar()
        bar.setSizeGripEnabled(False)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setProperty("state", "loading")
        self.progress.setMaximumWidth(_size("progress"))
        self.progress.setVisible(False)
        bar.addWidget(self.progress)

        self.step_label = QLabel("待处理")
        self.step_label.setProperty("role", "caption")
        bar.addWidget(self.step_label)

        bar.addWidget(self._build_step_log())
        return bar

    def _build_step_log(self) -> QWidget:
        """分步日志位：转写中 → 抽取中 → 复算中 → 写回中。"""
        holder = QWidget()
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(_space(2))
        for index, step in enumerate(PROCESS_STEPS):
            label = QLabel(step)
            label.setProperty("role", "caption")
            layout.addWidget(label)
            self._step_labels.append(label)
            if index < len(PROCESS_STEPS) - 1:
                arrow = QLabel("→")
                arrow.setProperty("role", "caption")
                layout.addWidget(arrow)
        return holder

    # ── 状态切换 ────────────────────────────────────────────────────
    def set_ui_mode(self, mode: str) -> None:
        """切界面模式：ready / empty / error / loading / locked。

        ``locked`` 是模型不可达时的锁死态：表格仍在（可看基线条目），但写回与督办
        禁用，横幅说明原因与解锁条件（见 :meth:`set_degraded`）。
        """
        if mode not in UI_MODES:
            raise ValueError(f"未知界面模式：{mode}（可用：{', '.join(UI_MODES)}）")
        self._mode = mode

        if mode == "empty":
            self.body_stack.setCurrentWidget(self.body_stack.widget(1))
        elif mode == "error":
            self.body_stack.setCurrentWidget(self.body_stack.widget(2))
        else:
            # ready / loading / locked 都显示表格（锁定态也要能看基线条目）
            self.body_stack.setCurrentWidget(self.body_stack.widget(0))

        self.progress.setVisible(mode == "loading")
        if mode == "loading":
            self.progress.setProperty("state", "loading")
            self.step_label.setText("处理中")
        elif mode == "error":
            self.step_label.setText("取数失败")
        elif mode == "empty":
            self.step_label.setText("已处理 · 无差异")
        elif mode == "locked":
            self.step_label.setText("降级 · 写回锁定")
        else:
            self.step_label.setText("待处理")
        self._refresh_step_log()
        self._sync_writeback_enabled()
        self.export_button.setEnabled(mode != "loading")
        style = self.style()
        if style is not None:
            style.unpolish(self.progress)
            style.polish(self.progress)

    def _refresh_step_log(self) -> None:
        """分步日志：当前步骤用 info 色，其余保持辅助色（颜色不单独承载含义，步骤名一直在）。"""
        active = {"loading": 0, "ready": -1, "empty": 3, "locked": 1, "error": -1}.get(self._mode, -1)
        for index, label in enumerate(self._step_labels):
            label.setProperty("status", "info" if index == active else None)
            if index == active:
                label.setProperty("role", "heading")
            else:
                label.setProperty("role", "caption")
            label.style().unpolish(label)
            label.style().polish(label)

    def _has_writable_rows(self) -> bool:
        """是否有已勾选且签认齐全、锚点有效的条目（禁用态据此落点）。"""
        return any(
            entry.checked and entry.signed and entry.anchor_valid
            for entry in self._entries
        )

    def _sync_writeback_enabled(self) -> None:
        """写回入口：仅 ready 模式 + 有可写条目 + 非降级时可用。"""
        enabled = (
            self._mode == "ready"
            and not self._degraded
            and self._has_writable_rows()
        )
        self.writeback_button.setEnabled(enabled)

    # ── 数据接线（T42 / T44） ───────────────────────────────────────
    def set_entries(self, entries: list[DiscrepancyEntry]) -> None:
        """装入真实差异条目；接表格模型、证据面板、页脚计数与写回按钮。"""
        self._entries = list(entries)
        self.model.set_entries(self._entries)
        self.evidence_panel.set_entries(self._entries)
        self.footer_count.setText(f"差异条目 {len(self._entries)} 条")
        self._current_index = -1
        if not self._entries:
            self.set_ui_mode("empty")
        else:
            self.set_ui_mode("locked" if self._degraded else "ready")

    def _on_row_clicked(self, index) -> None:
        """点差异行 → 证据面板载入对应条目并高亮原话。"""
        if not index.isValid() or self.evidence_panel is None:
            return
        self._current_index = index.row()
        entry = self.model._entry_at(index.row())
        if entry is None:
            return
        global_index = index.row() + self.model.page * PAGE_SIZE
        self.evidence_panel.show_entry(entry, global_index)

    # ── 写回接线（T45） ─────────────────────────────────────────────
    def submit_writeback(self) -> BatchResult:
        """写回已勾选条目：逐条跑前置校验，失败留在原位并显示缺项。"""
        checked = [entry for entry in self._entries if entry.checked]
        result = batch_check(checked)
        mark_rejections(self.model, result.rejected)
        return result

    def show_conflict(self, view: dict[str, object]) -> str | None:
        """弹 412 冲突层，返回人工选择（mine / server / None 取消）。"""
        dialog = ConflictDialog(view, self)
        dialog.exec()
        return dialog.choice

    # ── 降级接线（T46 / T50） ───────────────────────────────────────
    def set_degraded(self, degraded: bool, baseline_count: int = 0) -> None:
        """切换模型不可达降级态：横幅写明条目数，写回与督办锁定。"""
        self._degraded = bool(degraded)
        self._degraded_count = int(baseline_count)
        self.degraded_banner.setVisible(self._degraded)
        self.degraded_label.setText(
            "语义抽取服务不可用，当前仅显示词典命中条目"
            f"（{self._degraded_count} 条），写回已锁定；"
            "模型恢复并重新签认口径后自动解锁"
        )
        self.set_ui_mode("locked" if self._degraded else ("empty" if not self._entries else "ready"))

    @property
    def degraded(self) -> bool:
        return self._degraded

    # ── 托盘徽标接线（T47，由 TrayManager 调） ──────────────────────
    def set_queue_badge(self, pending_meetings: int, pending_review: int) -> str:
        """更新会议队列徽标文案，返回文案供托盘复用。"""
        text = f"待处理 {pending_meetings} 场 · 待复核 {pending_review} 条"
        self.meeting_badge.setText(text)
        return text

    @property
    def evidence_panel(self) -> EvidencePanel:
        panel = self.findChild(EvidencePanel)
        assert panel is not None
        return panel

    @property
    def ui_mode(self) -> str:
        """当前界面模式。"""
        return self._mode

    def primary_buttons(self) -> list[QPushButton]:
        """全屏的同权重主按钮（只应有一个）。"""
        return [
            button
            for button in self.findChildren(QPushButton)
            if button.property("variant") == "primary"
        ]
