"""渲染设计令牌样张（浅色 / 深色）。

这是**真实运行产物**：脚本读项目根 ``tokens.json``，用 ``theme.py`` 把令牌注入
``theme.qss`` 模板，装到 ``QApplication`` 上，再用真实控件画出样张并 grab() 落 PNG。
样张里的每一个色块、每一档字号、每一个控件状态都来自令牌本身，不是画出来的示意图。

用法：

    QT_QPA_PLATFORM=offscreen python3 scripts/render_theme_specimen.py

产物：

    docs/screenshots/theme-specimen.png        浅色
    docs/screenshots/theme-specimen.dark.png   深色
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ops_metric_recalc.ui.theme import apply_theme, token_value  # noqa: E402

OUT_DIR = PROJECT_ROOT / "docs" / "screenshots"

NEUTRAL_SWATCHES = (
    ("page", "页面底"),
    ("surface", "卡片面"),
    ("surface-muted", "表头底"),
    ("border", "分隔线"),
    ("border-strong", "控件边"),
    ("text", "主文字"),
    ("text-secondary", "次文字"),
    ("text-placeholder", "占位字"),
)

ACCENT_SWATCHES = (
    ("brand", "主色"),
    ("brand-hover", "主色悬停"),
    ("brand-subtle", "主色浅底"),
    ("danger", "危险"),
    ("warning", "待确认"),
    ("success", "已闭环"),
    ("info", "提示"),
)

TYPE_SCALE = ("2xs", "xs", "sm", "base", "lg", "xl", "2xl", "3xl")


def _hex(value: str) -> str:
    """把令牌值转成可显示的颜色串（非颜色值原样返回）。"""
    return value if isinstance(value, str) else str(value)


def _swatch_row(parent, tokens: dict[str, str], variant: str) -> None:
    """一行色卡：色块 + 名称 + 色值。色值取当前变体的令牌。"""
    from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

    row = QWidget(parent)
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(12)
    for key, caption in tokens.items():
        value = _hex(token_value(f"color.{key}", variant))
        cell = QWidget(row)
        cell_layout = QVBoxLayout(cell)
        cell_layout.setContentsMargins(0, 0, 0, 0)
        cell_layout.setSpacing(4)
        chip = QLabel(cell)
        chip.setFixedSize(132, 56)
        border = _hex(token_value("color.border-strong"))
        radius = int(token_value("radius.sm"))
        chip.setStyleSheet(
            f"background-color: {value}; border: 1px solid {border}; border-radius: {radius}px;"
        )
        name = QLabel(f"{caption} · {key}", cell)
        name.setProperty("role", "caption")
        code = QLabel(value, cell)
        code.setProperty("role", "mono")
        cell_layout.addWidget(chip)
        cell_layout.addWidget(name)
        cell_layout.addWidget(code)
        layout.addWidget(cell)
    layout.addStretch(1)
    return row


def build_specimen(variant: str):
    """搭出样张窗口：色卡 + 字号阶梯 + 控件态 + 表格。"""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QPushButton,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
        QWidget,
    )

    root = QWidget()
    root.setObjectName("SpecimenRoot")
    outer = QVBoxLayout(root)
    outer.setContentsMargins(24, 24, 24, 24)
    outer.setSpacing(16)

    title = QLabel("经营分析指标复算 · 设计令牌样张", root)
    title.setProperty("role", "title")
    subtitle = QLabel(
        f"变体 {variant} · 令牌真值 tokens.json · 样式表模板 theme.qss · 基线 uis/UI_BASELINE.md",
        root,
    )
    subtitle.setProperty("role", "caption")
    outer.addWidget(title)
    outer.addWidget(subtitle)

    neutral_title = QLabel("中性色", root)
    neutral_title.setProperty("role", "heading")
    outer.addWidget(neutral_title)
    outer.addWidget(_swatch_row(root, dict(NEUTRAL_SWATCHES), variant))

    accent_title = QLabel("主色与语义四色", root)
    accent_title.setProperty("role", "heading")
    outer.addWidget(accent_title)
    outer.addWidget(_swatch_row(root, dict(ACCENT_SWATCHES), variant))

    type_title = QLabel("字号阶梯（基线：正文不小于 12px，表格正文 13px）", root)
    type_title.setProperty("role", "heading")
    outer.addWidget(type_title)
    for name in TYPE_SCALE:
        size = int(token_value(f"font.size.{name}"))
        line = QLabel(f"{size}px · 床位使用率 92.4% · 医保收入占比 38.7%", root)
        line.setStyleSheet(f"font-size: {size}px;")
        outer.addWidget(line)

    control_title = QLabel("控件态：默认 / 悬停 / 按下 / 焦点可见 / 禁用", root)
    control_title.setProperty("role", "heading")
    outer.addWidget(control_title)
    controls = QWidget(root)
    controls_layout = QHBoxLayout(controls)
    controls_layout.setContentsMargins(0, 0, 0, 0)
    controls_layout.setSpacing(12)

    primary = QPushButton("写回已勾选条目", controls)
    primary.setProperty("variant", "primary")
    controls_layout.addWidget(primary)

    secondary = QPushButton("导出差异清单", controls)
    controls_layout.addWidget(secondary)

    ghost = QPushButton("查看拒判条目", controls)
    ghost.setProperty("variant", "ghost")
    controls_layout.addWidget(ghost)

    danger = QPushButton("撤销本次写回", controls)
    danger.setProperty("variant", "danger")
    controls_layout.addWidget(danger)

    disabled = QPushButton("未签认口径不可写回", controls)
    disabled.setEnabled(False)
    controls_layout.addWidget(disabled)

    edit = QLineEdit("按会议号或指标名筛选", controls)
    edit.setFocus()
    controls_layout.addWidget(edit)
    outer.addWidget(controls)

    table_title = QLabel("表格：粘性表头 / 行悬停 / 数值右对齐等宽数字", root)
    table_title.setProperty("role", "heading")
    outer.addWidget(table_title)

    table = QTableWidget(4, 5, root)
    table.setHorizontalHeaderLabels(["指标", "会上值", "系统值", "复算值", "归因"])
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    table.setAlternatingRowColors(True)
    table.setFixedHeight(180)
    headers = ("床位使用率", "医保收入占比", "平均住院日", "次均费用")
    values = (
        ("92.4%", "92.4%", "92.4%", "一致"),
        ("38.7%", "41.2%", "35.9%", "口径差"),
        ("8.2", "8.6", "8.6", "数据差"),
        ("2860", "2915", "—", "不可判定"),
    )
    for row in range(4):
        table.setItem(row, 0, QTableWidgetItem(headers[row]))
        for col, value in enumerate(values[row], start=1):
            item = QTableWidgetItem(value)
            if col in (1, 2, 3):
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(row, col, item)
    outer.addWidget(table)

    return root


def render(variant: str, out_path: Path) -> Path:
    """渲染并落盘一张样张。"""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    owns_app = app is None
    if owns_app:
        app = QApplication(["specimen"])
    apply_theme(app, variant)
    window = build_specimen(variant)
    window.resize(1180, 1180)
    window.show()
    app.processEvents()
    pixmap = window.grab()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pixmap.save(str(out_path), "PNG")
    window.close()
    if owns_app:
        app.quit()
    return out_path


def main(argv: list[str] | None = None) -> int:
    """渲染浅色与深色两张样张。"""
    import argparse

    parser = argparse.ArgumentParser(description="渲染设计令牌样张")
    parser.add_argument("--variant", default="both", choices=["light", "dark", "both"])
    args = parser.parse_args(argv)

    variants = ("light", "dark") if args.variant == "both" else (args.variant,)
    for variant in variants:
        suffix = "" if variant == "light" else ".dark"
        path = OUT_DIR / f"theme-specimen{suffix}.png"
        render(variant, path)
        print(f"已生成 {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
