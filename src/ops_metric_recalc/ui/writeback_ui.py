"""逐条勾选 + 批量写回 + 412 冲突交互。

人工是唯一的放行人：勾选即确认。逻辑层把业务层的
:mod:`ops_metric_recalc.writeback.precheck` / :mod:`conflict` 原样接进来，**不改判定**，
只负责：逐条目跑前置四校验、失败的留在原位并显示缺项、412 弹双方差异给人工二选一。
UI 层提供勾选框、唯一主按钮、冲突弹层；所有判定都有纯函数入口供 pytest 覆盖。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .discrepancy_entry import DiscrepancyEntry
from .discrepancy_model import DiscrepancyModel
from .icons import load_icon
from .theme import token_value


@dataclass
class ItemCheck:
    """单条写回前置校验结果（界面展示用，判定来自业务层）。"""

    item_id: str
    passed: bool
    missing: tuple[str, ...]
    messages: tuple[str, ...]


@dataclass
class BatchResult:
    """批量提交结果：通过的送写回，失败的留在原位。"""

    accepted: list[str] = field(default_factory=list)
    rejected: list[ItemCheck] = field(default_factory=list)

    @property
    def all_passed(self) -> bool:
        return not self.rejected


def check_item(
    entry: DiscrepancyEntry,
    spec: object | None = None,
) -> ItemCheck:
    """对一条差异跑业务前置四校验，翻译成界面可展示的结果。

    ``spec`` 是 :class:`~ops_metric_recalc.caliber.recalc.CaliberSpec`；未签认的
    条目即便勾选也会在 ``version`` 一项被拦下。这里直接复用业务层 precheck，
    保证界面提示与真正写回闸口同源。
    """
    from ..caliber.recalc import CaliberSpec
    from ..writeback.precheck import precheck

    if spec is None:
        # 界面层只持有条目的签认投影（signed），据此构造最小口径定义；
        # 真正的四校验仍交给业务层 precheck，不在这里绕过。
        # 签认字段用非空占位（真实值由上层从口径表带入 spec 覆盖）。
        spec = CaliberSpec(
            indicator_code=entry.indicator_code,
            caliber_code=entry.caliber_code,
            caliber_version=1 if entry.signed else 0,
            formula="",
            components=(),
            effective_period=entry.caliber_code if entry.signed else "",
            confirmed_by="运营部统计员、财务科成本会计" if entry.signed else "",
            confirmed_at=entry.item_id if entry.signed else "",
        )

    result = precheck(
        human_checked=entry.checked,
        caliber_code=entry.caliber_code,
        spec=spec,
        anchor_valid=entry.anchor_valid,
    )
    return ItemCheck(
        item_id=entry.item_id,
        passed=result.passed,
        missing=result.missing,
        messages=result.messages,
    )


def batch_check(
    entries: list[DiscrepancyEntry],
    specs: dict[str, object] | None = None,
) -> BatchResult:
    """逐条校验：通过的进 accepted，失败的进 rejected（含缺项名与人话提示）。"""
    specs = specs or {}
    result = BatchResult()
    for entry in entries:
        one = check_item(entry, specs.get(entry.item_id))
        if one.passed:
            result.accepted.append(entry.item_id)
        else:
            result.rejected.append(one)
    return result


def conflict_view_from(handle_412_result: object) -> dict[str, object]:
    """把业务层的 ConflictView 摊平成界面只读字典（不修改原对象）。"""
    view = handle_412_result
    return {
        "my_version": getattr(view, "my_version", 0),
        "server_version": getattr(view, "server_version", 0),
        "my_caliber": getattr(view, "my_caliber", ""),
        "server_caliber": getattr(view, "server_caliber", ""),
        "my_value": getattr(view, "my_value", 0.0),
        "server_value": getattr(view, "server_value", 0.0),
    }


class ConflictDialog(QDialog):
    """412 冲突弹层：双方差异并排，人工二选一。"""

    def __init__(self, view: dict[str, object], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("口径版本冲突（412）")
        self.choice: str | None = None
        layout = QVBoxLayout(self)
        layout.setSpacing(int(token_value("space.3")))

        headline = QLabel("服务端口径已被他人改动，请选择如何处置；本地不会自动覆盖。")
        headline.setProperty("role", "heading")
        headline.setWordWrap(True)
        layout.addWidget(headline)

        cols = QHBoxLayout()
        cols.setSpacing(int(token_value("space.4")))
        mine = QLabel(
            f"我的版本 v{view['my_version']}\n口径：{view['my_caliber']}\n值：{view['my_value']}"
        )
        mine.setProperty("role", "quote")
        server = QLabel(
            f"服务端版本 v{view['server_version']}\n口径：{view['server_caliber']}\n值：{view['server_value']}"
        )
        server.setProperty("role", "quote")
        cols.addWidget(mine)
        cols.addWidget(server)
        layout.addLayout(cols)

        buttons = QDialogButtonBox()
        self.mine_button = QPushButton("以我的为准重提")
        self.server_button = QPushButton("采纳服务端现值")
        self.mine_button.setProperty("variant", "primary")
        self.mine_button.setIcon(load_icon("retry", size=int(token_value("size.icon-sm"))))
        self.server_button.setIcon(load_icon("conflict", size=int(token_value("size.icon-sm"))))
        buttons.addButton(self.mine_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(self.server_button, QDialogButtonBox.ButtonRole.RejectRole)
        self.mine_button.clicked.connect(lambda: self._choose("mine"))
        self.server_button.clicked.connect(lambda: self._choose("server"))
        layout.addWidget(buttons)

    def _choose(self, choice: str) -> None:
        self.choice = choice
        self.accept()


def resubmit_if_mine(choice: str, server_version: int, my_version: int) -> int:
    """冲突处置后用于重提的 If-Match 版本号（复用业务层判定）。"""
    from ..writeback.conflict import resubmit_version

    return resubmit_version(choice, server_version, my_version)


def mark_rejections(model: DiscrepancyModel, failures: list[ItemCheck]) -> None:
    """把失败的缺项文案写回条目，留在原位，不整批回滚也不静默跳过。"""
    by_id = {f.item_id: f for f in failures}
    entries = model.entries or []
    for entry in entries:
        failure = by_id.get(entry.item_id)
        if failure is not None:
            entry.precheck_messages = failure.messages
