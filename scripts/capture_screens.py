#!/usr/bin/env python3
"""采集真实运行截图到 docs/screenshots/（任务 56）。

**纪律**：截图前必须金标准回归全绿（否则截的是没跑通的界面）；用
QT_QPA_PLATFORM=offscreen 起主窗口 + 构造夹具（带 TEST- 前缀）真实 grab()，
禁止概念图 / 设计稿 / out/_preview/ 骨架预览图充数。

场景：满数据 / 空态 / 错态 / 加载态 / 证据面板（≥5 张），
补 1440 / 1024 / 768 三档视口（<900 宽验证横向滚动 + 固定列）。

用法：
    python3 scripts/capture_screens.py
    python3 scripts/capture_screens.py --skip-gate   # 仅本地调试，正式采集不得跳过
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# 截图关闭滑入动效（时长置 0）：降级路径，信息不丢失，避免 grab 时面板在屏幕外
os.environ["OPS_METRIC_RECALC_REDUCED_MOTION"] = "1"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT / "tests"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ops_metric_recalc.ui.main_window import MainWindow  # noqa: E402
from ops_metric_recalc.ui.theme import apply_theme  # noqa: E402
from ops_metric_recalc.ui.writeback_ui import ConflictDialog  # noqa: E402
from ui_fixtures import make_entries  # noqa: E402

SHOTS = PROJECT_ROOT / "docs" / "screenshots"

#: 金标准门槛（与 reports/gold-matrix.md / eval/gate.py 的 THRESHOLDS 一致）
GATE = {"precision": 0.90, "recall": 0.85, "rejection_recall": 0.75}


def assert_gold_gate() -> dict:
    """截图前回归校验：reports/gold-matrix.json 三数字不低于门槛。"""
    path = PROJECT_ROOT / "reports" / "gold-matrix.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    overall = payload["overall"]
    numbers = {
        "precision": overall["precision"],
        "recall": overall["recall"],
        "rejection_recall": payload["rejection_recall"],
    }
    failed = [f"{k}={v}<{GATE[k]}" for k, v in numbers.items() if v < GATE[k]]
    if failed:
        raise SystemExit(f"金标准回归未达标，禁止截图：{', '.join(failed)}")
    print(f"金标准回归达标：{numbers}")
    return numbers


def _grab(widget, name: str) -> Path:
    SHOTS.mkdir(parents=True, exist_ok=True)
    target = SHOTS / name
    widget.grab().save(str(target))
    print(f"  {target.relative_to(PROJECT_ROOT)}")
    return target


def make_window(app: QApplication, width: int = 1440, height: int = 900) -> MainWindow:
    window = MainWindow()
    window.resize(width, height)
    window.show()
    app.processEvents()
    return window


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-gate", action="store_true", help="本地调试跳过门槛（正式采集不得用）")
    args = parser.parse_args(argv)
    if not args.skip_gate:
        assert_gold_gate()

    app = QApplication.instance() or QApplication(["capture-screens"])
    apply_theme(app, "light")

    # 1. 满数据主屏
    window = make_window(app)
    window.set_entries(make_entries(14))
    app.processEvents()
    _grab(window, "01-main-full-data.png")

    # 2. 勾选态（逐条确认后可写回）
    window.set_entries(make_entries(6, checked=True))
    window._sync_writeback_enabled()
    app.processEvents()
    _grab(window, "02-checked-for-writeback.png")

    # 3. 证据面板（点差异跳时间戳并高亮原话）
    window.set_entries(make_entries(6))
    window.evidence_panel.show_entry(window._entries[0], 0)
    app.processEvents()
    _grab(window, "03-evidence-panel.png")

    # 4. 412 冲突弹层
    dialog = ConflictDialog(
        {"my_version": 3, "server_version": 4, "my_caliber": "住院口径",
         "server_caliber": "全院口径", "my_value": 78.5, "server_value": 82.3},
        window,
    )
    dialog.show()
    app.processEvents()
    _grab(dialog, "04-conflict-412.png")
    dialog.close()

    # 5. 空态 / 错态 / 加载态
    for name, mode in (("05-empty-state", "empty"), ("06-error-state", "error"),
                       ("07-loading-state", "loading")):
        window.set_ui_mode(mode)
        app.processEvents()
        _grab(window, f"{name}.png")

    # 6. 降级锁死态
    window.set_entries(make_entries(3))
    window.set_degraded(True, 3)
    app.processEvents()
    _grab(window, "08-degraded-locked.png")
    window.set_degraded(False)
    window.close()

    # 7. 三视口：1440 / 1024 / 768（768 验证横向滚动）
    for width in (1440, 1024, 768):
        vp = make_window(app, width=width)
        vp.set_entries(make_entries(12))
        app.processEvents()
        has_hscroll = vp.table_view.horizontalScrollBar().maximum() > 0
        print(f"  视口 {width}px：横向滚动={'有' if has_hscroll else '无'}")
        _grab(vp, f"view-{width}.png")
        vp.close()

    print(f"截图采集完成：{len(list(SHOTS.glob('*.png')))} 张 PNG 在 {SHOTS.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
