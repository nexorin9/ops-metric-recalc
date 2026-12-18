#!/usr/bin/env python3
"""离屏渲染主屏灰度骨架，产出占位基线 PNG。

任务 3 的产物是**灰度骨架**：模型里是占位行，界面没有接任何业务逻辑，
所以这几张图看的是「布局与状态长什么样」，不是「产品跑起来什么样」。
任务 56 会在真实数据跑通后重采一遍实测截图。

用法：

    QT_QPA_PLATFORM=offscreen python3 scripts/capture_skeleton.py

产物：
    out/_preview/skeleton-<mode>.png          四种界面模式各一张
    docs/screenshots/skeleton-baseline.png    主屏骨架占位基线（仅此一张进截图目录）
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ops_metric_recalc.ui.main_window import MainWindow  # noqa: E402
from ops_metric_recalc.ui.theme import apply_theme  # noqa: E402

PREVIEW_DIR = PROJECT_ROOT / "out" / "_preview"
SHOTS_DIR = PROJECT_ROOT / "docs" / "screenshots"

#: 采集的四种界面模式
MODES = ("ready", "empty", "error", "loading")


def capture(app: QApplication, mode: str, window: MainWindow) -> Path:
    """切到指定模式并离屏截一张图。"""
    window.set_ui_mode(mode)
    app.processEvents()
    window.resize(1440, 900)
    app.processEvents()
    target = PREVIEW_DIR / f"skeleton-{mode}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    window.grab().save(str(target))
    return target


def main() -> int:
    app = QApplication.instance() or QApplication(["skeleton-capture"])
    apply_theme(app, "light")
    window = MainWindow()
    window.show()

    written = []
    for mode in MODES:
        path = capture(app, mode, window)
        written.append(path)
        print(f"已生成 {path.relative_to(PROJECT_ROOT)}")

    # 主屏骨架占位基线进截图目录（收尾任务会换成真实运行截图）
    baseline = SHOTS_DIR / "skeleton-baseline.png"
    baseline.parent.mkdir(parents=True, exist_ok=True)
    window.set_ui_mode("ready")
    app.processEvents()
    window.grab().save(str(baseline))
    print(f"已生成 {baseline.relative_to(PROJECT_ROOT)}")
    written.append(baseline)

    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
