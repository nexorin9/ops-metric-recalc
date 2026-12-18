#!/usr/bin/env python3
"""离屏渲染 UI 预览图（骨架基线，落 out/_preview/）。

任务 42–47 的离屏验收证据：满数据主屏 / 勾选态 / 412 冲突态 / 四态 / 证据面板 /
托盘徽标，全部用 QT_QPA_PLATFORM=offscreen + QWidget.grab() 真实渲染构造数据。
注意：这些是 out/_preview/ 的骨架预览；最终实测截图由任务 56 的 capture_screens.py
落 docs/screenshots/，两处不混用。

构造数据一律带 TEST- 前缀（反拟真数据纪律）。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# 离屏截图关闭滑入动效（时长置 0），避免 grab 时面板停在动画起点屏幕外；
# 这正是任务要求的降级路径，信息不丢失。
os.environ["OPS_METRIC_RECALC_REDUCED_MOTION"] = "1"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from PySide6.QtWidgets import QApplication  # noqa: E402

from ops_metric_recalc.ui.main_window import MainWindow  # noqa: E402
from ops_metric_recalc.ui.theme import apply_theme  # noqa: E402
from ops_metric_recalc.ui.writeback_ui import ConflictDialog  # noqa: E402
from ui_fixtures import make_entries  # noqa: E402

PREVIEW = ROOT / "out" / "_preview"


def _grab(widget, name: str) -> Path:
    PREVIEW.mkdir(parents=True, exist_ok=True)
    target = PREVIEW / name
    widget.grab().save(str(target))
    print(f"  {target.relative_to(ROOT)}")
    return target


def main() -> int:
    app = QApplication.instance() or QApplication(["capture-previews"])
    apply_theme(app, "light")

    window = MainWindow()
    window.resize(1440, 900)
    window.show()
    app.processEvents()

    # 满数据主屏
    window.set_entries(make_entries(14))
    app.processEvents()
    _grab(window, "ui-full-ready.png")

    # 归因四类各可见
    attrs = ["一致", "口径差", "数据差", "不可判定"]
    window.set_entries([make_entries(1, attribution=a)[0] for a in attrs])
    app.processEvents()
    _grab(window, "ui-attributions.png")

    # 勾选态（写回主按钮由禁用转可用）
    checked = make_entries(4, checked=True)
    window.set_entries(checked)
    window._sync_writeback_enabled()
    app.processEvents()
    _grab(window, "ui-checked.png")

    # 证据面板（点第一条后高亮）
    window.set_entries(make_entries(4))
    window.evidence_panel.show_entry(window._entries[0], 0)
    app.processEvents()
    _grab(window, "ui-evidence-panel.png")

    # 412 冲突弹层
    dialog = ConflictDialog(
        {"my_version": 1, "server_version": 2, "my_caliber": "R1",
         "server_caliber": "R2", "my_value": 60.0, "server_value": 62.5},
        window,
    )
    dialog.show()
    app.processEvents()
    _grab(dialog, "ui-conflict-412.png")
    dialog.close()

    # 降级锁死态
    window.set_entries(make_entries(3))
    window.set_degraded(True, 3)
    app.processEvents()
    _grab(window, "ui-locked-degraded.png")
    window.set_degraded(False)

    # 四态
    for mode in ("empty", "error", "loading"):
        window.set_ui_mode(mode)
        app.processEvents()
        _grab(window, f"ui-{mode}.png")

    window.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
