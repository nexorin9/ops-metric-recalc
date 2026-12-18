"""设计令牌与样式表回归：令牌真值、模板占位符、七态覆盖、图标与动效。

这组测试守的是「令牌先行」这条硬约束：样式表模板里不出现裸色值与裸字号，
渲染后不留未解析占位符，七态在每类控件上都落到，图标是 SVG 不是 emoji。
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from ops_metric_recalc.ui.icons import (  # noqa: E402
    ATTRIBUTION_ICONS,
    ICON_NAMES,
    icon_path,
    load_icon,
    tinted_svg,
)
from ops_metric_recalc.ui.theme import (  # noqa: E402
    MOTION_PLAN,
    PROJECT_ROOT,
    TOKENS_JSON,
    QSS_TEMPLATE,
    load_qss,
    load_template,
    load_tokens,
    motion_duration_ms,
    reduced_motion_enabled,
    render_qss,
    resolve_tokens,
    token_value,
    unresolved_placeholders,
)

HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002B00-\U00002BFF]"
)
BARE_FONT_SIZE_RE = re.compile(r"font-size\s*:\s*(?!\{\{)\d+(?:\.\d+)?px")

#: 七态里必须落到样式表的交互态（加载 / 空 / 错由动态属性与状态条承载）
REQUIRED_INTERACTION_STATES = (":hover", ":pressed", ":focus", ":disabled")

#: 至少要覆盖的控件类别（基线第八节要求十类以上）
REQUIRED_WIDGETS = (
    "QPushButton",
    "QToolButton",
    "QLineEdit",
    "QComboBox",
    "QCheckBox",
    "QTableView",
    "QHeaderView",
    "QTabBar",
    "QScrollBar",
    "QToolTip",
    "QProgressBar",
    "QMenu",
    "QStatusBar",
    "QListWidget",
)


def test_tokens_json_is_the_source_of_truth() -> None:
    assert TOKENS_JSON.is_file(), "项目根必须有 tokens.json 作为令牌真值"
    tokens = load_tokens()
    assert tokens["meta"]["default_variant"] == "light"
    assert "dark" in tokens["meta"]["variants"]


def test_required_token_values_match_the_baseline() -> None:
    """本轮约定的关键令牌值（主色、语义四色、字号阶梯、间距、圆角、动效）。"""
    assert token_value("color.brand") == "#0E7490"
    assert token_value("color.danger") == "#B42318"
    assert token_value("color.warning") == "#B54708"
    assert token_value("color.success") == "#067647"
    assert token_value("color.info") == "#175CD3"

    sizes = {name: int(token_value(f"font.size.{name}")) for name in ("xs", "base", "lg", "xl", "2xl", "3xl")}
    assert set(sizes.values()) == {12, 14, 16, 20, 26, 32}

    spaces = [int(token_value(f"space.{name}")) for name in ("1", "2", "3", "4", "5", "6", "8", "10")]
    assert spaces == [4, 8, 12, 16, 20, 24, 32, 40]

    assert int(token_value("radius.sm")) == 6
    assert int(token_value("radius.md")) == 8

    durations = [int(token_value(f"duration.{n}")) for n in (1, 2, 3, 4)]
    assert durations == [120, 180, 240, 320]


def test_font_stack_is_chinese_system_stack() -> None:
    stack = token_value("font.family.sans")
    for family in ("PingFang SC", "HarmonyOS Sans SC", "Source Han Sans SC", "Microsoft YaHei"):
        assert family in stack


def test_template_has_no_bare_color_or_font_size() -> None:
    """模板里除 0 / 1px 外不出现裸色值与裸字号。"""
    template = load_template()
    assert not HEX_RE.findall(template), "theme.qss 模板里出现裸色值"
    assert not BARE_FONT_SIZE_RE.findall(template), "theme.qss 模板里出现裸字号"
    assert not EMOJI_RE.findall(template), "theme.qss 里出现 emoji"


def test_render_resolves_every_placeholder() -> None:
    for variant in ("light", "dark"):
        qss = render_qss(variant=variant)
        assert unresolved_placeholders(qss) == [], f"{variant} 变体仍有未解析占位符"
        assert "{{" not in qss.replace("{{", "{{", 1) or "}}" not in qss


def test_rendered_qss_covers_widgets_and_states() -> None:
    qss = load_qss("light")
    for widget in REQUIRED_WIDGETS:
        selector = rf"(?m)^\s*{re.escape(widget)}(::[A-Za-z-]+)?\s*[,{{]"
        assert re.search(selector, qss), f"样式表未覆盖 {widget}"
    for state in REQUIRED_INTERACTION_STATES:
        assert state in qss, f"样式表缺少交互态 {state}"
    # 焦点态必须可见，禁止 outline: none 了事
    assert "outline: none" not in qss.lower()
    assert ":focus" in qss


def test_light_and_dark_are_independent_token_groups() -> None:
    """深色不是浅色反相：两组各自成表，且关键色位取值不同。"""
    tokens = load_tokens()
    light = resolve_tokens(tokens, "light")
    dark = resolve_tokens(tokens, "dark")
    assert light["color.brand"] != dark["color.brand"]
    assert light["color.page"] != dark["color.page"]
    for path in ("color.text", "color.brand", "color.danger"):
        assert path in light and path in dark


def test_motion_plan_has_exactly_three_points() -> None:
    """全站只允许三处动效，时长分别是 120 / 240 / 320ms。"""
    assert set(MOTION_PLAN) == {"button-press", "panel-enter", "view-switch"}
    assert motion_duration_ms("button-press") == 120
    assert motion_duration_ms("panel-enter") == 240
    assert motion_duration_ms("view-switch") == 320
    with pytest.raises(KeyError):
        motion_duration_ms("not-allowed")


def test_reduced_motion_zeroes_durations(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPS_METRIC_RECALC_REDUCED_MOTION", "1")
    assert reduced_motion_enabled() is True
    assert motion_duration_ms("panel-enter") == 0


def test_icon_set_is_svg_without_emoji() -> None:
    assert len(ICON_NAMES) >= 8
    for name in ICON_NAMES:
        path = icon_path(name)
        assert path.is_file()
        source = path.read_text(encoding="utf-8")
        assert source.lstrip().startswith("<svg"), f"{name} 不是 SVG"
        assert "currentColor" in source, f"{name} 的描边色未走令牌注入"
        assert not EMOJI_RE.search(source)


def test_attribution_icons_are_shape_distinct() -> None:
    """四类归因各配一个不同形状的图标，颜色不单独承载含义。"""
    assert set(ATTRIBUTION_ICONS) == {"一致", "口径差", "数据差", "不可判定"}
    assert len(set(ATTRIBUTION_ICONS.values())) == 4


def test_load_icon_renders_a_pixmap() -> None:
    """图标能被真实渲染成 QIcon（QtSvg 在位、currentColor 被令牌替换）。"""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(["icon-test"])
    icon = load_icon("evidence", size=20)
    assert not icon.isNull()
    assert app is not None


def test_tinted_svg_uses_token_color() -> None:
    from ops_metric_recalc.ui.icons import svg_source

    assert "currentColor" in svg_source("evidence")
    tinted = tinted_svg("evidence", "#123456")
    assert "currentColor" not in tinted
    assert "#123456" in tinted


def test_design_docs_carry_the_token_table_and_seven_states() -> None:
    doc = (PROJECT_ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")
    assert "令牌语义表" in doc
    assert "七态清单" in doc
    for state in ("默认", "悬停", "按下", "焦点可见", "禁用", "加载", "空", "错"):
        assert state in doc
    assert "一屏一个主角" in doc
    assert "动效只用三处" in doc


def test_specimen_screenshots_exist_and_are_png() -> None:
    shots = PROJECT_ROOT / "docs" / "screenshots"
    for name in ("theme-specimen.png", "theme-specimen.dark.png"):
        path = shots / name
        assert path.is_file(), f"缺令牌样张 {name}"
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", f"{name} 不是合法 PNG"
