"""Lucide SVG 图标装载。

图标集在项目根 ``assets/icons/``，全部是 24×24 的描边 SVG，描边色写
``currentColor``——真正的颜色在装载时由令牌注入，图标本身不含任何色值，
换主色时图标跟着换。

**为什么不用 emoji 当图标**：emoji 是「像 demo」的最强信号，且在 Windows 上
字体回退后字形不可控。本项目的图标必须与四类归因的状态语义一一对应
（一致 / 口径差 / 数据差 / 不可判定），颜色不单独承载含义，形状与文字同时给。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .theme import PROJECT_ROOT, token_value

#: 图标目录
ICONS_DIR = PROJECT_ROOT / "assets" / "icons"

#: 图标清单：名字 → 用途说明。归因四类各一个形状不同的图标，
#: 灰度打印与色觉障碍下也能靠形状区分。
ICON_NAMES: tuple[str, ...] = (
    "writeback",   # 写回已勾选条目
    "export",      # 导出差异清单
    "evidence",    # 证据原话 / 录音锚点
    "conflict",    # 版本冲突、口径不可判定
    "empty",       # 空态
    "error",       # 错态
    "loading",     # 加载态
    "filter",      # 筛选
    "retry",       # 重试
    "recording",   # 录音 / 会议队列
    "attrib-consistent",   # 归因：一致（对勾）
    "attrib-caliber",      # 归因：口径差（双向箭头）
    "attrib-data",         # 归因：数据差（数据库）
    "attrib-undecided",    # 归因：不可判定（问号圆）
    "status-pending",      # 状态：待复核（时钟）
    "status-confirmed",    # 状态：已确认（圆内对勾）
    "status-rejected",     # 状态：已驳回（圆内叉）
    "status-written",      # 状态：已写回（双对勾）
)

#: 归因/状态 → 图标的权威映射在 :mod:`.discrepancy_entry`，避免两处漂移。
from .discrepancy_entry import ATTRIBUTION_ICONS, STATUS_ICONS  # noqa: E402


def icon_path(name: str) -> Path:
    """取图标文件路径；不存在时显式报错，不静默返回空图标。"""
    if name not in ICON_NAMES:
        raise KeyError(f"未知图标：{name}（可用：{', '.join(ICON_NAMES)}）")
    path = ICONS_DIR / f"{name}.svg"
    if not path.exists():
        raise FileNotFoundError(f"图标文件不存在：{path}")
    return path


def svg_source(name: str) -> str:
    """读图标原始 SVG 文本（``currentColor`` 未替换）。"""
    return icon_path(name).read_text(encoding="utf-8")


def tinted_svg(name: str, color: str) -> str:
    """把图标里的 ``currentColor`` 换成给定颜色值。

    颜色值一律来自令牌（见 :func:`ops_metric_recalc.ui.theme.token_value`），
    这里只做替换，不内置任何色值。
    """
    return svg_source(name).replace("currentColor", color)


def load_icon(name: str, color: str | None = None, size: int = 20) -> Any:
    """装载图标为 ``QIcon``。

    ``color`` 缺省取令牌 ``color.text-secondary``；``size`` 是逻辑像素，
    实际按 2 倍分辨率渲染再缩放，高分屏上不糊。
    """
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap

    resolved = color or str(token_value("color.text-secondary"))
    renderer_bytes = QByteArray(tinted_svg(name, resolved).encode("utf-8"))

    try:
        from PySide6.QtSvg import QSvgRenderer
    except ImportError as exc:  # pragma: no cover - 缺 QtSvg 时给可执行的提示
        raise RuntimeError("缺少 PySide6.QtSvg，无法渲染 SVG 图标；请安装 PySide6>=6.5") from exc

    renderer = QSvgRenderer(renderer_bytes)
    if not renderer.isValid():
        raise ValueError(f"图标 SVG 无法解析：{name}")

    scale = 2
    image = QImage(size * scale, size * scale, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    image.setDevicePixelRatio(scale)
    return QIcon(QPixmap.fromImage(image))
