"""界面层：设计令牌渲染（:mod:`.theme`）与图标装载（:mod:`.icons`）。

本包只放「外观基础设施」：令牌 → QSS 的渲染、Lucide SVG 图标装载。
具体控件（主窗口、差异清单模型、证据面板）在后续任务里按主屏骨架逐个落地。

对外入口走惰性导入（PEP 562）：``python -m ops_metric_recalc.ui.theme`` 不会因为
包初始化就把 theme 模块先加载一遍而报运行期告警。
"""

from typing import Any

__all__ = ["apply_theme", "load_qss", "load_tokens", "resolve_tokens", "token_value"]


def __getattr__(name: str) -> Any:
    """惰性转发到 :mod:`.theme` 的公开入口。"""
    if name in __all__:
        from . import theme

        return getattr(theme, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
